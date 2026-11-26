import asyncio
import base64
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

TRANSCRIBE_MODEL = "gpt-live-transcribe"
ANSWER_MODEL = "gpt-5-nano"
SAMPLE_RATE = 24_000
ANSWER_TOKENS = 96
MESSAGE_BYTES = 800
INSTRUCTIONS = (
    "You are SupportPilot in a fictional support voice test. Reply in one or two brief "
    "sentences. Use conversation context for harmless memory checks. Do not claim to "
    "know account details or policy, perform actions, or ask for personal data."
)


class VoiceProviderError(Exception):
    pass


def bounded_text(text: str) -> str:
    return text.encode("utf-8")[:MESSAGE_BYTES].decode("utf-8", errors="ignore").strip()


class OpenAIVoice:
    def __init__(self, key: str):
        self.headers = {"Authorization": f"Bearer {key}"}

    @asynccontextmanager
    async def transcription(self) -> AsyncIterator[ClientConnection]:
        try:
            async with connect(
                "wss://api.openai.com/v1/realtime?intent=transcription",
                additional_headers=self.headers,
                proxy=None,
                open_timeout=8,
                close_timeout=1,
                max_size=65_536,
            ) as socket:
                async with asyncio.timeout(8):
                    await send(
                        socket,
                        "session.update",
                        session={
                            "type": "transcription",
                            "audio": {
                                "input": {
                                    "format": {
                                        "type": "audio/pcm",
                                        "rate": SAMPLE_RATE,
                                    },
                                    "transcription": {"model": TRANSCRIBE_MODEL},
                                    "turn_detection": None,
                                }
                            },
                        },
                    )
                    async for raw in socket:
                        event = json.loads(raw)
                        if event["type"] == "error":
                            raise VoiceProviderError
                        if event["type"] == "session.updated":
                            break
                    else:
                        raise VoiceProviderError
                yield socket
        except (OSError, TimeoutError, WebSocketException, ValueError, KeyError) as exc:
            raise VoiceProviderError from exc

    async def answer(self, messages: list[dict[str, str]]) -> str:
        try:
            async with asyncio.timeout(12):
                async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
                    response = await client.post(
                        "https://api.openai.com/v1/responses",
                        headers=self.headers,
                        json={
                            "model": ANSWER_MODEL,
                            "instructions": INSTRUCTIONS,
                            "input": messages,
                            "max_output_tokens": ANSWER_TOKENS,
                            "reasoning": {"effort": "minimal"},
                            "store": False,
                        },
                    )
                    response.raise_for_status()
                    body = response.json()
                    if body["status"] != "completed":
                        raise VoiceProviderError
                    result = bounded_text(
                        " ".join(
                            part["text"]
                            for item in body["output"]
                            if item["type"] == "message"
                            for part in item["content"]
                            if part["type"] == "output_text"
                        )
                    )
                    if not result:
                        raise VoiceProviderError
                    return result
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError) as exc:
            raise VoiceProviderError from exc


async def send(socket: ClientConnection, kind: str, **payload) -> None:
    await socket.send(json.dumps({"type": kind, **payload}))


async def append_audio(socket: ClientConnection, audio: bytes) -> None:
    await send(
        socket,
        "input_audio_buffer.append",
        audio=base64.b64encode(audio).decode("ascii"),
    )
