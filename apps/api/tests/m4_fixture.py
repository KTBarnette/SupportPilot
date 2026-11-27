"""Credential-free synthetic tools stack."""

import asyncio
import os
from datetime import date

from supportpilot import conversation
from supportpilot.main import app
from supportpilot.rag import retrieval
from supportpilot.tools import executor

assert not os.getenv("OPENAI_API_KEY")
conversation.LOCAL_HOSTS.add("127.0.0.1:20765")
__all__ = ["app"]

retrieval.today = lambda: date(2026, 11, 26)
read_subscription = executor.Execution.read_subscription


async def visible_read(self, expected):
    await asyncio.sleep(0.45)
    return await read_subscription(self, expected)


executor.Execution.read_subscription = visible_read
