import asyncio
import json
from contextlib import asynccontextmanager
from typing import ClassVar
from uuid import uuid4

import anyio
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from supportpilot import voice
from supportpilot.main import app
from supportpilot.session_store import Start
from supportpilot.voice_provider import VoiceAnswer

ORIGIN = "http://127.0.0.1:8765"
SOCKET = "ws://127.0.0.1:8765/api/voice"
AUDIO = b"\0" * 4_800


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SUPPORTPILOT_LIVE_VOICE", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-placeholder")
    monkeypatch.setattr(voice.state, "store", FakeSessions())

    async def synthesize(_text):
        return b"synthetic wav"

    monkeypatch.setattr(voice, "synthesize", synthesize)
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as browser:
        yield browser


class FakeSessions:
    def __init__(self):
        self.histories = {}
        self.turns = {}
        self.latest = {}

    async def ensure(self, token):
        if token not in self.histories:
            token = uuid4().hex
            self.histories[token] = []
        return token, await self.snapshot(token)

    async def snapshot(self, token):
        if token in self.histories:
            return {"history": list(self.histories[token])}
        return None

    async def begin(self, token, turn_id, _modality):
        previous = self.turns.get(token)
        self.turns[token] = turn_id
        self.latest[token] = turn_id
        return Start(True, previous)

    @asynccontextmanager
    async def playback_current(self, token, turn_id, *, guard=False):
        yield self.latest.get(token) == turn_id

    async def progress(self, token, turn_id, kind, payload):
        return self.turns.get(token) == turn_id

    async def voice_metric(self, token, turn_id, stage, elapsed_ms):
        pass

    async def context(self, token, turn_id, text=None):
        if self.turns.get(token) != turn_id:
            return None
        if text:
            self.histories[token].append({"role": "user", "content": text})
        return self.histories[token][-6:]

    async def finish(self, token, turn_id, status, text, **kwargs):
        if self.turns.get(token) != turn_id:
            return False
        del self.turns[token]
        if status == "completed":
            self.histories[token].append({"role": "assistant", "content": text})
        return True


class FakeSocket:
    transcription_usage = None

    def __init__(self):
        self.queue, self.events = anyio.create_memory_object_stream(10)
        self.count = 0

    def __aiter__(self):
        return self.events

    async def send(self, raw):
        data = json.loads(raw)
        kind = data["type"]
        item = {"item_id": str(self.count)}
        if kind == "input_audio_buffer.append":
            await self.queue.send(
                json.dumps(
                    {
                        **item,
                        "type": voice.TRANSCRIPT_EVENT + "delta",
                        "delta": " test",
                    }
                )
            )
        if kind == "input_audio_buffer.commit":
            final = json.dumps(
                {
                    **item,
                    "type": voice.TRANSCRIPT_EVENT + "completed",
                    "transcript": "synthetic test",
                    "usage": self.transcription_usage,
                }
            )
            await self.queue.send(
                final
            )  # Completion can arrive before its acknowledgement.
            await self.queue.send(
                json.dumps({**item, "type": "input_audio_buffer.committed"})
            )
            await self.queue.send(final)
            self.count += 1


class FakeProvider:
    answers: ClassVar[list] = []

    def __init__(self, _key):
        self.socket = FakeSocket()

    @asynccontextmanager
    async def transcription(self):
        yield self.socket

    async def answer(self, messages):
        self.answers.append(messages)
        return VoiceAnswer("synthetic answer")


async def allowed():
    return True


def test_disabled_and_cross_origin_fail_before_using_provider(client, monkeypatch):
    assert (
        client.post(
            "/api/sessions", headers={"Origin": "http://untrusted.invalid"}
        ).status_code
        == 403
    )
    monkeypatch.delenv("SUPPORTPILOT_LIVE_VOICE")
    assert not client.post("/api/sessions").json()["voice_enabled"]
    client.cookies.clear()
    with pytest.raises(WebSocketDisconnect), client.websocket_connect(SOCKET):
        pass


def test_budget_fails_closed_before_provider_connection(client, monkeypatch):
    async def exhausted():
        return False

    def unexpected_provider(_):
        pytest.fail("Provider must not be instantiated after budget denial")

    monkeypatch.setattr(voice, "reserve_voice", exhausted)
    monkeypatch.setattr(voice, "OpenAIVoice", unexpected_provider)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json() == {
            "type": "error",
            "message": "Experiment budget exhausted.",
        }


def test_matched_transcription_is_once_and_history_survives_reconnect(
    client, monkeypatch
):
    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", FakeProvider)
    monkeypatch.setattr(FakeProvider, "answers", [])
    assert client.post("/api/sessions").json()["history"] == []
    for previous in (0, 2):
        with client.websocket_connect(SOCKET) as socket:
            ready = socket.receive_json()
            assert ready["type"] == "ready"
            assert len(ready["history"]) == previous
            socket.send_text("start")
            socket.send_bytes(AUDIO)
            assert socket.receive_json() == {
                "type": "partial",
                "generation": 1,
                "text": " test",
            }
            socket.send_bytes(AUDIO)
            socket.send_text("commit")
            assert socket.receive_json()["type"] == "partial"
            assert socket.receive_json() == {
                "type": "final",
                "generation": 1,
                "text": "synthetic test",
            }
            assert socket.receive_json() == {"type": "answer_request", "generation": 1}
            assert socket.receive_json() == {
                "type": "answer",
                "generation": 1,
                "text": "synthetic answer",
            }
            assert socket.receive_json() == {
                "type": "playback",
                "generation": 1,
                "wav": "c3ludGhldGljIHdhdg==",
            }
            socket.close()
            assert socket.receive()["type"] == "websocket.close"
    assert [len(messages) for messages in FakeProvider.answers] == [1, 3]
    assert len(client.post("/api/sessions").json()["history"]) == 4
    client.cookies.clear()
    assert client.post("/api/sessions").json()["history"] == []


@pytest.mark.parametrize(
    ("audio", "limit", "message"),
    [
        (b"\0", voice.MAX_AUDIO_BYTES, "Invalid voice input."),
        (AUDIO, len(AUDIO) - 2, "Audio limit reached. Reconnect to continue."),
    ],
)
def test_oversized_audio_budget_or_malformed_pcm_closes_connection(
    client,
    monkeypatch,
    audio,
    limit,
    message,
):
    monkeypatch.setattr(voice, "MAX_AUDIO_BYTES", limit)
    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", FakeProvider)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_text("start")
        socket.send_bytes(audio)
        assert socket.receive_json() == {"type": "error", "message": message}


def test_new_speech_cancels_an_answer_in_progress(client, monkeypatch):
    call_states = []

    class SlowFirstAnswer(FakeProvider):
        async def answer(self, messages):
            if not call_states:
                call_states.append("started")
                try:
                    await asyncio.Event().wait()
                finally:
                    call_states.append("cancelled")
            return VoiceAnswer("current answer")

    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", SlowFirstAnswer)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        for generation in (1, 2):
            socket.send_text("start")
            socket.send_bytes(AUDIO)
            socket.send_bytes(AUDIO)
            socket.send_text("commit")
            assert socket.receive_json()["type"] == "partial"
            assert socket.receive_json()["type"] == "partial"
            event = socket.receive_json()
            assert (event["type"], event["generation"]) == ("final", generation)
            assert socket.receive_json() == {
                "type": "answer_request",
                "generation": generation,
            }
        assert socket.receive_json() == {
            "type": "answer",
            "generation": 2,
            "text": "current answer",
        }
        assert socket.receive_json()["type"] == "playback"
        socket.close()
        assert socket.receive()["type"] == "websocket.close"
    assert call_states == ["started", "cancelled"]
    assert [
        message["role"] for message in client.post("/api/sessions").json()["history"]
    ] == [
        "user",
        "user",
        "assistant",
    ]


def commit_turn(socket, generation):
    socket.send_text("start")
    socket.send_bytes(AUDIO)
    socket.send_bytes(AUDIO)
    socket.send_text("commit")
    assert socket.receive_json()["type"] == "partial"
    assert socket.receive_json()["type"] == "partial"
    assert socket.receive_json()["type"] == "final"
    assert socket.receive_json() == {"type": "answer_request", "generation": generation}


def test_six_consecutive_replies_preserve_the_seventh_turn_limit(client, monkeypatch):
    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", FakeProvider)
    monkeypatch.setattr(FakeProvider, "answers", [])
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        for generation in range(1, 7):
            commit_turn(socket, generation)
            assert socket.receive_json()["type"] == "answer"
            assert socket.receive_json()["type"] == "playback"
        socket.send_text("start")
        assert socket.receive_json() == {
            "type": "error",
            "message": "Turn limit reached. Reconnect to continue.",
        }
    assert len(FakeProvider.answers) == 6


def test_answer_failure_recovers_in_same_connection_and_keeps_one_reservation(
    client, monkeypatch
):
    reservations = 0

    async def reserve():
        nonlocal reservations
        reservations += 1
        return True

    class LimitedOnce(FakeProvider):
        async def answer(self, messages):
            if len(messages) == 1:
                raise voice.AnswerFailure(
                    "rate_limit", "OpenAI is rate limiting answers.", 8
                )
            return VoiceAnswer("recovered answer")

    monkeypatch.setattr(voice, "reserve_voice", reserve)
    monkeypatch.setattr(voice, "OpenAIVoice", LimitedOnce)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        commit_turn(socket, 1)
        assert socket.receive_json() == {
            "type": "turn_error",
            "generation": 1,
            "reason": "rate_limit",
            "message": "OpenAI is rate limiting answers. Wait at least 8 seconds before trying again.",
        }
        commit_turn(socket, 2)
        assert socket.receive_json()["text"] == "recovered answer"
        assert socket.receive_json()["type"] == "playback"
        socket.close()
        assert socket.receive()["type"] == "websocket.close"
    assert reservations == 1
    assert [
        item["role"] for item in client.post("/api/sessions").json()["history"]
    ] == [
        "user",
        "user",
        "assistant",
    ]


def test_synthesis_failure_leaves_text_answer_available(client, monkeypatch):
    async def fail(_text):
        raise voice.PlaybackError

    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", FakeProvider)
    monkeypatch.setattr(voice, "synthesize", fail)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        commit_turn(socket, 1)
        assert socket.receive_json()["type"] == "answer"
        assert socket.receive_json() == {"type": "playback_error", "generation": 1}
        socket.close()
        assert socket.receive()["type"] == "websocket.close"
    assert [
        item["role"] for item in client.post("/api/sessions").json()["history"]
    ] == [
        "user",
        "assistant",
    ]


def test_shortened_answer_keeps_text_and_playback(client, monkeypatch):
    class CappedProvider(FakeProvider):
        async def answer(self, _messages):
            return VoiceAnswer("The fictional answer is blue.", shortened=True)

    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", CappedProvider)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        commit_turn(socket, 1)
        assert socket.receive_json() == {
            "type": "answer",
            "generation": 1,
            "text": "The fictional answer is blue.",
            "shortened": True,
        }
        assert socket.receive_json()["type"] == "playback"
        socket.close()
        assert socket.receive()["type"] == "websocket.close"


@pytest.mark.parametrize("queued", [False, True])
def test_same_session_new_turn_retires_committed_voice_playback(
    client, monkeypatch, queued
):
    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", FakeProvider)

    async def scenario():
        store = voice.state.store
        token, _ = await store.ensure(None)
        other, _ = await store.ensure(None)
        turn = uuid4()
        await store.begin(token, turn, "voice")
        emitted = asyncio.Queue()
        release = asyncio.Event()
        started = asyncio.Event()

        async def synthesize(_text):
            started.set()
            if not queued:
                await release.wait()
            return b"fixture PCM"

        monkeypatch.setattr(voice, "synthesize", synthesize)

        class Browser:
            async def send_json(self, value):
                await emitted.put(value["type"])

        connection = voice.VoiceConnection(Browser(), None, FakeProvider(None), token)
        connection.generation = 1
        task = asyncio.create_task(
            connection.generate(1, turn, [{"role": "user", "content": "test"}])
        )
        try:
            async with asyncio.timeout(3):
                assert await emitted.get() == "answer_request"
                assert await emitted.get() == "answer"
                await started.wait()
                await store.begin(other, uuid4(), "chat")
                assert store.latest[token] == turn
                if queued:
                    assert await emitted.get() == "playback"
                await store.begin(token, uuid4(), "chat")
                release.set()
                await task
                assert await emitted.get() == "playback_cancelled"
                assert emitted.empty()
                assert (await store.snapshot(token))["history"] == [
                    {"role": "assistant", "content": "synthetic answer"}
                ]
        finally:
            for pending in (task, connection.playback_watch):
                if pending:
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("raw_usage", "expected"),
    [
        (
            {"type": "duration", "seconds": 3},
            {"audio_seconds": 3, "estimated_usd": "0.000850000"},
        ),
        (
            {"type": "tokens", "input_tokens": 8, "output_tokens": 2},
            {"input_tokens": 8, "output_tokens": 2},
        ),
        (None, {"usage_status": "unavailable"}),
    ],
)
def test_transcription_usage_is_recorded_once_for_early_and_duplicate_finals(
    client,
    monkeypatch,
    raw_usage,
    expected,
):
    seen = []

    class SocketWithUsage(FakeSocket):
        transcription_usage = raw_usage

    class ProviderWithUsage(FakeProvider):
        def __init__(self, _key):
            self.socket = SocketWithUsage()

    async def capture(token, turn_id, kind, payload):
        if kind == "provider_usage":
            seen.append(payload)
        return voice.state.store.turns.get(token) == turn_id

    monkeypatch.setattr(voice.state.store, "progress", capture)
    monkeypatch.setattr(voice, "reserve_voice", allowed)
    monkeypatch.setattr(voice, "OpenAIVoice", ProviderWithUsage)
    assert client.post("/api/sessions").status_code == 200
    with client.websocket_connect(SOCKET) as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_text("start")
        socket.send_bytes(AUDIO)
        socket.send_bytes(AUDIO)
        socket.send_text("commit")
        assert socket.receive_json()["type"] == "partial"
        assert socket.receive_json()["type"] == "partial"
        assert socket.receive_json()["type"] == "final"
        assert socket.receive_json()["type"] == "answer_request"
        assert socket.receive_json()["type"] == "answer"
        assert socket.receive_json()["type"] == "playback"
        assert len(seen) == 1
        assert seen[0]["model"] == "gpt-live-transcribe"
        assert seen[0]["usage_source"] == "transcription"
        assert expected.items() <= seen[0].items()
        if "estimated_usd" not in expected:
            assert "estimated_usd" not in seen[0]
        socket.close()
        assert socket.receive()["type"] == "websocket.close"
