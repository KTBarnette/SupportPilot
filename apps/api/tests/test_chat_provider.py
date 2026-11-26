import asyncio
import json

import httpx
import pytest

from supportpilot import chat_provider
from supportpilot.voice_provider import ANSWER_TOKENS, AnswerFailure


def use_responses(monkeypatch, events):
    client = httpx.AsyncClient
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        wire = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
        return httpx.Response(
            200, text=wire, headers={"Content-Type": "text/event-stream"}
        )

    monkeypatch.setattr(
        chat_provider.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(respond), **kw),
    )
    return requests


async def collect():
    return [
        chunk
        async for chunk in chat_provider.stream_answer(
            "synthetic-key",
            [{"role": "user", "content": "Fictional help request."}],
        )
    ]


def test_chat_forwards_provider_events_incrementally_and_keeps_its_own_output_limit(
    monkeypatch,
):
    requests = use_responses(
        monkeypatch,
        [
            {"type": "response.created"},
            {"type": "response.output_text.delta", "delta": "First "},
            {"type": "response.output_text.delta", "delta": "answer."},
            {"type": "response.completed"},
        ],
    )
    assert asyncio.run(collect()) == ["First ", "answer."]
    assert len(requests) == 1
    assert requests[0]["stream"] is True
    assert requests[0]["store"] is False
    assert requests[0]["max_output_tokens"] > ANSWER_TOKENS


def test_disconnected_provider_does_not_signal_completion(monkeypatch):
    use_responses(
        monkeypatch, [{"type": "response.output_text.delta", "delta": "Unfinished"}]
    )
    with pytest.raises(AnswerFailure, match="ended before"):
        asyncio.run(collect())
