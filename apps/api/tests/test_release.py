import asyncio
from contextlib import asynccontextmanager

import pytest

from supportpilot import config, conversation


@pytest.fixture
def release(monkeypatch):
    monkeypatch.setenv("SUPPORTPILOT_ENV", "production")
    monkeypatch.setenv("SUPPORTPILOT_ORIGIN", "https://review.example")
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://fixture:awrongsecret@db.railway.internal/db"
    )
    monkeypatch.setenv(
        "SUPPORTPILOT_REVIEWER_CODE", "local-only-reviewer-fixture-not-a-secret"
    )
    monkeypatch.setenv("SUPPORTPILOT_ALLOW_PAID", "0")
    monkeypatch.setenv("SUPPORTPILOT_RESERVATION_LIMIT_MILLS", "0")


def test_production_matches_only_canonical_origin_and_never_trusts_forwarding(release):
    allowed = {"host": "review.example", "origin": "https://review.example"}
    assert conversation.local_origin(allowed)
    assert not conversation.local_origin(
        {**allowed, "host": "other.example", "x-forwarded-host": "review.example"}
    )
    assert not conversation.local_origin({**allowed, "origin": "http://review.example"})
    assert conversation.session_cookie().startswith("__Host-")


def test_production_rejects_unsafe_settings_without_echoing_values(
    monkeypatch, release
):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://u:fixture-sensitive-marker@db.example/db"
    )
    with pytest.raises(config.ConfigurationError) as error:
        config.release_config()
    assert "fixture-sensitive-marker" not in str(error.value)


def test_release_paid_flags_fail_closed(monkeypatch, release):
    assert config.budget_mills() == 0 and not config.paid_enabled()
    monkeypatch.setenv("SUPPORTPILOT_LIVE_VOICE", "1")
    with pytest.raises(config.ConfigurationError, match="paid opt-in"):
        config.release_config()
    monkeypatch.setenv("SUPPORTPILOT_RESERVATION_LIMIT_MILLS", "901")
    assert config.budget_mills() == 0
    with pytest.raises(config.ConfigurationError, match="ceiling"):
        config.release_config()


def test_production_rejects_malformed_cookie_before_storage(monkeypatch, release):
    from fastapi.testclient import TestClient

    from supportpilot import session_store
    from supportpilot.main import app

    async def fail(*args, **kwargs):
        pytest.fail("Unissued token shape reached database intake")

    monkeypatch.setattr(session_store.store, "ensure", fail)
    with TestClient(app, base_url="https://review.example") as browser:
        browser.cookies.set("__Host-supportpilot_session", "not-issued")
        response = browser.post(
            "/api/sessions", headers={"Origin": "https://review.example"}
        )
        assert response.status_code == 401
        assert browser.get("/api/observability").status_code == 401


def test_production_db_slots_reject_overload(monkeypatch, release):
    import psycopg

    from supportpilot import session_store

    async def exercise():
        monkeypatch.setattr(session_store, "DB_SLOTS", asyncio.Semaphore(1))
        async with session_store.connection_slot():
            with pytest.raises(psycopg.OperationalError):
                async with session_store.connection_slot():
                    pytest.fail("Second slot was admitted")
        async with session_store.connection_slot():
            pass

    asyncio.run(exercise())


@pytest.mark.parametrize("stale", [True, False])
def test_replay_interrupts_before_advancing_the_browser_cursor(monkeypatch, stale):
    from supportpilot import session_store

    @asynccontextmanager
    async def current(_token, sequence):
        if sequence == 2 and not stale:
            raise TimeoutError
        yield sequence != 2

    async def events():
        for sequence in range(1, 4):
            yield f"id: {sequence}\ndata: synthetic\n\n"

    messages = []

    async def send(message):
        messages.append(message)

    monkeypatch.setattr(session_store.store, "replay_current", current)
    stream = conversation.ScopedEventStream("fixture", events())
    asyncio.run(stream.stream_response(send))
    assert messages[1]["body"].startswith(b"id: 1\n")
    assert messages[2]["body"] == (b"event: reset\ndata: {}\n\n" if stale else b"")
    assert messages[2]["more_body"] is False
    assert len(messages) == 3
