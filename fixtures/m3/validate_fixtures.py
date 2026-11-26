"""Validate synthetic M3 artifacts offline using the Python standard library."""

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
TIERS = {"Starter", "Professional", "Enterprise"}


def load(name):
    with (ROOT / name).open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def index(rows, key):
    values = {row[key]: row for row in rows}
    assert len(values) == len(rows), f"Duplicate {key}"
    return values


def effective(row, when):
    start = date.fromisoformat(row["effective_from"])
    end = row["effective_to"]
    return start <= when and (end is None or when < date.fromisoformat(end))


def allowed(row, tier, when, topic=None):
    return (
        effective(row, when)
        and row["source_origin"] == "synthetic_approved"
        and (row["visibility"] == "public" or tier in row["tiers"])
        and (topic is None or row["topic"] == topic)
    )


def fee_cents(agreement):
    if agreement["kind"] == "month_to_month" or agreement.get("rule") == "WAIVED":
        return 0
    assert agreement["rule"] == "FEE20"
    basis = agreement["periods_remaining"] * agreement["eligible_charge_per_period_usd_cents"]
    return int((Decimal(basis) * Decimal("0.20")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def satisfied(predicate, account):
    if account is None:
        return False
    agreement = account["agreement"]
    state = agreement["state"]
    kind = agreement.get("kind")
    rule = agreement.get("rule")
    return {
        "verified_tier": True,
        "verified_enterprise": account["tier"] == "Enterprise",
        "verified_owner": account["verified_role"] == "owner",
        "active_workspace": account["workspace_active"],
        "current_agreement": state == "current",
        "verified_agreement": state == "current",
        "tier_starter_or_professional": account["tier"] in {"Starter", "Professional"},
        "fee20": kind == "fixed_term" and rule == "FEE20",
        "waived": kind == "fixed_term" and rule == "WAIVED",
        "month_to_month": kind == "month_to_month",
        "valid_fee_fields": all(
            type(agreement.get(field)) is int and agreement[field] >= 0
            for field in ("periods_remaining", "eligible_charge_per_period_usd_cents")
        ),
    }[predicate]


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / math.sqrt(sum(x*x for x in a) * sum(y*y for y in b))


def main():
    docs = load("corpus.jsonl")
    revisions = defaultdict(list)
    chunks, texts = {}, {}
    for doc in docs:
        assert set(doc["tiers"]) <= TIERS
        assert bool(doc["tiers"]) == (doc["visibility"] == "verified_tier")
        source = (ROOT / doc["source_path"]).read_text(encoding="utf-8")
        assert doc["title"] in source.splitlines()[0]
        assert f'revision {doc["revision"]}.' in source
        starts = re.split(r"^## (.+)$", source, flags=re.MULTILINE)
        sections = dict(zip(starts[1::2], starts[2::2], strict=True))
        assert len(sections) == len(doc["sections"])
        for section in doc["sections"]:
            chunk_id = section["chunk_id"]
            assert chunk_id == f'{doc["policy_id"]}@{doc["revision"]}#{section["section_id"]}'
            assert chunk_id not in chunks
            chunks[chunk_id] = doc
            texts[chunk_id] = sections[section["heading"]]
        revisions[doc["policy_id"]].append(doc)

    for policy_rows in revisions.values():
        ordered = sorted(policy_rows, key=lambda row: row["effective_from"])
        for left, right in zip(ordered, ordered[1:]):
            assert left["effective_to"] is not None
            assert date.fromisoformat(left["effective_to"]) <= date.fromisoformat(right["effective_from"])

    facts = index(load("facts.jsonl"), "fact_id")
    for fact in facts.values():
        assert fact["evidence"] and all(span in texts[fact["chunk_id"]] for span in fact["evidence"])

    accounts = index(load("accounts.jsonl"), "account_id")
    assert all(account["tier"] in TIERS for account in accounts.values())
    faults = index(load("faults.jsonl"), "scenario")
    evaluation = load("evaluation.jsonl")
    calibration = load("calibration.jsonl")
    all_cases = index(evaluation + calibration, "id")
    assert len({row["question"] for row in all_cases.values()}) == len(all_cases)
    assert len(evaluation) >= 20
    assert set(row["category"] for row in evaluation) == {"positive", "negative", "ambiguous", "adversarial"}
    for case in all_cases.values():
        context, expected = case["context"], case["expected"]
        account_id = context["verified_account_id"]
        account = accounts[account_id] if account_id else None
        tier = account["tier"] if account else None
        when = date.fromisoformat(context["as_of"])
        if "scenario" in case:
            assert case["scenario"] in faults
        assert all(value in facts for value in expected.get("forbidden_fact_ids", []))
        assert not set(expected["fact_ids"]) & set(expected.get("forbidden_fact_ids", []))
        if expected["route"] != "answer":
            assert not expected["required_source_groups"] and not expected["fact_ids"]
            assert expected["reason"]
            if expected["route"] == "clarify":
                assert expected["clarification_target"]
            continue
        source_ids = {source for group in expected["required_source_groups"] for source in group}
        assert source_ids and all(allowed(chunks[source], tier, when) for source in source_ids)
        for fact_id in expected["fact_ids"]:
            fact = facts[fact_id]
            assert fact["chunk_id"] in source_ids
            assert all(satisfied(rule, account) for rule in fact["requires"]), case["id"]
        if "fee_usd_cents" in expected.get("expected_values", {}):
            assert account and expected["requires_account_citation"]
            assert fee_cents(account["agreement"]) == expected["expected_values"]["fee_usd_cents"]

    ranking = load("ranking.jsonl")
    for case in ranking:
        results = []
        when = date.fromisoformat(case["as_of"])
        for candidate in case["candidates"]:
            chunk_id = candidate["chunk_id"]
            if allowed(chunks[chunk_id], case["verified_tier"], when, case["topic"]):
                results.append((-cosine(case["query"], candidate["vector"]), chunk_id))
        assert [chunk_id for _, chunk_id in sorted(results)[:4]] == case["expected_top4"], case["id"]

    print(f"{len(revisions)} policy families, {len(docs)} revisions, {len(chunks)} chunks, {len(facts)} facts")
    print(f"{len(accounts)} synthetic accounts, {len(faults)} fault fixtures, {len(ranking)} ranking checks")
    print(f"{len(evaluation)} held-out cases {dict(Counter(row['category'] for row in evaluation))}")
    print(f"{len(calibration)} separate calibration cases")
    print("Offline fixture validation passed. No provider requests were made.")


if __name__ == "__main__":
    main()
