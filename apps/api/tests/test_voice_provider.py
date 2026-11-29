import asyncio
import json
import logging

import httpx
import pytest

from supportpilot import voice_provider as provider

MESSAGES = [{"role": "user", "content": "synthetic input marker"}]


def use_transport(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(
        provider.httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs),
    )


@pytest.mark.parametrize(
    ("status", "body", "reason", "wait"),
    [
        (429, {"error": {"code": "rate_limit_exceeded"}}, "rate_limit", 7),
        (429, {"error": {"code": "project_spend_limit_exceeded"}}, "quota", None),
        (403, {"error": {"code": "missing_scope"}}, "access", None),
        (503, {"error": {"code": "server_is_overloaded"}}, "upstream", 7),
        (
            200,
            {
                "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
            },
            "output_limit",
            None,
        ),
        (
            200,
            {"status": "completed", "output": [{"type": "message", "content": None}]},
            "no_text",
            None,
        ),
        (200, [{"status": "completed"}], "invalid_response", None),
    ],
)
def test_provider_failures_have_safe_distinct_diagnostics(
    monkeypatch, caplog, status, body, reason, wait
):
    attempted = 0

    def send(_request):
        nonlocal attempted
        attempted += 1
        if isinstance(body, dict) and "error" in body:
            body["error"]["message"] = "synthetic provider error body marker"
        return httpx.Response(
            status,
            json=body,
            headers={
                "Retry-After": "7",
                "x-ratelimit-limit-tokens": "synthetic header marker",
            },
        )

    caplog.set_level(logging.INFO, logger="uvicorn.error")
    use_transport(monkeypatch, send)
    with pytest.raises(provider.AnswerFailure) as failure:
        asyncio.run(provider.OpenAIVoice("synthetic auth marker").answer(MESSAGES))
    assert failure.value.reason == reason
    assert failure.value.retry_after == wait
    assert f"outcome={reason}" in caplog.text
    assert f"http_status={status}" in caplog.text
    if isinstance(body, dict) and "error" in body:
        assert f"provider_code={body['error']['code']}" in caplog.text
    assert "marker" not in caplog.text
    assert attempted == 1


def test_request_timeout_is_distinct_from_cancellation(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    monkeypatch.setattr(provider, "ANSWER_TIMEOUT", 0.02)

    async def receive_never(_request):
        await asyncio.sleep(1)
        pytest.fail("Request should have timed out")

    use_transport(monkeypatch, receive_never)
    with pytest.raises(provider.AnswerFailure) as failure:
        asyncio.run(provider.OpenAIVoice("synthetic auth marker").answer(MESSAGES))
    assert failure.value.reason == "timeout"
    assert "outcome=timeout http_status=None" in caplog.text


def test_cancelled_request_is_logged_without_turn_error(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="uvicorn.error")

    async def cancel_while_waiting():
        opened = asyncio.Event()

        async def stalled(_request):
            opened.set()
            await asyncio.sleep(1)
            pytest.fail("Request should have been cancelled")

        use_transport(monkeypatch, stalled)
        task = asyncio.create_task(
            provider.OpenAIVoice("synthetic auth marker").answer(MESSAGES)
        )
        await opened.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_while_waiting())
    assert "outcome=cancelled http_status=None" in caplog.text


def test_output_limit_uses_a_complete_sentence_without_another_request(
    monkeypatch, caplog
):
    requested = 0

    def send(request):
        nonlocal requested
        requested += 1
        assert b'"max_output_tokens":96' in request.content
        body = json.loads(request.content)
        assert body["instructions"] == provider.SUPPORT_INSTRUCTIONS
        assert body["model"] == "gpt-6-luna"
        assert body["reasoning"] == {"effort": "none"}
        return httpx.Response(
            200,
            json={
                "status": "incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
                "output": [
                    {
                        "type": "message",
                        "content": [
                            {
                                "type": "output_text",
                                "text": "Your fictional reference color is blue. It also means the reference can",
                            }
                        ],
                    }
                ],
                "usage": {
                    "output_tokens": 96,
                    "output_tokens_details": {"reasoning_tokens": 0},
                },
            },
        )

    caplog.set_level(logging.INFO, logger="uvicorn.error")
    use_transport(monkeypatch, send)
    result = asyncio.run(provider.OpenAIVoice("synthetic auth marker").answer(MESSAGES))
    assert result == provider.VoiceAnswer(
        "Your fictional reference color is blue.", shortened=True
    )
    assert requested == 1
    assert "outcome=shortened_output_limit http_status=200" in caplog.text
