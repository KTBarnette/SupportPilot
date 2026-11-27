import asyncio
import json
import os
from contextlib import aclosing
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import session_store as state
from .chat_provider import stream_answer
from .rag import service as rag
from .tools import executor as tools
from .voice_provider import AnswerFailure, bounded_text

router = APIRouter()
COOKIE = "supportpilot_session"
LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
WORKERS: dict[tuple[str, UUID], asyncio.Task] = {}


def local_origin(headers, *, read=False):
    host = headers.get("host")
    origin = headers.get("origin")
    return host in LOCAL_HOSTS and (
        origin == f"http://{host}" or (read and origin is None)
    )


def voice_enabled():
    return os.getenv("SUPPORTPILOT_LIVE_VOICE") == "1" and bool(
        os.getenv("OPENAI_API_KEY")
    )


def chat_enabled():
    if rag.mode() == "offline":
        return True
    return os.getenv("SUPPORTPILOT_LIVE_CHAT") == "1" and bool(
        os.getenv("OPENAI_API_KEY")
    )


def start_worker(token, turn_id, job):
    key = (token, turn_id)
    task = asyncio.create_task(job)
    WORKERS[key] = task
    task.add_done_callback(lambda _: WORKERS.pop(key, None))
    return task


def interrupt_worker(token, turn_id):
    if task := WORKERS.get((token, turn_id)):
        task.cancel()


def refresh_cookie(response, token):
    response.set_cookie(
        COOKIE, token, max_age=state.SESSION_SECONDS, httponly=True, samesite="strict"
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/api/sessions")
async def sessions(request: Request, response: Response):
    if not local_origin(request.headers):
        raise HTTPException(403, "Origin denied.")
    try:
        token, snapshot = await state.store.ensure(request.cookies.get(COOKIE))
    except state.SessionUnavailable as exc:
        raise HTTPException(429, "Session capacity reached.") from exc
    except (psycopg.Error, KeyError) as exc:
        raise HTTPException(503, "Conversation storage is unavailable.") from exc
    refresh_cookie(response, token)
    return {
        **snapshot,
        "voice_enabled": voice_enabled(),
        "chat_enabled": chat_enabled(),
        "tools_enabled": tools.enabled(),
    }


def authenticated(request, *, read=False):
    if not local_origin(request.headers, read=read):
        raise HTTPException(403, "Origin denied.")
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Start or reconnect your conversation.")
    return token


class TurnRequest(BaseModel):
    id: UUID
    text: str = Field(min_length=1, max_length=800)


async def run_chat(token, turn_id, key):
    try:
        async with asyncio.timeout(15):
            messages = await state.store.context(token, turn_id)
            if messages is None:
                return
            tool = await tools.reply(token, turn_id, messages)
            if tool is not None:
                if not tool.cancelled:
                    await state.store.finish(token, turn_id, "completed", tool.text, upgrade=tool.proposal)
                return
            policy = await rag.policy_reply(token, turn_id, messages, key)
            if policy is not None:
                if policy.route != "cancelled":
                    await state.store.finish(
                        token, turn_id, "completed", policy.text, policy=policy
                    )
                return
            full = ""
            async with aclosing(stream_answer(key, messages)) as stream:
                async for delta in stream:
                    if not delta:
                        continue
                    if len(full) + len(delta) > 4096:
                        raise AnswerFailure(
                            "length",
                            "The reply reached its length limit. Try a narrower question.",
                        )
                    if not await state.store.delta(token, turn_id, delta):
                        return
                    full += delta
            if not full.strip():
                raise AnswerFailure(
                    "no_text", "The provider returned an empty reply. Try again."
                )
            await state.store.finish(token, turn_id, "completed", full.strip())
    except asyncio.CancelledError:
        # The route or superseding turn has already stopped the durable lease.
        raise
    except AnswerFailure as exc:
        await state.store.finish(token, turn_id, "failed", str(exc))
    except TimeoutError:
        await state.store.finish(
            token,
            turn_id,
            "failed",
            "The reply timed out. Send a new message to continue.",
        )
    except psycopg.Error:
        # The lease expires in PostgreSQL if storage cannot record the failure now.
        return


@router.post("/api/turns", status_code=202)
async def create_turn(turn: TurnRequest, request: Request, response: Response):
    token = authenticated(request)
    if not chat_enabled():
        raise HTTPException(503, "Live chat is disabled.")
    text = bounded_text(tools.redact(turn.text))
    if not text:
        raise HTTPException(422, "Enter a message.")
    try:
        started = await state.store.begin(
            token, turn.id, "chat", text, reserve_chat=rag.mode() != "offline"
        )
    except state.BudgetExhausted as exc:
        raise HTTPException(429, "Experiment budget exhausted.") from exc
    except (psycopg.Error, KeyError) as exc:
        raise HTTPException(503, "Conversation storage is unavailable.") from exc
    if not started.accepted:
        raise HTTPException(401, "Your session expired. Reconnect to continue.")
    if not started.duplicate:
        interrupt_worker(token, started.superseded)
        start_worker(
            token, turn.id, run_chat(token, turn.id, os.getenv("OPENAI_API_KEY"))
        )
    refresh_cookie(response, token)
    return {"id": str(turn.id)}


@router.post("/api/turns/{turn_id}/cancel")
async def cancel_turn(turn_id: UUID, request: Request):
    token = authenticated(request)
    try:
        cancelled = await state.store.finish(
            token, turn_id, "cancelled", "Reply cancelled."
        )
    except (psycopg.Error, KeyError) as exc:
        raise HTTPException(503, "Conversation storage is unavailable.") from exc
    if cancelled:
        interrupt_worker(token, turn_id)
    return {"cancelled": cancelled}


def wire_event(row):
    sequence = row["sequence"]
    turn = str(row["turn_id"])
    return (
        f"id: {sequence}\n"
        f"data: {json.dumps({'version': 1, 'sequence': sequence, 'event_id': str(sequence), 'turn_id': turn, 'correlation_id': turn, 'timestamp': row['created_at'].isoformat(), 'modality': row['modality'], 'type': row['type'], 'payload': row['payload']})}\n\n"
    )


@router.get("/api/events")
async def events(request: Request, after: int = 0):
    token = authenticated(request, read=True)
    try:
        if await state.store.snapshot(token) is None:
            raise HTTPException(401, "Your session expired. Reconnect to continue.")
    except (psycopg.Error, KeyError) as exc:
        raise HTTPException(503, "Conversation storage is unavailable.") from exc
    last = request.headers.get("last-event-id", "")
    if last.isascii() and last.isdecimal() and len(last) <= 18:
        after = max(after, int(last))

    async def stream():
        cursor = max(0, after)
        # Periodically return control to EventSource to reconnect with its last event ID.
        yield "retry: 800\n\n"
        heartbeat = asyncio.get_running_loop().time()
        while not await request.is_disconnected():
            try:
                pending, reset = await state.store.journal(token, cursor)
            except psycopg.Error:
                return
            if pending is None:
                yield "event: session-ended\ndata: {}\n\n"
                return
            if reset:
                yield "event: reset\ndata: {}\n\n"
                return
            for row in pending:
                cursor = row["sequence"]
                yield wire_event(row)
            if asyncio.get_running_loop().time() >= heartbeat + 12:
                yield ": heartbeat\n\n"
                heartbeat = asyncio.get_running_loop().time()
            await asyncio.sleep(0.20)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
