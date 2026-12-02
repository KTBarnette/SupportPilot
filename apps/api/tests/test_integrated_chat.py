import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import Response

from supportpilot import conversation
from supportpilot.agent import Reply
from supportpilot.rag.service import Result
from supportpilot.session_store import Start

DRAFT = "Give me six fictional support ticket titles with a short explanation for each."
INVOICE = "How long do I have to dispute an invoice?"
WEATHER = "Can you tell me tomorrow’s weather?"


@pytest.fixture
def integrated(monkeypatch):
    monkeypatch.setenv("SUPPORTPILOT_ENV", "production")
    monkeypatch.setenv("SUPPORTPILOT_RAG_MODE", "offline")
    monkeypatch.setenv("SUPPORTPILOT_ALLOW_PAID", "1")
    monkeypatch.setenv("SUPPORTPILOT_LIVE_CHAT", "1")
    monkeypatch.setenv("SUPPORTPILOT_RESERVATION_LIMIT_MILLS", "183")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-test-only")


@pytest.mark.parametrize(
    ("text", "retry", "reserve"),
    [
        (DRAFT, False, True),
        (INVOICE, False, False),
        (WEATHER, False, False),
        (None, True, True),
    ],
)
def test_integrated_admission(integrated, monkeypatch, text, retry, reserve):
    monkeypatch.setattr(conversation, "authenticated", lambda _: "synthetic-session")
    begin = AsyncMock(return_value=Start(True, duplicate=True))
    monkeypatch.setattr(conversation.state.store, "begin", begin)
    turn = conversation.TurnRequest(
        id=uuid4(), text=text, retry_of=uuid4() if retry else None
    )

    asyncio.run(conversation.create_turn(turn, None, Response()))

    begin.assert_awaited_once_with(
        "synthetic-session",
        turn.id,
        "chat",
        text,
        reserve_chat=reserve,
        retry_of=turn.retry_of,
    )


@pytest.mark.parametrize(
    ("question", "policy", "with_key", "streamed"),
    [
        (DRAFT, Result("escalate", "Handoff", "out_of_scope"), True, True),
        (DRAFT, Result("escalate", "Handoff", "out_of_scope"), False, False),
        (
            INVOICE,
            Result("answer", "45 calendar days", citations=("r03",)),
            True,
            False,
        ),
        (WEATHER, Result("escalate", "Handoff", "out_of_scope"), True, False),
    ],
)
def test_integrated_streaming_preserves_grounding(
    integrated, monkeypatch, question, policy, with_key, streamed
):
    if not with_key:
        monkeypatch.delenv("OPENAI_API_KEY")
    token, turn = "synthetic-session", uuid4()
    current = {"role": "user", "content": question}
    monkeypatch.setattr(
        conversation.state.store,
        "context",
        AsyncMock(
            return_value=[
                {"role": "user", "content": "My synthetic workspace details"},
                current,
            ]
        ),
    )
    monkeypatch.setattr(
        conversation.agent,
        "reply",
        AsyncMock(return_value=Reply(policy.text, policy=policy)),
    )
    finish, delta, note = AsyncMock(), AsyncMock(return_value=True), AsyncMock()
    monkeypatch.setattr(conversation.state.store, "finish", finish)
    monkeypatch.setattr(conversation.state.store, "delta", delta)
    monkeypatch.setattr(conversation, "note", note)

    async def stream(key, messages, *, on_usage):
        assert messages == [current]
        on_usage({"input_tokens": 50, "output_tokens": 15})
        yield "First "
        yield "second"

    monkeypatch.setattr(conversation, "stream_answer", stream)
    asyncio.run(
        conversation.run_chat(token, turn, "synthetic-test-only" if with_key else None)
    )

    if streamed:
        assert [call.args[-1] for call in delta.await_args_list] == ["First ", "second"]
        assert "provider_usage" in [call.args[2] for call in note.await_args_list]
        finish.assert_awaited_once_with(token, turn, "completed", "First second")
    else:
        delta.assert_not_called()
        finish.assert_awaited_once_with(
            token, turn, "completed", policy.text, policy=policy
        )
