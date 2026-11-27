"""Offline transcription substitute for the real browser-to-agent wire."""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import date

from supportpilot import conversation, voice
from supportpilot.main import app
from supportpilot.rag import retrieval
from supportpilot.tools import executor

__all__ = ["app"]
assert not os.getenv("OPENAI_API_KEY")
conversation.LOCAL_HOSTS.add("127.0.0.1:21765")
QUESTIONS = (
    "What early termination fee applies under my verified contract?",
    "Can I move to Enterprise, and what fee applies?",
    "Yes.",
    "Remember that my fictional voice reference is cobalt.",
)


class TranscriptionFixture:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.index = 0
        self.partial = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        return json.dumps(await self.queue.get())

    async def send(self, raw):
        kind = json.loads(raw)["type"]
        item = f"offline-{self.index}"
        text = QUESTIONS[min(self.index, len(QUESTIONS) - 1)]
        if kind == "input_audio_buffer.append" and not self.partial:
            self.partial = True
            await self.queue.put(
                {
                    "type": voice.TRANSCRIPT_EVENT + "delta",
                    "item_id": item,
                    "delta": text[:18],
                }
            )
        elif kind == "input_audio_buffer.commit":
            await self.queue.put(
                {"type": "input_audio_buffer.committed", "item_id": item}
            )
            await asyncio.sleep(0.10)
            await self.queue.put(
                {
                    "type": voice.TRANSCRIPT_EVENT + "completed",
                    "item_id": item,
                    "transcript": text,
                }
            )
            self.index += 1
            self.partial = False


class ProviderFixture:
    @asynccontextmanager
    async def transcription(self):
        yield TranscriptionFixture()

    async def answer(self, _):
        raise AssertionError("The canonical agent should handle both modalities.")


async def no_charge():
    return True


def supported():
    return True


def as_of():
    return date(2026, 11, 26)


read_subscription = executor.Execution.read_subscription


async def visibly_running(self, expected):
    await asyncio.sleep(1.20)
    return await read_subscription(self, expected)


voice.make_provider = ProviderFixture
voice.reserve_voice = no_charge
voice.voice_enabled = supported
conversation.voice_enabled = supported
retrieval.today = as_of
executor.Execution.read_subscription = visibly_running
