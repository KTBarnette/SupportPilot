"""Exercise the Gate 2 reservation ceiling on the disposable release database."""

import asyncio
import os
from uuid import uuid4

from supportpilot import config, voice
from supportpilot import session_store as state


async def ledger():
    async with state.connect() as db:
        row = await state.one(
            db,
            "SELECT reservations,chat_reservations,policy_seed_reservations FROM m1_voice_budget",
        )
    return tuple(row.values())


async def main():
    assert config.production() and not os.getenv("OPENAI_API_KEY")
    assert config.budget_mills() == 34 and not config.paid_enabled()
    assert await ledger() == (0, 0, 0)
    token, _ = await state.store.ensure(None, allow_create=True)
    os.environ["SUPPORTPILOT_RESERVATION_LIMIT_MILLS"] = "2"
    for _ in range(2):
        started = await state.store.begin(
            token, uuid4(), "chat", "Synthetic reservation"
        )
        assert started.accepted
    try:
        await state.store.begin(token, uuid4(), "chat", "Denied synthetic reservation")
    except state.BudgetExhausted:
        pass
    else:
        raise AssertionError("A third chat reservation exceeded the phase A ceiling.")
    assert await ledger() == (0, 2, 0)

    os.environ["SUPPORTPILOT_RESERVATION_LIMIT_MILLS"] = "34"
    results = await asyncio.gather(*(voice.reserve_voice() for _ in range(6)))
    assert sum(results) == 1
    assert await ledger() == (1, 2, 0)
    turn_id = uuid4()
    assert (await state.store.begin(token, turn_id, "voice")).accepted
    for _ in range(2):
        assert await state.store.reserve_planner(token, turn_id)
    try:
        await state.store.reserve_planner(token, turn_id)
    except state.BudgetExhausted:
        pass
    else:
        raise AssertionError("A third planner selection exceeded the phase B ceiling.")
    assert not await voice.reserve_voice()
    assert await ledger() == (1, 4, 0)
    print("Gate 2 ledger enforced cumulative caps 2 and 34. No provider requests.")


if __name__ == "__main__":
    asyncio.run(main())
