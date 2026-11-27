"""Exercise the real reservation SQL concurrently, using a disposable ledger."""

import asyncio
import os
from uuid import uuid4

from supportpilot import config, voice
from supportpilot import session_store as state


async def main():
    assert config.production() and not os.getenv("OPENAI_API_KEY")
    assert config.budget_mills() == 31 and not config.paid_enabled()
    results = await asyncio.gather(*(voice.reserve_voice() for _ in range(6)))
    assert sum(results) == 1
    token, _ = await state.store.ensure(None, allow_create=True)
    assert (
        await state.store.begin(token, uuid4(), "chat", "Synthetic reservation")
    ).accepted
    try:
        await state.store.begin(token, uuid4(), "chat", "Denied synthetic reservation")
    except state.BudgetExhausted:
        pass
    else:
        raise AssertionError(
            "The database admitted a request over the configured ceiling."
        )
    async with state.connect() as db:
        ledger = await state.one(
            db,
            "SELECT reservations,chat_reservations,policy_seed_reservations FROM m1_voice_budget",
        )
    assert list(ledger.values()) == [1, 1, 0]
    print(
        "Concurrent reserve attempts obeyed the 31-mill ceiling. No provider requests."
    )


if __name__ == "__main__":
    asyncio.run(main())
