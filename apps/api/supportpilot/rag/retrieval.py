from dataclasses import dataclass
from datetime import UTC, datetime

from supportpilot.session_store import connect, one, rows

from .embeddings import EmbeddingUnavailable, embed, model_name, vector_literal

SCOPE = """
    p.approved AND p.language = 'en'
    AND p.effective_from <= %(policy_date)s
    AND (p.effective_to IS NULL OR %(policy_date)s < p.effective_to)
    AND (p.visibility = 'public' OR %(tier)s::text = ANY(p.tiers))
"""


@dataclass(frozen=True)
class Candidate:
    chunk_id: str
    policy_id: str
    revision: str
    title: str
    heading: str
    body: str
    similarity: float
    trusted: bool = True
    manifest_hash: str | None = None


def today():
    return datetime.now(UTC).date()


async def account_for(db, token):
    row = await one(
        db,
        """
        SELECT a.record FROM support_policy_bindings b
        JOIN support_policy_accounts a ON a.account_id=b.account_id
        WHERE b.session_id=%s AND (b.expires_at IS NULL OR b.expires_at > now())
    """,
        (token,),
    )
    return row["record"] if row else None


async def candidates(db, *, vector, policy_date, tier, model, topic=None):
    # SCOPE is static SQL. All scope values and the query vector are bound parameters.
    query = (
        """
        WITH eligible AS MATERIALIZED (
            SELECT c.chunk_id, c.policy_id, c.revision, p.title, c.heading, c.body, e.embedding
            FROM support_policy_chunks c
            JOIN support_policy_revisions p USING(policy_id, revision)
            JOIN support_policy_embeddings e USING(chunk_id)
            WHERE
    """
        + SCOPE
        + """
              AND (p.topic = %(topic)s OR %(topic)s::text IS NULL)
              AND e.model = %(model)s
        )
        SELECT chunk_id, policy_id, revision, title, heading, body,
            1 - (embedding <=> %(query)s::vector) AS similarity,
            (SELECT manifest_hash FROM support_policy_catalog WHERE singleton) AS manifest_hash
        FROM eligible
        ORDER BY embedding <=> %(query)s::vector, chunk_id
        LIMIT 4
    """
    )
    result = await rows(
        db,
        query,
        {
            "tier": tier,
            "topic": topic,
            "policy_date": policy_date,
            "model": model,
            "query": vector_literal(vector),
        },
    )
    return [Candidate(**item) for item in result]


async def model_is_ready(db, model):
    return await one(
        db,
        """
        SELECT 1 FROM support_policy_catalog c JOIN support_policy_seeds s USING(manifest_hash)
        WHERE c.singleton AND s.model=%s
    """,
        (model,),
    )


class PostgresPolicy:
    async def account(self, token):
        async with connect() as db:
            return await account_for(db, token)

    async def search(
        self, *, question, intent, account, policy_date, mode, key, report_usage=None
    ):
        model = model_name(mode)
        async with connect() as db:
            if not await model_is_ready(db, model):
                raise EmbeddingUnavailable(
                    "Policy catalog is not seeded for this adapter."
                )
        query = f"{intent.topic} {question}"
        (vector,) = await embed([query], mode=mode, key=key, report_usage=report_usage)
        async with connect() as db:
            await db.execute("SELECT pg_advisory_xact_lock_shared(876503)")
            if not await model_is_ready(db, model):
                raise EmbeddingUnavailable("Policy catalog changed during retrieval.")
            return await candidates(
                db,
                vector=vector,
                policy_date=policy_date,
                tier=account["tier"] if account else None,
                model=model,
                topic=intent.topic,
            )

    async def facts(self, chunk_ids):
        async with connect() as db:
            found = await rows(
                db,
                """
                SELECT definition FROM support_policy_facts WHERE chunk_id=ANY(%s)
            """,
                (list(chunk_ids),),
            )
            return [row["definition"] for row in found]


async def verify_publication(db, token, citations, account_id, manifest_hash):
    await db.execute("SELECT pg_advisory_xact_lock_shared(876503)")
    if not await one(
        db,
        "SELECT 1 FROM support_policy_catalog WHERE singleton AND manifest_hash=%s",
        (manifest_hash,),
    ):
        return False
    account = await account_for(db, token)
    if (account["account_id"] if account else None) != account_id:
        return False
    for citation in citations:
        if citation["kind"] == "agreement":
            agreement = account.get("agreement", {}) if account else {}
            if (
                agreement.get("state") != "current"
                or agreement.get("revision") != citation["revision"]
            ):
                return False
            continue
        query = (
            """
            SELECT 1 FROM support_policy_chunks c JOIN support_policy_revisions p USING(policy_id, revision)
            WHERE c.chunk_id = %(chunk_id)s AND p.revision = %(revision)s AND
        """
            + SCOPE
        )
        if not await one(
            db,
            query,
            {
                "chunk_id": citation["id"],
                "revision": citation["revision"],
                "policy_date": today(),
                "tier": account["tier"] if account else None,
            },
        ):
            return False
    return True
