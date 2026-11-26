import asyncio
import base64
import json
import logging
import os
import secrets
import time
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, field

import psycopg
from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from websockets.asyncio.client import ClientConnection
from websockets.exceptions import WebSocketException

from .voice_playback import PlaybackError, synthesize
from .voice_provider import (
    SAMPLE_RATE,
    AnswerFailure,
    OpenAIVoice,
    VoiceProviderError,
    append_audio,
    bounded_text,
    send,
)

router = APIRouter()
logger = logging.getLogger("uvicorn.error")
COOKIE = "supportpilot_session"
SESSION_SECONDS = 1_800
MAX_SESSIONS = 64
CONNECTION_SECONDS = 75
MAX_TURNS = 6
MAX_AUDIO_BYTES = 60 * SAMPLE_RATE * 2
MAX_TURN_BYTES = 13 * SAMPLE_RATE * 2
MIN_TURN_BYTES = SAMPLE_RATE * 2 // 5
LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
TRANSCRIPT_EVENT = "conversation.item.input_audio_transcription."


class VoiceLimit(Exception):
    pass


class VoiceProtocolError(Exception):
    pass


@dataclass
class Session:
    expires_at: float
    messages: deque[dict[str, str]] = field(default_factory=lambda: deque(maxlen=6))

    def add(self, role: str, text: str) -> None:
        self.messages.append({"role": role, "content": text})


sessions: dict[str, Session] = {}
voice_slot = asyncio.Lock()


def local_origin(headers) -> bool:
    host = headers.get("host")
    return host in LOCAL_HOSTS and headers.get("origin") == f"http://{host}"


def voice_enabled() -> bool:
    return os.getenv("SUPPORTPILOT_LIVE_VOICE") == "1" and bool(
        os.getenv("OPENAI_API_KEY")
    )


@router.post("/api/sessions")
async def session(request: Request, response: Response) -> dict:
    if not local_origin(request.headers):
        raise HTTPException(403, "Origin denied.")
    if not voice_enabled():
        raise HTTPException(503, "Live voice is disabled.")
    now = time.monotonic()
    for token in list(sessions):
        if sessions[token].expires_at <= now:
            del sessions[token]
    token = request.cookies.get(COOKIE)
    current = sessions.get(token)
    if current is None:
        if len(sessions) >= MAX_SESSIONS:
            raise HTTPException(429, "Session capacity reached.")
        token = secrets.token_urlsafe(32)
        current = Session(now + SESSION_SECONDS)
        sessions[token] = current
    current.expires_at = now + SESSION_SECONDS
    response.set_cookie(
        COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict"
    )
    response.headers["Cache-Control"] = "no-store"
    return {"history": list(current.messages)}


async def reserve_voice() -> bool:
    # Charge the reservation before connecting. Keep it even after failures or restarts.
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"],
        connect_timeout=2,
        options="-c statement_timeout=2000",
    ) as db:
        cursor = await db.execute(
            "UPDATE m1_voice_budget SET reservations = reservations + 1 "
            "WHERE singleton AND reservations < 30 RETURNING reservations"
        )
        return await cursor.fetchone() is not None


class VoiceConnection:
    def __init__(
        self,
        browser: WebSocket,
        upstream: ClientConnection,
        provider: OpenAIVoice,
        current: Session,
    ):
        self.browser = browser
        self.upstream = upstream
        self.provider = provider
        self.session = current
        self.generation = 0
        self.total_bytes = 0
        self.turn_bytes = 0
        self.phase = "idle"
        self.item_id = None
        self.finished_items: set[str] = set()
        self.early_final = None
        self.answer_task = None

    async def emit(self, kind: str, **payload) -> None:
        await self.browser.send_json({"type": kind, **payload})

    async def from_browser(self) -> None:
        while True:
            message = await self.browser.receive()
            if message["type"] == "websocket.disconnect":
                return
            audio = message.get("bytes")
            if audio is not None:
                if (
                    self.phase != "recording"
                    or not 0 < len(audio) <= 4_800
                    or len(audio) % 2
                ):
                    raise VoiceProtocolError
                self.total_bytes += len(audio)
                self.turn_bytes += len(audio)
                if (
                    self.total_bytes > MAX_AUDIO_BYTES
                    or self.turn_bytes > MAX_TURN_BYTES
                ):
                    raise VoiceLimit("Audio limit reached. Reconnect to continue.")
                await append_audio(self.upstream, audio)
            elif message.get("text") == "start" and self.phase == "idle":
                if self.generation >= MAX_TURNS:
                    raise VoiceLimit("Turn limit reached. Reconnect to continue.")
                self.generation += 1
                if self.answer_task:
                    self.answer_task.cancel()
                    await asyncio.gather(self.answer_task, return_exceptions=True)
                    self.answer_task = None
                self.phase = "recording"
                self.turn_bytes = 0
                self.item_id = None
                self.early_final = None
            elif message.get("text") == "commit" and self.phase == "recording":
                if self.turn_bytes < MIN_TURN_BYTES:
                    raise VoiceProtocolError
                self.phase = "committing"
                await send(self.upstream, "input_audio_buffer.commit")
            else:
                raise VoiceProtocolError

    async def generate(self, generation: int, messages: list[dict[str, str]]) -> None:
        await self.emit("answer_request", generation=generation)
        logger.info("voice_turn generation=%d stage=answer_attempted", generation)
        try:
            answer = await self.provider.answer(messages)
        except asyncio.CancelledError:
            logger.info(
                "voice_turn generation=%d stage=answer_cancelled cause=%s",
                generation,
                "superseded" if generation != self.generation else "connection_ended",
            )
            raise
        except AnswerFailure as exc:
            if generation == self.generation:
                message = str(exc)
                if exc.retry_after:
                    message += (
                        f" Wait at least {exc.retry_after} seconds before trying again."
                    )
                elif exc.reason in {"rate_limit", "upstream"}:
                    message += " Wait briefly before trying again."
                await self.emit(
                    "turn_error",
                    generation=generation,
                    message=message,
                    reason=exc.reason,
                )
            return
        if generation == self.generation:
            self.session.add("assistant", answer.text)
            await self.emit(
                "answer",
                generation=generation,
                text=answer.text,
                **({"shortened": True} if answer.shortened else {}),
            )
            try:
                wav = await synthesize(answer.text)
            except asyncio.CancelledError:
                logger.info(
                    "voice_turn generation=%d stage=playback_cancelled", generation
                )
                raise
            except PlaybackError:
                logger.info(
                    "voice_turn generation=%d stage=playback_failed", generation
                )
                if generation == self.generation:
                    await self.emit("playback_error", generation=generation)
                return
            if generation == self.generation:
                logger.info("voice_turn generation=%d stage=playback_ready", generation)
                await self.emit(
                    "playback",
                    generation=generation,
                    wav=base64.b64encode(wav).decode("ascii"),
                )

    async def finish_transcript(self, text: str) -> None:
        generation = self.generation
        self.finished_items.add(self.item_id)
        text = bounded_text(text)
        if text:
            self.session.add("user", text)
        # Permit the next start once final reaches the client.
        self.phase = "idle"
        await self.emit("final", generation=generation, text=text)
        if text and generation == self.generation:
            self.answer_task = asyncio.create_task(
                self.generate(generation, list(self.session.messages))
            )

    async def from_provider(self) -> None:
        async for raw in self.upstream:
            event = json.loads(raw)
            kind = event["type"]
            item = event.get("item_id")
            if kind == "error":
                raise VoiceProviderError
            if self.phase == "idle" or not item or item in self.finished_items:
                continue
            if kind == TRANSCRIPT_EVENT + "delta":
                if self.item_id is None or item == self.item_id:
                    await self.emit(
                        "partial",
                        generation=self.generation,
                        text=bounded_text_delta(event["delta"]),
                    )
            elif kind == "input_audio_buffer.committed" and self.phase == "committing":
                self.item_id = item
                self.phase = "transcribing"
                if self.early_final and self.early_final[0] == item:
                    await self.finish_transcript(self.early_final[1])
            elif kind.endswith((".completed", ".failed")) and kind.startswith(
                TRANSCRIPT_EVENT
            ):
                text = event.get("transcript", "")
                if self.phase == "committing":
                    self.early_final = (item, text)
                elif self.phase == "transcribing" and item == self.item_id:
                    await self.finish_transcript(text)
        raise VoiceProviderError

    async def run(self) -> None:
        await self.emit("ready", history=list(self.session.messages))
        readers = [
            asyncio.create_task(reader())
            for reader in (self.from_browser, self.from_provider)
        ]
        try:
            done, _ = await asyncio.wait(readers, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        finally:
            if self.answer_task:
                readers.append(self.answer_task)
            for task in readers:
                task.cancel()
            await asyncio.gather(*readers, return_exceptions=True)


def bounded_text_delta(text: str) -> str:
    # Preserve separators between provider chunks.
    return text[:800]


@router.websocket("/api/voice")
async def voice(browser: WebSocket) -> None:
    current = sessions.get(browser.cookies.get(COOKIE))
    if (
        not local_origin(browser.headers)
        or current is None
        or current.expires_at <= time.monotonic()
    ):
        await browser.close(code=1008)
        return
    await browser.accept()
    error = None
    try:
        if not voice_enabled():
            raise VoiceLimit("Live voice is disabled.")
        try:
            await asyncio.wait_for(voice_slot.acquire(), timeout=1.5)
        except TimeoutError:
            raise VoiceLimit("Another voice connection is active.") from None
        try:
            if not await reserve_voice():
                raise VoiceLimit("Experiment budget exhausted.")
            provider = OpenAIVoice(os.environ["OPENAI_API_KEY"])
            async with asyncio.timeout(CONNECTION_SECONDS):
                async with provider.transcription() as upstream:
                    await VoiceConnection(browser, upstream, provider, current).run()
        finally:
            voice_slot.release()
    except (WebSocketDisconnect, OSError):
        return
    except VoiceLimit as exc:
        error = str(exc)
    except VoiceProtocolError:
        error = "Invalid voice input."
    except TimeoutError:
        error = "Voice time limit reached. Reconnect to continue."
    except (VoiceProviderError, WebSocketException, ValueError, KeyError):
        error = "Voice provider unavailable."
    except psycopg.Error:
        error = "Voice budget unavailable."
    with suppress(WebSocketDisconnect, RuntimeError, OSError):
        if error:
            await browser.send_json({"type": "error", "message": error})
        await browser.close()
