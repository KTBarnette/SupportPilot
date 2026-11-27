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
