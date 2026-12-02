import asyncio
import hmac
import json
import os
import re
from collections import Counter
from contextlib import aclosing
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import agent, config
from . import session_store as state
from .chat_provider import stream_answer
from .observability import note, recovery, usage_fields
from .rag import service as rag
from .tools import executor as tools
from .voice_provider import AnswerFailure, bounded_text

router = APIRouter()
COOKIE = "supportpilot_session"
REVIEWER_COOKIE = "__Host-supportpilot_session"
LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
WORKERS: dict[tuple[str, UUID], asyncio.Task] = {}


STREAMS: Counter[str] = Counter()
STREAMS_PER_SESSION = 4
MAX_STREAMS = 48


class ReplayInterrupted(Exception):
    def __init__(self, *, reset=False):
        self.reset = reset


class ScopedEventStream(StreamingResponse):
    def __init__(self, token, content, **kwargs):
        super().__init__(content, **kwargs)
        self.token = token

    async def stream_response(self, send):
        async def fenced_send(message):
            body = message.get("body", b"")
            if not body.startswith(b"id: "):
                await send(message)
                return
            sequence = int(body.split(b"\n", 1)[0][4:])
            try:
                async with asyncio.timeout(0.5):
                    async with state.store.replay_current(
                        self.token, sequence
                    ) as current:
                        if not current:
                            raise ReplayInterrupted(reset=True)
                        await send(message)
            except (TimeoutError, psycopg.Error):
                # Reconnect from the browser's last delivered event ID.
                raise ReplayInterrupted from None

        try:
            await super().stream_response(fenced_send)
        except ReplayInterrupted as exc:
            await send(
                {
                    "type": "http.response.body",
                    "body": b"event: reset\ndata: {}\n\n" if exc.reset else b"",
                    "more_body": False,
                }
            )

    async def __call__(self, scope, receive, send):
        if not config.production():
            await super().__call__(scope, receive, send)
            return
        if STREAMS[self.token] >= STREAMS_PER_SESSION or STREAMS.total() >= MAX_STREAMS:
            await JSONResponse(
                {"detail": "Too many open event streams."},
                status_code=429,
                headers={"Cache-Control": "no-store", "Retry-After": "2"},
            )(scope, receive, send)
            return
        STREAMS[self.token] += 1
        try:
            await super().__call__(scope, receive, send)
        finally:
            STREAMS[self.token] -= 1
            if not STREAMS[self.token]:
                del STREAMS[self.token]


def local_origin(headers, *, read=False):
    host = headers.get("host")
    origin = headers.get("origin")
    if config.production():
        allowed = config.release_config()
        return host == allowed.host and (
            origin == allowed.origin or (read and origin is None)
        )
    return host in LOCAL_HOSTS and (
        origin == f"http://{host}" or (read and origin is None)
    )


def voice_enabled():
    return (
        config.paid_enabled()
        and os.getenv("SUPPORTPILOT_LIVE_VOICE") == "1"
        and bool(os.getenv("OPENAI_API_KEY"))
    )


def chat_enabled():
    return rag.mode() == "offline" or live_chat_enabled()


def live_chat_enabled():
    return (
        config.paid_enabled()
        and os.getenv("SUPPORTPILOT_LIVE_CHAT") == "1"
        and bool(os.getenv("OPENAI_API_KEY"))
    )


PUBLIC_SUPPORT_DRAFT = re.compile(
    r"(?:please )?(?:(?:give|show) me|can you (?:give me|draft|write|list)|"
    r"draft|write|list|create|suggest|provide)"
    r"(?: (?:a|an|some|one|two|three|four|five|six|seven|eight|nine|ten|[1-9]|10))?"
    r"(?: more)?(?: (?:fictional|sample|example|generic|illustrative))?"
    r" (?:support|help desk|helpdesk) tickets?(?: (?:titles?|templates?|examples?))?"
    r"(?: with (?:a )?(?:short |brief )?(?:explanations?|descriptions?)(?: for each)?)?"
    r"[.!?]?",
    re.IGNORECASE,
)
PUBLIC_SUPPORT_GUIDANCE = re.compile(
    r"how (?:do|should|can) i (?:write|draft|format|structure) "
    r"(?:a |an )?(?:clear |good |helpful )?(?:support|help desk|helpdesk) ticket[.!?]?",
    re.IGNORECASE,
)


def public_support_prompt(text):
    question = " ".join((text or "").split())
    return bool(
        PUBLIC_SUPPORT_DRAFT.fullmatch(question)
        or PUBLIC_SUPPORT_GUIDANCE.fullmatch(question)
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


def session_cookie():
    return REVIEWER_COOKIE if config.production() else COOKIE


def candidate_session(cookies):
    token = cookies.get(session_cookie())
    if config.production() and (
        not token or not re.fullmatch(r"[a-zA-Z0-9_-]{43}", token)
    ):
        return None
    return token


def refresh_cookie(response, token):
    response.set_cookie(
        session_cookie(),
        token,
        max_age=state.SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=config.production(),
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/api/sessions")
async def sessions(request: Request, response: Response):
    if not local_origin(request.headers):
        raise HTTPException(403, "Origin denied.")
    try:
        candidate = candidate_session(request.cookies)
        if config.production():
            try:
                body = await request.json()
            except (ValueError, UnicodeError):
                body = None
            code = body.get("reviewer_code", "") if isinstance(body, dict) else ""
            allow = isinstance(code, str) and hmac.compare_digest(
                code.encode(errors="replace"),
                config.release_config().reviewer_code.encode(),
            )
            if not candidate and not allow:
                raise state.SessionAdmissionRequired
            token, snapshot = await state.store.ensure(candidate, allow_create=allow)
        else:
            token, snapshot = await state.store.ensure(candidate)
    except state.SessionAdmissionRequired as exc:
        raise HTTPException(401, "Reviewer access required.") from exc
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
    token = candidate_session(request.cookies)
    if not token:
        raise HTTPException(401, "Start or reconnect your conversation.")
    return token


class TurnRequest(BaseModel):
    id: UUID
    text: str | None = Field(default=None, min_length=1, max_length=800)
    retry_of: UUID | None = None


async def run_chat(token, turn_id, key):
    clock = asyncio.get_running_loop()
    started = clock.time()

    async def duration():
        await note(
            token,
            turn_id,
            "agent_duration",
            {"elapsed_ms": round((clock.time() - started) * 1000)},
        )

    try:
        async with asyncio.timeout(15):
            messages = await state.store.context(token, turn_id)
            if messages is None:
                return
            response = await agent.reply(token, turn_id, messages, key)
            if rag.mode() == "offline" and response is None:
                raise AnswerFailure(
                    "no_text", "Support could not resolve this request."
                )
            public_draft = (
                rag.mode() == "offline"
                and live_chat_enabled()
                and response is not None
                and response.policy is not None
                and response.policy.reason == "out_of_scope"
                and messages[-1]["role"] == "user"
                and public_support_prompt(messages[-1]["content"])
            )
            if response is not None and not public_draft:
                if not response.cancelled:
                    await duration()
                    await response.publish(state.store, token, turn_id)
                return
            if public_draft:
                # Public drafting needs only the submitted prompt, not the workspace history.
                messages = messages[-1:]
                await note(
                    token,
                    turn_id,
                    "prompt_profile",
                    {
                        "profile": "public_support_drafting_v1",
                        "context_messages": len(messages),
                    },
                )
            full = ""
            counts = {}
            async with aclosing(
                stream_answer(key, messages, on_usage=counts.update)
            ) as stream:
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
            usage = usage_fields(counts)
            if usage:
                await note(token, turn_id, "provider_usage", usage)
            await duration()
            await state.store.finish(token, turn_id, "completed", full.strip())
    except asyncio.CancelledError:
        # The route or superseding turn has already stopped the durable lease.
        raise
    except (AnswerFailure, TimeoutError) as exc:
        error = (
            exc
            if isinstance(exc, AnswerFailure)
            else AnswerFailure("timeout", "The reply timed out.")
        )
        message, failure = recovery(error)
        await duration()
        await state.store.finish(token, turn_id, "failed", message, failure=failure)
    except psycopg.Error:
        # The lease expires in PostgreSQL if storage cannot record the failure now.
        return


@router.post("/api/turns", status_code=202)
async def create_turn(turn: TurnRequest, request: Request, response: Response):
    token = authenticated(request)
    if not chat_enabled():
        raise HTTPException(503, "Live chat is disabled.")
    if (turn.text is None) == (turn.retry_of is None):
        raise HTTPException(422, "Enter a message or select a failed reply to retry.")
    text = bounded_text(tools.redact(turn.text)) if turn.text is not None else None
    if not turn.retry_of and not text:
        raise HTTPException(422, "Enter a message.")
    try:
        started = await state.store.begin(
            token,
            turn.id,
            "chat",
            text,
            reserve_chat=rag.mode() != "offline"
            or (
                live_chat_enabled()
                and (public_support_prompt(text) or turn.retry_of is not None)
            ),
            retry_of=turn.retry_of,
        )
    except state.RetryUnavailable as exc:
        if exc.wait_seconds:
            raise HTTPException(
                429,
                "This reply is still cooling down.",
                headers={"Retry-After": str(exc.wait_seconds)},
            ) from exc
        raise HTTPException(
            409, "This reply is no longer eligible for retry. Send a new message."
        ) from exc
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

    return ScopedEventStream(
        token,
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
