import asyncio

import httpx
import pytest

from supportpilot.rag import embeddings


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        (
            {"prompt_tokens": 10, "total_tokens": 10},
            {"input_tokens": 10, "estimated_usd": "0.000000200"},
        ),
        (None, {"usage_status": "unavailable"}),
    ],
)
def test_live_embedding_reports_usage_without_inventing_output_tokens(
    monkeypatch, usage, expected
):
    reports = []

    def respond(request):
        assert request.url.host == "api.openai.com"
        return httpx.Response(
            200,
            json={
                "data": [{"index": 0, "embedding": [1.0] * embeddings.DIMENSIONS}],
                "usage": usage,
            },
        )

    async def report(fields):
        reports.append(fields)

    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        embeddings.httpx,
        "AsyncClient",
        lambda **kwargs: client_class(transport=httpx.MockTransport(respond), **kwargs),
    )
    vectors = asyncio.run(
        embeddings.embed(
            ["synthetic query"],
            mode="live",
            key="synthetic-auth",
            report_usage=report,
        )
    )
    assert len(vectors) == 1
    assert len(reports) == 1
    assert reports[0]["usage_source"] == "embedding"
    assert expected.items() <= reports[0].items()
    assert "output_tokens" not in reports[0]
    if usage is None:
        assert "estimated_usd" not in reports[0]
