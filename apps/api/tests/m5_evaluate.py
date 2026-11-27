"""Exercise stale-generation races against the real canonical store and grounder."""

import asyncio
import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from m5_fixture import as_of

from supportpilot import conversation, voice
from supportpilot import session_store as state
from supportpilot.rag import service as rag
from supportpilot.rag.seed import seed
from supportpilot.tools import executor, store
from supportpilot.voice_playback import SPOKEN_CONTINUATION, spoken_excerpt

FEE = "What early termination fee applies under my verified contract?"
UPGRADE = "Can I move to Enterprise, and what fee applies?"


class Browser:
    def __init__(self):
        self.messages = []

    async def send_json(self, event):
        self.messages.append(event)


class NoProvider:
    async def answer(self, _):
        raise AssertionError("A canonical turn escaped to the spike answer transport.")


async def race(stage):
    token, _ = await state.store.ensure(None)
    identity = store.fixtures()["pro-fee"]["identity"]
    assert await store.verify(token, "pro-fee", identity["demo_code"]) == "verified"
    turn = uuid4()
    await state.store.begin(token, turn, "voice")
    messages = await state.store.context(
        token, turn, FEE if stage == "retrieval" else UPGRADE
    )
    held, release = asyncio.Event(), asyncio.Event()
    target, name = {
        "retrieval": (rag.repo, "search"),
        "tool": (executor.Execution, "read_subscription"),
        "synthesis": (voice, "synthesize"),
    }[stage]
    original = getattr(target, name)

    async def blocked(*args, **kwargs):
        held.set()
        await release.wait()
        return await original(*args, **kwargs)

    browser = Browser()
    connection = voice.VoiceConnection(browser, None, NoProvider(), token)
    connection.generation = 1
    try:
        async with asyncio.timeout(8):
            with patch.object(target, name, blocked):
                task = asyncio.create_task(connection.generate(1, turn, messages))
                await held.wait()
                later = uuid4()
                started = await state.store.begin(
                    token, later, "chat", "A newer request.", reserve_chat=False
                )
                assert started.accepted
                if stage == "synthesis":
                    assert started.superseded is None
                    assert (await state.store.snapshot(token))["confirmation"]
                else:
                    assert started.superseded == turn
                release.set()
                await task
                if connection.playback_watch:
                    await connection.playback_watch
        snapshot = await state.store.snapshot(token)
        assert snapshot["active"]["id"] == str(later)
        assert not snapshot["receipts"]
        assert not any(x["type"] == "playback" for x in browser.messages)
        if stage == "synthesis":
            assert any(x["type"] == "playback_cancelled" for x in browser.messages)
            # The quote completed before interruption. It still requires a UI decision.
            confirmation = snapshot["confirmation"]["confirmation_id"]
            from uuid import UUID

            assert await store.decide(token, UUID(confirmation), accept=False) == (
                "cancelled",
                None,
            )
            denied = await store.decide(token, UUID(confirmation), accept=True)
            assert denied == ("confirmation_cancelled", None)
        else:
            assert snapshot["confirmation"] is None
            assert not any(x["type"] == "answer" for x in browser.messages)
        events, reset = await state.store.journal(token, 0)
        assert not reset
        if stage != "synthesis":
            old = [row for row in events if row["turn_id"] == turn]
            assert old[-1]["type"] == "cancelled"
        print(f"{stage}: stale voice work could not emit playback or record an action")
    finally:
        async with state.connect() as db:
            await db.execute("DELETE FROM support_sessions WHERE id=%s", (token,))


async def memory():
    token, _ = await state.store.ensure(None)
    browser = Browser()
    connection = voice.VoiceConnection(browser, None, NoProvider(), token)
    try:
        for index, (modality, question, expected) in enumerate(
            (
                ("chat", "Remember my fictional chat reference is amber.", "remember"),
                ("voice", "What is my fictional chat reference?", "amber"),
                (
                    "voice",
                    "Remember my fictional voice reference is cobalt.",
                    "remember",
                ),
                ("chat", "What is my fictional voice reference?", "cobalt"),
            ),
            1,
        ):
            turn = uuid4()
            await state.store.begin(token, turn, modality, question, reserve_chat=False)
            if modality == "chat":
                await conversation.run_chat(token, turn, None)
            else:
                connection.generation = index
                messages = await state.store.context(token, turn)
                await connection.generate(index, turn, messages)
                connection.playback_watch.cancel()
                await asyncio.gather(connection.playback_watch, return_exceptions=True)
            snapshot = await state.store.snapshot(token)
            assert expected in snapshot["history"][-1]["content"]
        original = await state.store.snapshot(token)
        assert (
            original["history"][-1]["content"] == "Your fictional reference is cobalt."
        )
        print("Canonical offline memory passed in both modality directions.")
    finally:
        async with state.connect() as db:
            await db.execute("DELETE FROM support_sessions WHERE id=%s", (token,))


async def main():
    assert not os.getenv("OPENAI_API_KEY") and executor.enabled()
    assert as_of().isoformat() == "2026-11-26"
    await seed(Path("fixtures/m3"))
    for stage in ("retrieval", "tool", "synthesis"):
        await race(stage)
    await memory()
    answer = ("This is a complete sentence. " * 50).strip()
    spoken = spoken_excerpt(answer)
    assert len(spoken) <= 800 and spoken.endswith(SPOKEN_CONTINUATION)
    assert spoken_excerpt("A" * 900) == SPOKEN_CONTINUATION
    async with state.connect() as db:
        budget = await state.one(
            db,
            "SELECT reservations, chat_reservations, policy_seed_reservations FROM m1_voice_budget",
        )
        assert list(budget.values()) == [0, 0, 0]
    print("M5 offline race and synthesis bounds passed with zero reservations.")


if __name__ == "__main__":
    asyncio.run(main())
