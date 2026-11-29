"""Load approved synthetic policy revisions into PostgreSQL."""

import argparse
import asyncio
import hashlib
import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from psycopg.types.json import Jsonb

from supportpilot.session_store import BudgetExhausted, connect, one

from ..config import budget_mills, paid_enabled
from .embeddings import embed, model_name, vector_literal

TIERS = {"Starter", "Professional", "Enterprise"}
DEFAULT_INPUT = "fixtures/m3"


@dataclass(frozen=True)
class Pack:
    revisions: list
    chunks: list
    facts: list
    accounts: list
    digest: str


def load_jsonl(root, name):
    return [
        json.loads(line)
        for line in (root / name).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def read_pack(root):
    base = root.resolve()
    revisions = load_jsonl(base, "corpus.jsonl")
    facts = load_jsonl(base, "facts.jsonl")
    accounts = load_jsonl(base, "accounts.jsonl")
    intervals = defaultdict(list)
    chunks = {}
    for revision in revisions:
        if revision["source_origin"] != "synthetic_approved":
            raise ValueError("Policy source must be approved.")
        tiers = set(revision["tiers"])
        visibility = revision["visibility"]
        if (
            visibility not in {"public", "verified_tier"}
            or tiers - TIERS
            or bool(tiers) != (visibility == "verified_tier")
        ):
            raise ValueError("Invalid policy access scope.")
        start = date.fromisoformat(revision["effective_from"])
        end = (
            date.fromisoformat(revision["effective_to"])
            if revision["effective_to"]
            else date.max
        )
        if start >= end:
            raise ValueError("Invalid policy date range.")
        for prior_start, prior_end in intervals[revision["policy_id"]]:
            if start < prior_end and prior_start < end:
                raise ValueError("Policy revisions overlap.")
        intervals[revision["policy_id"]].append((start, end))
        source_path = (base / revision["source_path"]).resolve()
        if (
            not source_path.is_relative_to(base / "policies")
            or source_path.suffix != ".md"
        ):
            raise ValueError("Invalid policy source path.")
        source = source_path.read_text(encoding="utf-8")
        parts = re.split(r"^## (.+)$", source, flags=re.MULTILINE)
        sections = dict(zip(parts[1::2], parts[2::2], strict=True))
        if len(sections) != len(revision["sections"]):
            raise ValueError("Policy sections do not match the manifest.")
        for section in revision["sections"]:
            cid = section["chunk_id"]
            if (
                cid in chunks
                or cid
                != f"{revision['policy_id']}@{revision['revision']}#{section['section_id']}"
            ):
                raise ValueError("Invalid or duplicate policy chunk ID.")
            body = sections[section["heading"]].strip().replace("\r\n", "\n")
            if not body or len(body.encode()) > 1200:
                raise ValueError("Policy section is empty or needs a paragraph split.")
            chunks[cid] = {
                **section,
                "policy_id": revision["policy_id"],
                "revision": revision["revision"],
                "topic": revision["topic"],
                "title": revision["title"],
                "body": body,
                "content_hash": hashlib.sha256(body.encode()).hexdigest(),
            }
    if len(chunks) > 20 or len({row["fact_id"] for row in facts}) != len(facts):
        raise ValueError("Policy pack exceeds its seed bounds.")
    for fact in facts:
        if not fact["evidence"] or any(
            span not in chunks[fact["chunk_id"]]["body"] for span in fact["evidence"]
        ):
            raise ValueError("Policy fact lacks its approved evidence span.")
    packed = json.dumps(
        [revisions, list(chunks.values()), facts, accounts], sort_keys=True
    )
    return Pack(
        revisions,
        list(chunks.values()),
        facts,
        accounts,
        hashlib.sha256(packed.encode()).hexdigest(),
    )


async def seed(root, mode="offline", key=None, report_usage=None):
    if mode == "live" and not paid_enabled():
        raise BudgetExhausted("Live policy import is disabled.")
    pack = read_pack(root)
    model = model_name(mode)
    async with connect() as db:
        await db.execute("SELECT pg_advisory_xact_lock(876503)")
        prior = await one(
            db,
            """
            SELECT 1 FROM support_policy_catalog c JOIN support_policy_seeds s USING(manifest_hash)
            WHERE c.singleton AND s.model=%s AND c.manifest_hash=%s
        """,
            (model, pack.digest),
        )
        if prior:
            return False
        missing = []
        for chunk in pack.chunks:
            original = await one(
                db,
                """
                SELECT c.content_hash, p.title, p.topic, c.heading, e.model
                FROM support_policy_chunks c JOIN support_policy_revisions p USING(policy_id, revision)
                LEFT JOIN support_policy_embeddings e ON e.chunk_id=c.chunk_id AND e.model=%s
                WHERE c.chunk_id=%s
            """,
                (model, chunk["chunk_id"]),
            )
            if original and any(
                original[field] != chunk[field]
                for field in ("content_hash", "title", "topic", "heading")
            ):
                raise ValueError(
                    "Changed policy text or embedding metadata requires a new revision."
                )
            if not original or not original["model"]:
                missing.append(chunk)
        if mode == "live" and missing:
            # Persist the reservation before any paid request, even if import later fails.
            async with connect() as budget_db:
                reservation = await one(
                    budget_db,
                    """
                    UPDATE m1_voice_budget SET policy_seed_reservations=policy_seed_reservations+1
                    WHERE singleton AND reservations*30+chat_reservations+policy_seed_reservations < %s
                    RETURNING policy_seed_reservations
                """,
                    (budget_mills(),),
                )
                if not reservation:
                    raise BudgetExhausted("Policy seeding budget exhausted.")
        vectors = (
            await embed(
                [
                    f"{chunk['topic']} {chunk['title']} {chunk['heading']} {chunk['body']}"
                    for chunk in missing
                ],
                mode=mode,
                key=key,
                report_usage=report_usage,
            )
            if missing
            else []
        )
        embeddings = {
            chunk["chunk_id"]: vector_literal(vector)
            for chunk, vector in zip(missing, vectors, strict=True)
        }
        # A successful seed publishes a complete approved manifest in one transaction.
        await db.execute(
            "UPDATE support_policy_revisions SET approved=false WHERE approved"
        )
        for policy in pack.revisions:
            await db.execute(
                """
                INSERT INTO support_policy_revisions
                    (policy_id, revision, title, topic, language, source_path, visibility,
                     tiers, effective_from, effective_to, approved)
                VALUES (%(policy_id)s, %(revision)s, %(title)s, %(topic)s, %(language)s,
                        %(source_path)s, %(visibility)s, %(tiers)s, %(effective_from)s,
                        %(effective_to)s, true)
                ON CONFLICT (policy_id, revision) DO UPDATE SET
                    title=excluded.title, topic=excluded.topic, language=excluded.language,
                    source_path=excluded.source_path, visibility=excluded.visibility,
                    tiers=excluded.tiers, effective_from=excluded.effective_from,
                    effective_to=excluded.effective_to, approved=true
            """,
                policy,
            )
        # Remove approved facts absent from the new manifest while retaining old policy revisions.
        await db.execute(
            "DELETE FROM support_policy_facts WHERE NOT (fact_id=ANY(%s))",
            ([row["fact_id"] for row in pack.facts],),
        )
        for chunk in pack.chunks:
            await db.execute(
                """
                INSERT INTO support_policy_chunks
                    (chunk_id, policy_id, revision, section_id, heading, body, content_hash)
                VALUES (%(chunk_id)s, %(policy_id)s, %(revision)s, %(section_id)s,
                        %(heading)s, %(body)s, %(content_hash)s)
                ON CONFLICT (chunk_id) DO NOTHING
            """,
                chunk,
            )
            if vector := embeddings.get(chunk["chunk_id"]):
                await db.execute(
                    """
                    INSERT INTO support_policy_embeddings (chunk_id, model, embedding) VALUES (%s, %s, %s::vector)
                """,
                    (chunk["chunk_id"], model, vector),
                )
        for fact in pack.facts:
            await db.execute(
                """
                INSERT INTO support_policy_facts (fact_id, chunk_id, definition)
                VALUES (%s, %s, %s) ON CONFLICT (fact_id)
                DO UPDATE SET chunk_id=excluded.chunk_id, definition=excluded.definition
            """,
                (fact["fact_id"], fact["chunk_id"], Jsonb(fact)),
            )
        for account in pack.accounts:
            await db.execute(
                """
                INSERT INTO support_policy_accounts(account_id, record) VALUES (%s, %s)
                ON CONFLICT (account_id) DO UPDATE SET record=excluded.record
            """,
                (account["account_id"], Jsonb(account)),
            )
        await db.execute(
            """
            INSERT INTO support_policy_seeds (model, manifest_hash) VALUES (%s, %s)
            ON CONFLICT (model) DO UPDATE SET manifest_hash=excluded.manifest_hash,
                seeded_at=now()
        """,
            (model, pack.digest),
        )
        await db.execute(
            """
            INSERT INTO support_policy_catalog VALUES (true, %s)
            ON CONFLICT (singleton) DO UPDATE SET manifest_hash=excluded.manifest_hash
        """,
            (pack.digest,),
        )
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(DEFAULT_INPUT))
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    key = os.getenv("OPENAI_API_KEY")
    if args.live and (os.getenv("SUPPORTPILOT_RAG_MODE") != "live" or not key):
        parser.error(
            "Live import requires the live policy configuration and a runtime key."
        )

    async def report_usage(usage):
        print("Embedding provider usage:", json.dumps(usage, sort_keys=True))

    changed = asyncio.run(
        seed(
            args.input,
            "live" if args.live else "offline",
            key,
            report_usage=report_usage,
        )
    )
    print(
        "Policy manifest imported."
        if changed
        else "Policy manifest is already present."
    )


if __name__ == "__main__":
    main()
