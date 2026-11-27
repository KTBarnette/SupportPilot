"""Deterministic recovery adapter. Exercises the real reservation path without external I/O."""

import os
from collections import Counter

from supportpilot import conversation
from supportpilot.main import app
from supportpilot.voice_provider import AnswerFailure

__all__ = ["app"]
assert not os.getenv("OPENAI_API_KEY")
HOST = "127.0.0.1:22765"
conversation.LOCAL_HOSTS.add(HOST)
ATTEMPTS = Counter()


def enabled():
    return True


async def model(_key, messages, *, on_usage=None):
    question = messages[-1]["content"]
    ATTEMPTS[question] += 1
    if "always times out" in question or (
        "timeout first" in question and ATTEMPTS[question] == 1
    ):
        yield "Unfinished draft. "
        raise AnswerFailure("timeout", "The synthetic provider timed out.")
    if "quota exhausted" in question:
        raise AnswerFailure("quota", "The synthetic quota is exhausted.")
    if "rate first" in question and ATTEMPTS[question] == 1:
        seconds = 1 if "browser" in question else 20
        raise AnswerFailure(
            "rate_limit", "The synthetic provider is rate limiting answers.", seconds
        )
    yield "Recovered synthetic answer."
    if on_usage and "usage unavailable" not in question:
        on_usage(
            {
                "input_tokens": 100,
                "output_tokens": 20,
                "ignored": "sensitive adapter data",
            }
        )


conversation.chat_enabled = enabled
conversation.stream_answer = model
