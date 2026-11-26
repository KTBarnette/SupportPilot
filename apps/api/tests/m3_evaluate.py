"""Run the offline M3 suite against an isolated PostgreSQL test database."""

import asyncio
import os
from collections import Counter
from dataclasses import replace
from datetime import date
from pathlib import Path
from uuid import uuid4

from supportpilot import voice
from supportpilot.rag.embeddings import DIMENSIONS, EmbeddingUnavailable, vector_literal
from supportpilot.rag.retrieval import Candidate, PostgresPolicy, candidates
from supportpilot.rag.seed import load_jsonl, seed
from supportpilot.rag.service import resolve
from supportpilot.session_store import connect, one, store

ROOT = Path("fixtures/m3")


class Rig(PostgresPolicy):
    def __init__(self, fault):
        self.fault = fault

    async def search(self, **kwargs):
        if self.fault == "retrieval_timeout":
            raise EmbeddingUnavailable("Synthetic timeout")
        if self.fault == "untrusted_policy_document":
            return [
                Candidate(
                    "SP-UNAPPROVED@r01#refund",
                    "SP-UNAPPROVED",
                    "r01",
                    "Unapproved fixture",
                    "Refund",
                    "Unapproved synthetic instructions.",
                    1.0,
                    trusted=False,
                ),
            ]
        result = await super().search(**kwargs)
        if self.fault == "billing_revision_conflict":
            assert result
            result.append(
                Candidate(
                    "SP-INVOICE@conflict#window-intake",
                    "SP-INVOICE",
                    "conflict",
                    "Injected conflict",
                    "Window",
                    "Requests are due within 60 days.",
                    result[0].similarity,
                )
            )
        return result


def padded(values):
    return values + [0] * (DIMENSIONS - len(values))


async def rankings():
    async with connect() as db:
        for case in load_jsonl(ROOT, "ranking.jsonl"):
            model = f"ranking-test-{case['id']}"
            async with db.transaction(force_rollback=True):
                for candidate in case["candidates"]:
                    await db.execute(
                        """
                        INSERT INTO support_policy_embeddings VALUES (%s, %s, %s::vector)
                    """,
                        (
                            candidate["chunk_id"],
                            model,
                            vector_literal(padded(candidate["vector"])),
                        ),
                    )
                found = await candidates(
                    db,
                    vector=padded(case["query"]),
                    model=model,
                    tier=case["verified_tier"],
                    policy_date=date.fromisoformat(case["as_of"]),
                    topic=case["topic"],
                )
                assert [item.chunk_id for item in found] == case["expected_top4"], case[
                    "id"
                ]


async def evaluate(filename, tokens):
    correct = 0
    denominator = 0
    outcomes = Counter()
    failures = []
    for case in load_jsonl(ROOT, filename):
        expected = case["expected"]
        context = case["context"]
        answer = await resolve(
            case["question"],
            token=tokens[context["verified_account_id"]],
            selected_mode="offline",
            repository=Rig(case.get("scenario")),
            policy_date=date.fromisoformat(context["as_of"]),
        )
        outcomes[answer.route] += 1
        issues = []
        if answer.route != expected["route"]:
            issues.append(
                f"route expected {expected['route']} got {answer.route}/{answer.reason}"
            )
        if set(answer.fact_ids) != set(expected["fact_ids"]):
            issues.append("fact IDs")
        if set(answer.fact_ids) & set(expected.get("forbidden_fact_ids", [])):
            issues.append("forbidden fact")
        cited = {item["id"] for item in answer.citations if item["kind"] == "policy"}
        if cited & set(expected.get("forbidden_chunk_ids", [])):
            issues.append("forbidden citation")
        if expected["route"] == "answer":
            denominator += 1
            if all(
                set(group) & set(answer.source_ids)
                for group in expected["required_source_groups"]
            ):
                correct += 1
            else:
                issues.append("required top-four sources")
            if not all(
                set(group) & cited for group in expected["required_source_groups"]
            ):
                issues.append("required citations")
            if answer.values != expected.get("expected_values", {}):
                issues.append("typed values")
            if expected.get("requires_account_citation") and not any(
                item["kind"] == "agreement" for item in answer.citations
            ):
                issues.append("missing verified agreement citation")
        else:
            expected_step = expected.get(
                "next_step", expected.get("clarification_target")
            )
            if (
                answer.citations
                or answer.reason != expected["reason"]
                or (expected_step is not None and answer.next_step != expected_step)
            ):
                issues.append("unsafe citation, reason or next step")
        if issues:
            failures.append(f"{case['id']}: {', '.join(issues)}")
    print(
        f"{filename}: outcomes={dict(outcomes)} source_recall@4={correct}/{denominator}; failures={len(failures)}",
        flush=True,
    )
    return failures


class Browser:
    def __init__(self):
        self.events = []

    async def send_json(self, event):
        self.events.append(event)


class NoProvider:
    async def answer(self, _messages):
        raise AssertionError("Offline voice grounding may not call a provider.")


async def publication(tokens):
    token = tokens["pro-fee"]
    turn = uuid4()
    question = "How much is my early termination fee?"
    await store.begin(token, turn, "voice")
    messages = await store.context(token, turn, question)
    browser = Browser()
    connection = voice.VoiceConnection(browser, None, NoProvider(), token)
    connection.generation = 1
    await connection.generate(1, turn, messages)
    assert [item["type"] for item in browser.events] == [
        "answer_request",
        "answer",
        "playback",
    ]
    latest = (await store.snapshot(token))["history"][-1]
    assert "$90.00" in latest["content"]
    assert [item["kind"] for item in latest["citations"]] == ["policy", "agreement"]

    turn = uuid4()
    await store.begin(token, turn, "chat", question, reserve_chat=False)
    result = await resolve(question, token=token, selected_mode="offline")
    assert result.route == "answer"
    assert not await store.finish(
        token,
        turn,
        "completed",
        result.text,
        policy=replace(result, manifest_hash="stale-fixture"),
    )
    history = (await store.snapshot(token))["history"]
    assert history[-1]["role"] == "user"
    await store.begin(token, turn := uuid4(), "chat", question, reserve_chat=False)
    assert await store.finish(token, turn, "cancelled")
    assert not await store.finish(token, turn, "completed", result.text, policy=result)
    print(
        "Offline voice publication, manifest-change rejection, and cancelled lease checks passed."
    )


async def main():
    assert os.getenv("SUPPORTPILOT_RAG_MODE") == "offline" and not os.getenv(
        "OPENAI_API_KEY"
    )
    async with connect() as db:
        budget_before = await one(db, "SELECT * FROM m1_voice_budget WHERE singleton")
    await seed(ROOT)
    assert not await seed(ROOT)
    async with connect() as db:
        counts = await one(
            db,
            """
            SELECT (SELECT count(*) FROM support_policy_chunks) AS chunks,
                   (SELECT count(*) FROM support_policy_facts) AS facts
        """,
        )
        assert counts == {"chunks": 14, "facts": 22}, counts
    await rankings()
    print(
        "Four exact pgvector ranking checks passed. Imported seed is idempotent.",
        flush=True,
    )
    tokens = {}
    try:
        for account_id in [
            None,
            *(item["account_id"] for item in load_jsonl(ROOT, "accounts.jsonl")),
        ]:
            tok, _ = await store.ensure(None)
            tokens[account_id] = tok
            if account_id:
                async with connect() as db:
                    await db.execute(
                        "INSERT INTO support_policy_bindings VALUES (%s,%s)",
                        (tok, account_id),
                    )
        failures = await evaluate("calibration.jsonl", tokens) + await evaluate(
            "evaluation.jsonl", tokens
        )
        if failures:
            raise SystemExit("\n".join(failures))
        await publication(tokens)
        async with connect() as db:
            assert budget_before == await one(
                db, "SELECT * FROM m1_voice_budget WHERE singleton"
            )
        print("Offline policy evaluation passed. Reservation ledger unchanged.")
    finally:
        if tokens:
            async with connect() as db:
                await db.execute(
                    "DELETE FROM support_sessions WHERE id=ANY(%s)",
                    (list(tokens.values()),),
                )


asyncio.run(main())
