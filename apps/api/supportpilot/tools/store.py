import hmac
import json
from functools import cache
from pathlib import Path
from uuid import uuid4

from psycopg.types.json import Jsonb

from .. import session_store as state
from ..rag import retrieval


@cache
def fixtures():
    path = next(
        candidate
        for parent in Path(__file__).resolve().parents
        if (candidate := parent / "fixtures/m4/accounts.json").is_file()
    )
    return {
        row["account_alias"]: row for row in json.loads(path.read_text())["accounts"]
    }


async def verify(token, alias, code):
    account = fixtures().get(alias)
    expected = account["identity"]["demo_code"] if account else "DEMO-00-ONLY"
    match = hmac.compare_digest(code.encode(errors="replace"), expected.encode())
    async with state.connect() as db:
        if not await state.lock_session(db, token):
            return "expired"
        recent = await state.one(
            db,
            """SELECT ARRAY(SELECT t FROM unnest(attempted_at) t
                WHERE t > now() - interval '15 minutes') AS times
                FROM support_fixture_identities WHERE session_id=%s""",
            (token,),
        )
        times = recent["times"] if recent else []
        if len(times) >= 5:
            return "rate_limited"
        await db.execute(
            """UPDATE support_upgrade_quotes SET state='stale'
                WHERE session_id=%s AND state='pending'""",
            (token,),
        )
        identity = account["identity"] if account and match else None
        previous = await state.one(
            db,
            "SELECT account_id FROM support_policy_bindings WHERE session_id=%s",
            (token,),
        )
        if previous and (
            not identity or account["account_id"] != previous["account_id"]
        ):
            # A different verified workspace cannot inherit the old transcript,
            # drafts, journal, or playback authority. Durable receipts stay scoped.
            await db.execute(
                "UPDATE support_turns SET status='cancelled', draft='' WHERE session_id=%s AND status='running'",
                (token,),
            )
            await db.execute(
                "DELETE FROM support_messages WHERE session_id=%s", (token,)
            )
            await db.execute("DELETE FROM support_events WHERE session_id=%s", (token,))
            await state.event(
                db, token, {"id": uuid4(), "modality": "chat"}, "workspace_changed", {}
            )
        await db.execute(
            "DELETE FROM support_policy_bindings WHERE session_id=%s", (token,)
        )
        await db.execute(
            """INSERT INTO support_fixture_identities(session_id, principal, generation, attempted_at)
                VALUES (%s,%s,%s,%s::timestamptz[] || now()) ON CONFLICT(session_id) DO UPDATE
                SET principal=excluded.principal, generation=excluded.generation,
                attempted_at=excluded.attempted_at""",
            (token, identity["principal_id"] if identity else None, uuid4(), times),
        )
        if not identity:
            return "verification_failed"
        record = {
            "account_id": account["account_id"],
            "workspace_active": account["workspace_active"],
            "tier": account["subscription"]["tier"],
            "verified_role": identity["role"],
            "agreement": account["agreement"],
        }
        await db.execute(
            """INSERT INTO support_policy_accounts(account_id, record, subscription_version)
                VALUES (%s,%s,%s) ON CONFLICT(account_id) DO NOTHING""",
            (record["account_id"], Jsonb(record), account["subscription"]["version"]),
        )
        await db.execute(
            """INSERT INTO support_policy_bindings(session_id,account_id,expires_at)
                VALUES (%s,%s,now() + interval '15 minutes')""",
            (token, record["account_id"]),
        )
        return "verified"


async def identity(db, token, *, guard=False):
    return await state.one(
        db,
        """SELECT i.principal, i.generation, b.account_id, b.expires_at, a.record, a.subscription_version
            FROM support_fixture_identities i
            JOIN support_policy_bindings b USING(session_id)
            JOIN support_policy_accounts a ON a.account_id=b.account_id
            WHERE i.session_id=%s AND i.principal IS NOT NULL AND b.expires_at > now()
        """
        + (" FOR SHARE OF a" if guard else ""),
        (token,),
    )


def quote_payload(row):
    return {
        "confirmation_id": str(row["id"]),
        "expires_at": row["expires_at"].isoformat(),
        "snapshot": row["quote"],
    }


async def snapshot(db, token):
    row = await state.one(
        db,
        """SELECT q.id,q.quote,q.expires_at FROM support_upgrade_quotes q
            JOIN support_fixture_identities i USING(session_id)
            WHERE q.session_id=%s AND q.state='pending' AND q.expires_at > now()
            AND i.principal=q.principal AND i.generation=q.identity_generation""",
        (token,),
    )
    receipts = await state.rows(
        db,
        """SELECT r.receipt FROM support_upgrade_receipts r JOIN support_fixture_identities i USING(session_id)
            JOIN support_policy_bindings b USING(session_id)
            WHERE r.session_id=%s AND i.principal=r.principal AND b.account_id=r.account_id
            AND b.expires_at > now() ORDER BY r.receipt->>'recorded_at' DESC LIMIT 20""",
        (token,),
    )
    return {
        "confirmation": quote_payload(row) if row else None,
        "receipts": [item["receipt"] for item in receipts],
    }


async def check_evidence(db, token, current, evidence, citations):
    return bool(
        current
        and str(current["generation"]) == evidence["identity_generation"]
        and current["record"] == evidence["record"]
        and current["subscription_version"] == evidence["subscription_version"]
        and retrieval.today().isoformat() == evidence["policy_date"]
        and await retrieval.verify_publication(
            db, token, citations, current["account_id"], evidence["manifest"]
        )
    )


async def write_quote(db, token, turn, proposal):
    # The caller owns the session turn lock. The account row and catalog are
    # locked before publication and stay stable through transaction commit.
    current = await identity(db, token, guard=True)
    if not await check_evidence(
        db, token, current, proposal["evidence"], proposal["quote"]["citations"]
    ):
        return False
    await db.execute(
        "UPDATE support_upgrade_quotes SET state='stale' WHERE session_id=%s AND state='pending'",
        (token,),
    )
    row = await state.one(
        db,
        """INSERT INTO support_upgrade_quotes
            (id,session_id,turn_id,account_id,principal,identity_generation,quote,evidence,expires_at,state)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,LEAST(%s,now() + interval '5 minutes'),'pending')
            RETURNING id,quote,expires_at""",
        (
            uuid4(),
            token,
            turn["id"],
            current["account_id"],
            current["principal"],
            current["generation"],
            Jsonb(proposal["quote"]),
            Jsonb(proposal["evidence"]),
            current["expires_at"],
        ),
    )
    await state.event(db, token, turn, "confirmation_required", quote_payload(row))
    return True


async def decide(token, confirmation_id, *, accept):
    async with state.connect() as db:
        if not await state.lock_session(db, token):
            return "confirmation_not_found", None
        pending = await state.one(
            db,
            """SELECT q.*, q.expires_at <= now() AS expired, t.modality
                FROM support_upgrade_quotes q JOIN support_turns t
                ON t.session_id=q.session_id AND t.id=q.turn_id
                WHERE q.session_id=%s AND q.id=%s FOR UPDATE OF q""",
            (token, confirmation_id),
        )
        if not pending:
            return "confirmation_not_found", None
        current = await identity(db, token, guard=True)
        if (
            not current
            or current["principal"] != pending["principal"]
            or current["account_id"] != pending["account_id"]
        ):
            return "confirmation_stale", None
        status = pending["state"]
        if status == "consumed":
            existing = await state.one(
                db,
                "SELECT receipt FROM support_upgrade_receipts WHERE confirmation_id=%s AND session_id=%s",
                (confirmation_id, token),
            )
            return "recorded", existing["receipt"]
        if status != "pending":
            return f"confirmation_{status}", None
        if pending["expired"]:
            return "confirmation_expired", None
        turn = {"id": pending["turn_id"], "modality": pending["modality"]}
        if not accept:
            await db.execute(
                "UPDATE support_upgrade_quotes SET state='cancelled' WHERE id=%s",
                (confirmation_id,),
            )
            await state.event(
                db,
                token,
                turn,
                "confirmation_cancelled",
                {"confirmation_id": str(confirmation_id)},
            )
            return "cancelled", None
        quote = pending["quote"]
        if not await check_evidence(
            db, token, current, pending["evidence"], quote["citations"]
        ):
            await db.execute(
                "UPDATE support_upgrade_quotes SET state='stale' WHERE id=%s",
                (confirmation_id,),
            )
            return "confirmation_stale", None
        now = await state.one(db, "SELECT now() AS value")
        receipt = dict(
            quote,
            receipt_id=str(uuid4()),
            status="simulated_request_recorded",
            recorded_at=now["value"].isoformat(),
        )
        inserted = await state.one(
            db,
            """INSERT INTO support_upgrade_receipts
                (confirmation_id,session_id,principal,account_id,target,receipt)
                VALUES (%s,%s,%s,%s,'Enterprise',%s)
                ON CONFLICT (account_id,target) DO NOTHING RETURNING confirmation_id""",
            (
                confirmation_id,
                token,
                pending["principal"],
                pending["account_id"],
                Jsonb(receipt),
            ),
        )
        if not inserted:
            await db.execute(
                "UPDATE support_upgrade_quotes SET state='stale' WHERE id=%s",
                (confirmation_id,),
            )
            return "request_already_pending", None
        await db.execute(
            "UPDATE support_upgrade_quotes SET state='consumed' WHERE id=%s",
            (confirmation_id,),
        )
        await state.event(db, token, turn, "action_recorded", {"receipt": receipt})
        return "recorded", receipt
