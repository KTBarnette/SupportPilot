import asyncio
import base64
import json
import logging
import os
from contextlib import suppress
from uuid import uuid4

import psycopg
from fastapi import (
    APIRouter,
    WebSocket,
    WebSocketDisconnect,
)
from websockets.asyncio.client import ClientConnection
from websockets.exceptions import WebSocketException

from . import access_jwt, agent
from . import session_store as state
from .config import budget_mills
from .conversation import (
    candidate_session,
    interrupt_worker,
    local_origin,
    start_worker,
    voice_enabled,
)
from .observability import note, recovery, usage_fields
from .tools import executor as tools
from .voice_playback import PlaybackError, spoken_excerpt, synthesize
from .voice_provider import (
    SAMPLE_RATE,
    TRANSCRIBE_MODEL,
    AnswerFailure,
    OpenAIVoice,
    VoiceAnswer,
    VoiceProviderError,
    append_audio,
    bounded_text,
    send,
)

router = APIRouter()
logger = logging.getLogger("uvicorn.error")
CONNECTION_SECONDS = 75
MAX_TURNS = 6
MAX_AUDIO_BYTES = 60 * SAMPLE_RATE * 2
MAX_TURN_BYTES = 13 * SAMPLE_RATE * 2
MIN_TURN_BYTES = SAMPLE_RATE * 2 // 5
TRANSCRIPT_EVENT = "conversation.item.input_audio_transcription."


class VoiceLimit(Exception):
    pass


class VoiceProtocolError(Exception):
    pass


voice_slot = asyncio.Lock()


def make_provider():
    return OpenAIVoice(os.environ["OPENAI_API_KEY"])


async def reserve_voice() -> bool:
    # Charge the reservation before connecting. Keep it even after failures or restarts.
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"],
        connect_timeout=2,
        options="-c statement_timeout=2000",
    ) as db:
        cursor = await db.execute(
            "UPDATE m1_voice_budget SET reservations = reservations + 1 "
            "WHERE singleton AND reservations * 30 + chat_reservations + policy_seed_reservations + 30 <= %s RETURNING reservations",
            (budget_mills(),),
        )
        return await cursor.fetchone() is not None


class VoiceConnection:
    def __init__(
        self,
        browser: WebSocket,
        upstream: ClientConnection,
        provider: OpenAIVoice,
        token: str,
    ):
        self.browser = browser
        self.upstream = upstream
        self.provider = provider
        self.token = token
        self.turn_id = None
        self.generation = 0
        self.total_bytes = 0
        self.turn_bytes = 0
        self.phase = "idle"
        self.item_id = None
        self.finished_items: set[str] = set()
        self.early_final = None
        self.answer_task = None
        self.playback_watch = None
        self.transcription_started = None
        self.turns = {}
        self.reported_stops = set()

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
                if self.playback_watch:
                    self.playback_watch.cancel()
                    await asyncio.gather(self.playback_watch, return_exceptions=True)
                    self.playback_watch = None
                turn_id = uuid4()
                started = await state.store.begin(self.token, turn_id, "voice")
                if not started.accepted:
                    raise VoiceLimit("Your session expired. Reconnect to continue.")
                interrupt_worker(self.token, started.superseded)
                if self.answer_task:
                    self.answer_task.cancel()
                    self.answer_task = None
                self.turn_id = turn_id
                self.turns[self.generation] = turn_id
                self.phase = "recording"
                self.turn_bytes = 0
                self.item_id = None
                self.early_final = None
            elif message.get("text") == "commit" and self.phase == "recording":
                if self.turn_bytes < MIN_TURN_BYTES:
                    raise VoiceProtocolError
                self.phase = "committing"
                self.transcription_started = asyncio.get_running_loop().time()
                await send(self.upstream, "input_audio_buffer.commit")
            elif await self.browser_metric(message.get("text")):
                continue
            else:
                raise VoiceProtocolError

    async def browser_metric(self, raw):
        if not raw or not raw.startswith("{"):
            return False
        try:
            value = json.loads(raw)
        except ValueError:
            return False
        if not isinstance(value, dict) or set(value) != {
            "type",
            "generation",
            "elapsed_ms",
        }:
            return False
        generation, elapsed = value["generation"], value["elapsed_ms"]
        if (
            value["type"] != "render_stop"
            or type(generation) is not int
            or generation not in self.turns
            or type(elapsed) is not int
            or not 0 <= elapsed <= 5000
        ):
            return False
        if generation not in self.reported_stops:
            self.reported_stops.add(generation)
            with suppress(psycopg.Error):
                await state.store.voice_metric(
                    self.token, self.turns[generation], "render_stop", elapsed
                )
        return True

    async def metric(self, turn_id, stage, start):
        if start is not None:
            elapsed = round((asyncio.get_running_loop().time() - start) * 1000)
            with suppress(psycopg.Error):
                await state.store.voice_metric(self.token, turn_id, stage, elapsed)

    async def watch_playback(self, generation, turn_id):
        while generation == self.generation:
            async with state.store.playback_current(self.token, turn_id) as current:
                if not current:
                    await self.emit("playback_cancelled", generation=generation)
                    return
            await asyncio.sleep(0.20)

    async def generate(
        self, generation: int, turn_id, messages: list[dict[str, str]]
    ) -> None:
        await self.emit("answer_request", generation=generation)
        logger.info("voice_turn generation=%d stage=answer_attempted", generation)
        processing_started = asyncio.get_running_loop().time()
        try:
            async with asyncio.timeout(16):
                response = await agent.reply(
                    self.token, turn_id, messages, os.getenv("OPENAI_API_KEY")
                )
                if response and response.cancelled:
                    return
                answer = (
                    VoiceAnswer(response.text)
                    if response
                    else await self.provider.answer(messages)
                )
            usage = usage_fields(answer.usage)
            if usage:
                await note(self.token, turn_id, "provider_usage", usage)
            await self.metric(turn_id, "agent", processing_started)
        except TimeoutError:
            if await state.store.finish(
                self.token, turn_id, "failed", "The reply timed out. Ask again."
            ):
                await self.emit(
                    "turn_error",
                    generation=generation,
                    message="The reply timed out. Ask again.",
                    reason="timeout",
                )
            return
        except asyncio.CancelledError:
            logger.info(
                "voice_turn generation=%d stage=answer_cancelled cause=%s",
                generation,
                "superseded" if generation != self.generation else "connection_ended",
            )
            raise
        except AnswerFailure as exc:
            if generation == self.generation:
                message, failure = recovery(exc)
                if not await state.store.finish(
                    self.token, turn_id, "failed", message, failure=failure
                ):
                    return
                await self.emit(
                    "turn_error",
                    generation=generation,
                    message=message,
                    reason=exc.reason,
                )
            return
        if generation != self.generation:
            return
        published = await (
            response.publish(state.store, self.token, turn_id)
            if response
            else state.store.finish(self.token, turn_id, "completed", answer.text)
        )
        if published:
            await self.emit(
                "answer",
                generation=generation,
                text=answer.text,
                **({"shortened": True} if answer.shortened else {}),
            )
            self.playback_watch = asyncio.create_task(
                self.watch_playback(generation, turn_id)
            )
            synthesis_started = asyncio.get_running_loop().time()
            try:
                spoken = spoken_excerpt(answer.text)
                wav = await synthesize(spoken)
                await self.metric(turn_id, "synthesis", synthesis_started)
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
                # Serialize final delivery with canonical turn admission. The watcher
                # also retires audio already queued when a newer turn is admitted.
                async with state.store.playback_current(
                    self.token, turn_id, guard=True
                ) as current:
                    if current:
                        try:
                            async with asyncio.timeout(0.5):
                                await self.emit(
                                    "playback",
                                    generation=generation,
                                    wav=base64.b64encode(wav).decode("ascii"),
                                )
                        except TimeoutError:
                            await self.emit("playback_error", generation=generation)

    async def finish_transcript(self, text: str, usage: dict) -> None:
        generation = self.generation
        turn_id = self.turn_id
        self.finished_items.add(self.item_id)
        await note(self.token, turn_id, "provider_usage", usage)
        await self.metric(turn_id, "transcription", self.transcription_started)
        self.transcription_started = None
        text = bounded_text(tools.redact(text))
        messages = (
            await state.store.context(self.token, turn_id, text) if text else None
        )
        if not text:
            await state.store.finish(
                self.token, turn_id, "failed", "No speech transcribed."
            )
        self.phase = "idle"
        await self.emit("final", generation=generation, text=text if messages else "")
        if messages and generation == self.generation:
            self.answer_task = start_worker(
                self.token, turn_id, self.generate(generation, turn_id, messages)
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
                        text=bounded_text_delta(tools.redact(event["delta"])),
                    )
            elif kind == "input_audio_buffer.committed" and self.phase == "committing":
                self.item_id = item
                self.phase = "transcribing"
                if self.early_final and self.early_final[0] == item:
                    await self.finish_transcript(*self.early_final[1:])
            elif kind.endswith((".completed", ".failed")) and kind.startswith(
                TRANSCRIPT_EVENT
            ):
                text = event.get("transcript", "")
                raw = event.get("usage")
                counts = {}
                if isinstance(raw, dict):
                    if raw.get("type") == "duration":
                        counts = {"audio_seconds": raw.get("seconds")}
                    elif raw.get("type") == "tokens":
                        counts = raw
                usage = usage_fields(
                    counts, model=TRANSCRIBE_MODEL, source="transcription"
                )
                if self.phase == "committing":
                    self.early_final = (item, text, usage)
                elif self.phase == "transcribing" and item == self.item_id:
                    await self.finish_transcript(text, usage)
        raise VoiceProviderError

    async def run(self) -> None:
        snapshot = await state.store.snapshot(self.token)
        if snapshot is None:
            raise VoiceLimit("Your session expired. Reconnect to continue.")
        await self.emit("ready", history=snapshot["history"])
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
            if self.playback_watch:
                readers.append(self.playback_watch)
            for task in readers:
                task.cancel()
            await asyncio.gather(*readers, return_exceptions=True)
            if self.turn_id is not None:
                with suppress(psycopg.Error):
                    await state.store.finish(
                        self.token, self.turn_id, "cancelled", "Voice disconnected."
                    )


def bounded_text_delta(text: str) -> str:
    # Preserve separators between provider chunks.
    return text[:800]


@router.websocket("/api/voice")
async def voice(browser: WebSocket) -> None:
    if not await access_jwt.authorized(browser.headers):
        await browser.close(code=1008)
        return
    token = candidate_session(browser.cookies)
    if not local_origin(browser.headers) or not token:
        await browser.close(code=1008)
        return
    try:
        if await state.store.snapshot(token) is None:
            await browser.close(code=1008)
            return
    except (psycopg.Error, KeyError):
        await browser.close(code=1011)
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
            provider = make_provider()
            async with asyncio.timeout(CONNECTION_SECONDS):
                async with provider.transcription() as upstream:
                    await VoiceConnection(browser, upstream, provider, token).run()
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
