import asyncio
import os
import secrets
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from math import ceil
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import budget_mills, production
from .voice_provider import bounded_text

SESSION_SECONDS = 1800
JOURNAL_SIZE = 256
HISTORY_SIZE = 60
CONTEXT_SIZE = 6
DB_SLOTS = asyncio.Semaphore(32)


@dataclass(frozen=True)
class Start:
    accepted: bool
    superseded: UUID | None = None
    duplicate: bool = False


class SessionUnavailable(Exception):
    pass


class SessionAdmissionRequired(Exception):
    pass


class BudgetExhausted(Exception):
    pass


class RetryUnavailable(Exception):
    def __init__(self, wait_seconds=0):
        self.wait_seconds = wait_seconds


@asynccontextmanager
async def connection_slot():
    if not production():
        yield
        return
    if DB_SLOTS.locked():
        raise psycopg.OperationalError("Database intake is busy.")
    async with DB_SLOTS:
        yield


@asynccontextmanager
async def connect():
    async with (
        connection_slot(),
        await psycopg.AsyncConnection.connect(
            os.environ["DATABASE_URL"],
            connect_timeout=2,
            options="-c statement_timeout=2000",
            row_factory=dict_row,
        ) as db,
    ):
        yield db


async def one(db, query, args=()):
    return await (await db.execute(query, args)).fetchone()


async def rows(db, query, args=()):
    return await (await db.execute(query, args)).fetchall()


async def event(db, token, turn, kind, payload):
    seq = await one(
        db,
        """
        UPDATE support_sessions SET sequence = sequence + 1 WHERE id = %s
        RETURNING sequence
    """,
        (token,),
    )
    await db.execute(
        """
        INSERT INTO support_events(session_id, sequence, turn_id, modality, type, payload)
        VALUES (%s, %s, %s, %s, %s, %s)
    """,
        (token, seq["sequence"], turn["id"], turn["modality"], kind, Jsonb(payload)),
    )
    if seq["sequence"] > JOURNAL_SIZE:
        await db.execute(
            "DELETE FROM support_events WHERE session_id=%s AND sequence <= %s",
            (token, seq["sequence"] - JOURNAL_SIZE),
        )


async def active(db, token):
    turn = await one(
        db,
        """
        SELECT id, modality, draft, lease_until > now() AS live
        FROM support_turns WHERE session_id=%s AND status='running'
    """,
        (token,),
    )
    if turn and not turn["live"]:
        await terminal(
            db,
            token,
            turn,
            "failed",
            "The turn expired. Send a new message to continue.",
        )
        return None
    return turn


async def lock_session(db, token):
    return await one(
        db,
        """
        SELECT id FROM support_sessions WHERE id=%s AND expires_at > now() FOR UPDATE
    """,
        (token,),
    )


async def extend_session(db, token):
    await db.execute(
        "UPDATE support_sessions SET expires_at=now() + %s * interval '1 second' WHERE id=%s",
        (SESSION_SECONDS, token),
    )


async def history(db, token, limit=HISTORY_SIZE):
    data = await rows(
        db,
        """
        SELECT role, content, citations FROM (
            SELECT id, role, content, citations FROM support_messages
            WHERE session_id=%s ORDER BY id DESC LIMIT %s
        ) ordered ORDER BY id
    """,
        (token, limit),
    )
    for item in data:
        if not item["citations"]:
            del item["citations"]
    return data


async def message(db, token, turn, role, text, citations=()):
    data = {"role": role, "content": text}
    if citations:
        data["citations"] = list(citations)
    await db.execute(
        """
        INSERT INTO support_messages(session_id, role, content, citations) VALUES (%s, %s, %s, %s)
    """,
        (token, role, text, Jsonb(list(citations))),
    )
    await db.execute(
        """
        DELETE FROM support_messages WHERE session_id=%s AND id < (
            SELECT id FROM support_messages WHERE session_id=%s ORDER BY id DESC OFFSET %s LIMIT 1
        )
    """,
        (token, token, HISTORY_SIZE - 1),
    )
    await event(db, token, turn, "message", data)


async def terminal(db, token, turn, status, detail="", failure=None):
    await db.execute(
        """
        UPDATE support_turns SET status=%s, draft='' WHERE session_id=%s AND id=%s
    """,
        (status, token, turn["id"]),
    )
    payload = {"message": detail}
    if failure:
        payload.update(failure)
    await event(db, token, turn, status, payload)


async def retry_hint(db, token):
    latest = await one(
        db,
        """SELECT f.turn_id, f.created_at, f.payload, now() AS checked_at
            FROM (
                SELECT turn_id, modality, payload FROM support_events
                WHERE session_id=%s AND type='started' ORDER BY sequence DESC LIMIT 1
            ) start JOIN support_events f USING (turn_id)
            WHERE start.modality='chat' AND NOT (start.payload ? 'retry_of') AND f.session_id=%s
            AND f.type='failed' AND f.payload @> '{"retryable":true}'::jsonb""",
        (token, token),
    )
    if not latest:
        return None
    ready = latest["created_at"] + timedelta(seconds=latest["payload"]["retry_seconds"])
    return latest["turn_id"], ready, latest["checked_at"]


class PostgresSessions:
    async def ensure(self, token, *, allow_create=True):
        async with connect() as db:
            if not await lock_session(db, token):
                if not allow_create:
                    raise SessionAdmissionRequired
                # Serialize admission and cleanup across independently connected clients.
                await db.execute("SELECT pg_advisory_xact_lock(876502)")
                await db.execute(
                    "DELETE FROM support_sessions WHERE expires_at <= now()"
                )
                count = await one(db, "SELECT count(*) FROM support_sessions")
                if count["count"] >= 64:
                    raise SessionUnavailable
                token = secrets.token_urlsafe(32)
                await db.execute(
                    "INSERT INTO support_sessions(id, expires_at) VALUES (%s, now() + %s * interval '1 second')",
                    (token, SESSION_SECONDS),
                )
            else:
                await extend_session(db, token)
            return token, await self._snapshot(db, token)

    async def _snapshot(self, db, token):
        turn = await active(db, token)
        seq = await one(
            db, "SELECT sequence FROM support_sessions WHERE id=%s", (token,)
        )
        retry = await retry_hint(db, token)
        activity = None
        if turn:
            activity = await one(
                db,
                """SELECT type,payload->>'tool' AS tool FROM support_events
                    WHERE session_id=%s AND turn_id=%s AND type IN (
                        'retrieval_started', 'evidence_checked', 'planner_started', 'planner_failed',
                        'tool_started', 'tool_retrying',
                        'tool_result', 'tool_failed'
                    ) ORDER BY sequence DESC LIMIT 1""",
                (token, turn["id"]),
            )
        voice_metrics = await rows(
            db,
            """SELECT DISTINCT ON (payload->>'stage') payload
                FROM support_events WHERE session_id=%s AND type='voice_metric'
                ORDER BY payload->>'stage', sequence DESC""",
            (token,),
        )
        from .tools import executor as tools
        from .tools import store as upgrades

        return {
            **(await upgrades.snapshot(db, token) if tools.enabled() else {}),
            "history": await history(db, token),
            "cursor": seq["sequence"],
            "activity": activity,
            "retry": {"turn_id": str(retry[0]), "available_at": retry[1].isoformat()}
            if retry
            else None,
            "voice_metrics": {
                row["payload"]["stage"]: row["payload"]["elapsed_ms"]
                for row in voice_metrics
            },
            "active": {
                "id": str(turn["id"]),
                "modality": turn["modality"],
                "draft": turn["draft"],
            }
            if turn
            else None,
        }

    async def snapshot(self, token):
        async with connect() as db:
            if not await lock_session(db, token):
                return None
            return await self._snapshot(db, token)

    async def begin(
        self, token, turn_id, modality, text=None, *, reserve_chat=True, retry_of=None
    ):
        async with connect() as db:
            if not await lock_session(db, token):
                return Start(False)
            await extend_session(db, token)
            duplicate = await one(
                db,
                """
                SELECT id FROM support_turns WHERE session_id=%s AND id=%s
            """,
                (token, turn_id),
            )
            if duplicate:
                return Start(True, duplicate=True)
            if retry_of:
                hint = await retry_hint(db, token)
                if (
                    not hint
                    or hint[0] != retry_of
                    or modality != "chat"
                    or text is not None
                ):
                    raise RetryUnavailable
                wait = (hint[1] - hint[2]).total_seconds()
                if wait > 0:
                    raise RetryUnavailable(ceil(wait))
            if modality == "chat" and reserve_chat:
                reserved = await one(
                    db,
                    """
                    UPDATE m1_voice_budget SET chat_reservations=chat_reservations+1
                    WHERE singleton AND reservations * 30 + chat_reservations + policy_seed_reservations < %s
                    RETURNING chat_reservations
                """,
                    (budget_mills(),),
                )
                if not reserved:
                    raise BudgetExhausted
            old = await active(db, token)
            if old:
                await terminal(
                    db, token, old, "cancelled", "A new turn replaced this reply."
                )
            await db.execute(
                """
                INSERT INTO support_turns(session_id, id, modality, status, lease_until)
                VALUES (%s, %s, %s, 'running', now() + %s * interval '1 second')
            """,
                (token, turn_id, modality, 75 if modality == "voice" else 20),
            )
            turn = {"id": turn_id, "modality": modality}
            await event(
                db,
                token,
                turn,
                "started",
                {"retry_of": str(retry_of)} if retry_of else {},
            )
            if text:
                await message(db, token, turn, "user", text)
            return Start(True, old["id"] if old else None)

    @asynccontextmanager
    async def playback_current(self, token, turn_id, *, guard=False):
        async with connect() as db:
            if guard and not await lock_session(db, token):
                yield False
                return
            latest = await one(
                db,
                """
                SELECT turn_id FROM support_events e JOIN support_sessions s ON s.id=e.session_id
                WHERE session_id=%s AND type='started' AND expires_at > now()
                ORDER BY e.sequence DESC LIMIT 1
                """,
                (token,),
            )
            yield bool(latest and latest["turn_id"] == turn_id)

    async def _current(self, db, token, turn_id):
        if await lock_session(db, token):
            turn = await active(db, token)
            if turn and turn["id"] == turn_id:
                return turn
        return None

    async def context(self, token, turn_id, text=None):
        async with connect() as db:
            turn = await self._current(db, token, turn_id)
            if turn:
                if text:
                    await message(db, token, turn, "user", text)
                return [
                    {"role": item["role"], "content": bounded_text(item["content"])}
                    for item in await history(db, token, CONTEXT_SIZE)
                ]
        return None

    async def delta(self, token, turn_id, chunk):
        async with connect() as db:
            turn = await self._current(db, token, turn_id)
            if not turn:
                return False
            await db.execute(
                """
                UPDATE support_turns SET draft=draft || %s WHERE session_id=%s AND id=%s
            """,
                (chunk, token, turn_id),
            )
            await event(db, token, turn, "delta", {"text": chunk})
            return True

    async def reserve_planner(self, token, turn_id):
        async with connect() as db:
            if not await self._current(db, token, turn_id):
                return False
            reserved = await one(
                db,
                """UPDATE m1_voice_budget SET chat_reservations=chat_reservations+1
                   WHERE singleton AND reservations * 30 + chat_reservations + policy_seed_reservations < %s
                   RETURNING chat_reservations""",
                (budget_mills(),),
            )
            if not reserved:
                raise BudgetExhausted
            return True

    async def progress(self, token, turn_id, kind, payload):
        async with connect() as db:
            turn = await self._current(db, token, turn_id)
            if turn:
                await event(db, token, turn, kind, payload)
                return True
        return False

    async def voice_metric(self, token, turn_id, stage, elapsed_ms):
        async with connect() as db:
            if not await lock_session(db, token):
                return
            turn = await one(
                db,
                "SELECT id,modality,status FROM support_turns WHERE session_id=%s AND id=%s AND modality='voice'",
                (token, turn_id),
            )
            if turn and (turn["status"] != "cancelled" or stage == "render_stop"):
                await event(
                    db,
                    token,
                    turn,
                    "voice_metric",
                    {
                        "stage": stage,
                        "elapsed_ms": elapsed_ms,
                        "kind": "measured",
                        "source": "browser_audio_clock"
                        if stage == "render_stop"
                        else "server_monotonic",
                    },
                )

    async def finish(
        self,
        token,
        turn_id,
        status,
        text="",
        *,
        policy=None,
        upgrade=None,
        failure=None,
    ):
        from .rag.retrieval import verify_publication
        from .tools.store import write_quote

        async with connect() as db:
            turn = await self._current(db, token, turn_id)
            if not turn:
                return False
            if status == "completed":
                citations = policy.citations if policy else ()
                if upgrade:
                    if not await write_quote(db, token, turn, upgrade):
                        await terminal(
                            db,
                            token,
                            turn,
                            "failed",
                            "The upgrade evidence changed. Ask for a fresh quote.",
                        )
                        return False
                    citations = upgrade["quote"]["citations"]
                if (
                    policy
                    and citations
                    and not await verify_publication(
                        db, token, citations, policy.account_id, policy.manifest_hash
                    )
                ):
                    await terminal(
                        db,
                        token,
                        turn,
                        "failed",
                        "Policy evidence changed. Ask your question again.",
                    )
                    return False
                if policy:
                    await event(
                        db,
                        token,
                        turn,
                        "policy_result",
                        {"route": policy.route, "reason": policy.reason},
                    )
                    if turn["modality"] == "chat":
                        await event(db, token, turn, "delta", {"text": text})
                if text:
                    # Quotes are private session state and are replayed from the
                    # authorized snapshot, rather than the durable transcript.
                    await message(
                        db,
                        token,
                        turn,
                        "assistant",
                        "Review the simulated upgrade quote in the confirmation panel."
                        if upgrade
                        else text,
                        () if upgrade else citations,
                    )
                text = ""
            if failure and failure["retryable"]:
                retry_attempt = await one(
                    db,
                    """SELECT 1 FROM support_events WHERE session_id=%s AND turn_id=%s
                           AND type='started' AND payload ? 'retry_of'""",
                    (token, turn_id),
                )
                if retry_attempt or turn["modality"] != "chat":
                    failure = {**failure, "retryable": False}
            await terminal(db, token, turn, status, text, failure)
            return True

    @asynccontextmanager
    async def replay_current(self, token, sequence):
        async with connect() as db:
            current = await lock_session(db, token)
            row = (
                await one(
                    db,
                    "SELECT 1 FROM support_events WHERE session_id=%s AND sequence=%s",
                    (token, sequence),
                )
                if current
                else None
            )
            yield bool(row)

    async def journal(self, token, cursor):
        async with connect() as db:
            session = await one(
                db,
                """
                SELECT sequence FROM support_sessions WHERE id=%s AND expires_at > now()
            """,
                (token,),
            )
            if not session:
                return None, False
            # On an expired lease, close it once under the same lock as a writer.
            expired = await one(
                db,
                """
                SELECT id FROM support_turns
                WHERE session_id=%s AND status='running' AND lease_until <= now()
            """,
                (token,),
            )
            if expired and await lock_session(db, token):
                await active(db, token)
            latest = session["sequence"]
            if cursor > latest or cursor < latest - JOURNAL_SIZE:
                return [], True
            pending = await rows(
                db,
                """
                SELECT sequence, turn_id, modality, type, payload, created_at FROM support_events
                WHERE session_id=%s AND sequence > %s ORDER BY sequence LIMIT 64
            """,
                (token, cursor),
            )
            if pending and pending[0]["sequence"] != cursor + 1:
                return [], True
            scoped = {"confirmation_required", "action_recorded"}
            if any(item["type"] in scoped for item in pending):
                from .tools.store import snapshot

                visible = await snapshot(db, token)
                active_quote = visible["confirmation"]
                receipt_ids = {item["receipt_id"] for item in visible["receipts"]}
                for item in pending:
                    if item["type"] == "confirmation_required" and (
                        not active_quote
                        or item["payload"]["confirmation_id"]
                        != active_quote["confirmation_id"]
                    ):
                        item.update(type="scope_changed", payload={})
                    if (
                        item["type"] == "action_recorded"
                        and item["payload"]["receipt"]["receipt_id"] not in receipt_ids
                    ):
                        item.update(type="scope_changed", payload={})
            return pending, False


store = PostgresSessions()
