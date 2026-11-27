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
    assert requests[0]["model"] == "gpt-6-luna"
    assert requests[0]["reasoning"] == {"effort": "none"}
    assert requests[0]["stream"] is True
    assert requests[0]["store"] is False
    assert requests[0]["max_output_tokens"] > ANSWER_TOKENS


def test_disconnected_provider_does_not_signal_completion(monkeypatch):
    use_responses(
        monkeypatch, [{"type": "response.output_text.delta", "delta": "Unfinished"}]
    )
    with pytest.raises(AnswerFailure, match="ended before"):
        asyncio.run(collect())


def test_chat_reports_only_allowed_token_counts_from_completion(monkeypatch):
    counts = []
    use_responses(
        monkeypatch,
        [
            {"type": "response.output_text.delta", "delta": "Answer."},
            {
                "type": "response.completed",
                "response": {
                    "instructions": "Internal input marker",
                    "usage": {
                        "input_tokens": 0,
                        "output_tokens": 20,
                        "vendor_metadata": "Private marker",
                    },
                },
            },
        ],
    )

    async def collect_usage():
        return [
            chunk
            async for chunk in chat_provider.stream_answer(
                "synthetic-key",
                [{"role": "user", "content": "Fictional input."}],
                on_usage=counts.append,
            )
        ]

    assert asyncio.run(collect_usage()) == ["Answer."]
    assert counts == [{"input_tokens": 0, "output_tokens": 20}]


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({"error": {"code": "rate_limit_exceeded"}}, "rate_limit"),
        ({"error": {"code": "insufficient_quota"}}, "quota"),
    ],
)
def test_chat_429_classifies_cooldown_without_resubmitting(monkeypatch, body, reason):
    client = httpx.AsyncClient
    requests = []

    def reject(request):
        requests.append(request.url)
        return httpx.Response(429, json=body, headers={"Retry-After": "7"})

    monkeypatch.setattr(
        chat_provider.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(reject), **kw),
    )
    with pytest.raises(AnswerFailure) as thrown:
        asyncio.run(collect())
    assert len(requests) == 1 and thrown.value.reason == reason
    assert thrown.value.retry_after == (7 if reason == "rate_limit" else None)


def test_diagnostics_preserve_historical_model_and_allowlist_persisted_usage():
    from datetime import UTC, datetime

    from supportpilot.observability import public_step

    now = datetime.now(UTC)
    row = {
        "type": "provider_usage",
        "created_at": now,
        "payload": {
            "model": "gpt-5-nano",
            "input_tokens": 100,
            "output_tokens": 20,
        },
    }
    old = public_step(row, now)
    assert old["model"] == "gpt-5-nano"
    assert old["estimated_usd"] == "0.000013000"

    row["payload"]["model"] = "gpt-6-luna"
    current = public_step(row, now)
    assert current["model"] == "gpt-6-luna"
    assert current["estimated_usd"] == "0.000020000"

    row["payload"]["model"] = "synthetic-unrecognized-model"
    assert public_step(row, now) == {"type": "provider_usage", "elapsed_ms": 0}
