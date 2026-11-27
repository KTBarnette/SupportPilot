"""Exercise the real API, trace journal, ownership and recovery against PostgreSQL."""

import asyncio
import os
from uuid import uuid4

import httpx
from m6_fixture import ATTEMPTS, HOST, app

from supportpilot import conversation
from supportpilot import session_store as state

BASE = f"http://{HOST}"


def browser():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=BASE, headers={"Origin": BASE}
    )


async def snapshot(client):
    response = await client.post("/api/sessions")
    assert response.status_code == 200
    return response.json()


async def admit(client, *, text=None, retry_of=None, turn=None):
    turn = turn or uuid4()
    request = (
        {"id": str(turn), "text": text}
        if text is not None
        else {
            "id": str(turn),
            "retry_of": str(retry_of),
        }
    )
    result = await client.post("/api/turns", json=request)
    if result.status_code == 202:
        token = client.cookies[conversation.COOKIE]
        if task := conversation.WORKERS.get((token, turn)):
            await task
    return turn, result


async def trace(client):
    result = await client.get("/api/observability")
    assert result.status_code == 200
    assert result.headers["Cache-Control"] == "no-store"
    assert result.headers["X-Frame-Options"] == "DENY"
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert result.headers["Referrer-Policy"] == "no-referrer"
    return result


async def main():
    assert not os.getenv("OPENAI_API_KEY")
    async with browser() as first, browser() as other:
        assert (await first.get("/api/observability")).status_code == 401
        await snapshot(first)
        await snapshot(other)
        assert (
            await first.get(
                "/api/observability", headers={"Origin": "https://foreign.invalid"}
            )
        ).status_code == 403
        assert (await trace(other)).json()["turns"] == []

        marker = "rate first M6_PRIVATE_PROMPT_TEST"
        initial, response = await admit(first, text=marker)
        assert response.status_code == 202
        original = await snapshot(first)
        assert original["retry"]["turn_id"] == str(initial)
        assert ATTEMPTS[marker] == 1
        _, early = await admit(first, retry_of=initial)
        assert early.status_code == 429 and int(early.headers["Retry-After"]) > 0
        _, foreign = await admit(other, retry_of=initial)
        assert foreign.status_code == 409
        token = first.cookies[conversation.COOKIE]
        async with state.connect() as db:
            await db.execute(
                """UPDATE support_events SET created_at=now() - interval '21 seconds'
                    WHERE session_id=%s AND turn_id=%s AND type='failed'""",
                (token, initial),
            )
        requested = uuid4()
        duplicate = await asyncio.gather(
            admit(first, retry_of=initial, turn=requested),
            admit(first, retry_of=initial, turn=requested),
        )
        assert all(item[1].status_code == 202 for item in duplicate)
        assert ATTEMPTS[marker] == 2
        stored = await snapshot(first)
        assert [m["content"] for m in stored["history"]] == [
            marker,
            "Recovered synthetic answer.",
        ]
        _, stale = await admit(first, retry_of=initial)
        assert stale.status_code == 409

        report = await trace(first)
        assert (
            marker not in report.text
            and token not in report.text
            and "sensitive adapter" not in report.text
        )
        assert (await trace(other)).json()["turns"] == []
        steps = [step for turn in report.json()["turns"] for step in turn["steps"]]
        assert any(step.get("reason") == "rate_limit" for step in steps)
        assert any(step.get("profile") == "canonical_support_v1" for step in steps)
        assert any(step.get("metric_kind") == "measured" for step in steps)
        usage = next(step for step in steps if step["type"] == "provider_usage")
        assert usage["input_tokens"] == 100 and usage["output_tokens"] == 20
        assert (
            usage["estimated_usd"] == "0.000020000"
            and usage["cost_kind"] == "estimate"
            and usage["model"] == "gpt-6-luna"
        )

        timeout, _ = await admit(first, text="timeout first synthetic case")
        await admit(first, retry_of=timeout)
        stored = await snapshot(first)
        assert stored["history"][-1]["content"] == "Recovered synthetic answer."
        assert all("Unfinished draft" not in m["content"] for m in stored["history"])
        always, _ = await admit(first, text="always times out synthetic case")
        failed_again, _ = await admit(first, retry_of=always)
        assert (await snapshot(first))["retry"] is None
        _, third = await admit(first, retry_of=failed_again)
        assert third.status_code == 409
        quota, _ = await admit(first, text="quota exhausted synthetic case")
        assert (await snapshot(first))["retry"] is None
        _, denied = await admit(first, retry_of=quota)
        assert denied.status_code == 409
        no_usage, _ = await admit(first, text="usage unavailable synthetic case")
        report = await trace(first)
        latest = report.json()["turns"][0]
        assert latest["turn_id"] == str(no_usage)
        assert all(step["type"] != "provider_usage" for step in latest["steps"])
        ninth, _ = await admit(first, text="another synthetic reply")
        retained = (await trace(first)).json()["turns"]
        assert len(retained) == 8 and retained[0]["turn_id"] == str(ninth)
        assert all(turn["turn_id"] != str(initial) for turn in retained)
        async with state.connect() as db:
            budget = await state.one(
                db,
                "SELECT reservations, chat_reservations, policy_seed_reservations FROM m1_voice_budget",
            )
        print(
            "Scoped diagnostics, HTTP headers, sanitized usage, timeout recovery, and one cooldown-aware retry passed."
        )
        print(
            f"Disposable reservation ledger changed by {sum(ATTEMPTS.values())} mock chat attempts. No network provider used."
        )
        assert budget["reservations"] == 0 and budget["policy_seed_reservations"] == 0
        assert budget["chat_reservations"] == sum(ATTEMPTS.values())


if __name__ == "__main__":
    asyncio.run(main())
