"""Synthetic adapters for the isolated M2 Compose project."""

import asyncio
import base64
import json
import os
from contextlib import asynccontextmanager

from supportpilot import conversation, voice
from supportpilot.main import app
from supportpilot.voice_provider import VoiceAnswer

__all__ = ["app"]

conversation.LOCAL_HOSTS.add(
    f"127.0.0.1:{int(os.getenv('SUPPORTPILOT_M2_FIXTURE_PORT', '18765'))}"
)


async def chat_reply(_key, messages, *, on_usage=None):
    first = "This is a streamed synthetic reply. "
    if "voice reference" in messages[-1]["content"].lower():
        found = any("cobalt" in message["content"].lower() for message in messages)
        result = (
            "Your voice reference is cobalt."
            if found
            else "No voice reference is available."
        )
    else:
        result = "The chat turn completed."
    if "cancel fixture" in messages[-1]["content"]:
        result = "This stale reply must never be saved."
    yield first
    await asyncio.sleep(1.2)
    yield result
    await asyncio.sleep(0.1)


class Transcription:
    def __init__(self):
        self.events = asyncio.Queue()
        self.marker = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.events.get()

    async def send(self, raw):
        event = json.loads(raw)
        if event["type"] == "input_audio_buffer.append":
            self.marker = base64.b64decode(event["audio"])[0]
        if event["type"] == "input_audio_buffer.commit":
            text = (
                "Hold synthetic playback."
                if self.marker == 3
                else "Remember my voice reference is cobalt."
                if self.marker == 2
                else "What is the chat reference?"
            )
            await self.events.put(
                json.dumps(
                    {
                        "type": "input_audio_buffer.committed",
                        "item_id": "synthetic-item",
                    }
                )
            )
            await self.events.put(
                json.dumps(
                    {
                        "type": voice.TRANSCRIPT_EVENT + "completed",
                        "item_id": "synthetic-item",
                        "transcript": text,
                    }
                )
            )


class VoiceFixture:
    def __init__(self, _key):
        pass

    @asynccontextmanager
    async def transcription(self):
        yield Transcription()

    async def answer(self, messages):
        if messages[-1]["content"] == "Hold synthetic playback.":
            return VoiceAnswer("This fixture waits before playback.")
        if "cobalt" in messages[-1]["content"].lower():
            return VoiceAnswer("I will remember your voice reference.")
        found = any("amber" in message["content"].lower() for message in messages)
        return VoiceAnswer(
            "Your chat reference is amber."
            if found
            else "No chat reference is available."
        )


conversation.stream_answer = chat_reply
voice.OpenAIVoice = VoiceFixture

synthesize = voice.synthesize


async def fixture_synthesis(text):
    if text == "This fixture waits before playback.":
        await asyncio.sleep(1.2)
    return await synthesize(text)


voice.synthesize = fixture_synthesis
