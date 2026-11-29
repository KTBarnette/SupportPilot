from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from supportpilot import access_jwt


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


@pytest.fixture
def rsa_pair():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def jwk(rsa_pair):
    numbers = rsa_pair.public_key().public_numbers()

    def b64(value: int) -> str:
        raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
        return jwt.utils.base64url_encode(raw).decode()

    return {
        "kty": "RSA",
        "kid": "fixture-access-key",
        "use": "sig",
        "alg": "RS256",
        "n": b64(numbers.n),
        "e": b64(numbers.e),
    }


def mint(rsa_pair, *, aud, iss, kid="fixture-access-key"):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "aud": aud,
            "iss": iss,
            "sub": "fixture-user",
            "email": "operator@example.com",
            "exp": now + timedelta(seconds=60),
            "nbf": now - timedelta(seconds=5),
            "iat": now,
        },
        rsa_pair,
        algorithm="RS256",
        headers={"kid": kid, "typ": "JWT"},
    )


def test_access_settings_require_matching_pair(monkeypatch):
    monkeypatch.delenv("SUPPORTPILOT_ACCESS_TEAM_DOMAIN", raising=False)
    monkeypatch.delenv("SUPPORTPILOT_ACCESS_AUD", raising=False)
    assert access_jwt.access_settings() is None
    monkeypatch.setenv(
        "SUPPORTPILOT_ACCESS_TEAM_DOMAIN", "https://demo.cloudflareaccess.com"
    )
    with pytest.raises(Exception, match="Access team domain"):
        access_jwt.access_settings()


def test_verify_assertion_accepts_signed_token(monkeypatch, rsa_pair, jwk):
    team = "https://demo.cloudflareaccess.com"
    aud = "fixture-aud-tag-0123456789ab"
    access_jwt.clear_key_cache()

    def fake_get(url, timeout=3.0):
        assert url == f"{team}/cdn-cgi/access/certs"

        class Reply:
            def raise_for_status(self):
                return None

            def json(self):
                return {"keys": [jwk]}

        return Reply()

    monkeypatch.setattr(access_jwt.httpx, "get", fake_get)
    claims = access_jwt.verify_assertion(mint(rsa_pair, aud=aud, iss=team), team, aud)
    assert claims["email"] == "operator@example.com"


def test_production_rejects_missing_or_forged_access_jwt(
    monkeypatch, rsa_pair, jwk, release
):
    from supportpilot.main import app

    team = "https://demo.cloudflareaccess.com"
    aud = "fixture-aud-tag-0123456789ab"
    monkeypatch.setenv("SUPPORTPILOT_ACCESS_TEAM_DOMAIN", team)
    monkeypatch.setenv("SUPPORTPILOT_ACCESS_AUD", aud)
    access_jwt.clear_key_cache()

    class Reply:
        def raise_for_status(self):
            return None

        def json(self):
            return {"keys": [jwk]}

    monkeypatch.setattr(access_jwt.httpx, "get", lambda url, timeout=3.0: Reply())
    with TestClient(app, base_url="https://review.example") as browser:
        assert browser.get("/api/health").status_code == 200
        denied = browser.post(
            "/api/sessions", headers={"Origin": "https://review.example"}
        )
        assert denied.status_code == 401
        assert denied.json()["detail"] == "Access required."
        forged = mint(rsa_pair, aud="other-audience-tag-xxxx", iss=team)
        forged_reply = browser.post(
            "/api/sessions",
            headers={
                "Origin": "https://review.example",
                "Cf-Access-Jwt-Assertion": forged,
            },
        )
        assert forged_reply.status_code == 401
        assert forged_reply.json()["detail"] == "Access required."
        token = mint(rsa_pair, aud=aud, iss=team)
        passed_access = browser.post(
            "/api/sessions",
            headers={
                "Origin": "https://review.example",
                "Cf-Access-Jwt-Assertion": token,
            },
        )
        assert passed_access.json().get("detail") != "Access required."


def test_websocket_requires_origin_access_before_session_check(
    monkeypatch, rsa_pair, jwk, release
):
    from starlette.websockets import WebSocketDisconnect

    from supportpilot import voice
    from supportpilot.main import app

    team = "https://demo.cloudflareaccess.com"
    aud = "fixture-aud-tag-0123456789ab"
    monkeypatch.setenv("SUPPORTPILOT_ACCESS_TEAM_DOMAIN", team)
    monkeypatch.setenv("SUPPORTPILOT_ACCESS_AUD", aud)
    access_jwt.clear_key_cache()
    monkeypatch.setattr(
        access_jwt.httpx,
        "get",
        lambda url, timeout: access_jwt.httpx.Response(
            200, json={"keys": [jwk]}, request=access_jwt.httpx.Request("GET", url)
        ),
    )
    looked_up = []

    async def snapshot(token):
        looked_up.append(token)
        return {}

    monkeypatch.setattr(voice.state.store, "snapshot", snapshot)
    token = "x" * 43
    base_headers = {
        "Origin": "https://review.example",
        "Cookie": f"__Host-supportpilot_session={token}",
    }
    with TestClient(app, base_url="https://review.example") as browser:
        for assertion in (
            {},
            {"Cf-Access-Jwt-Assertion": "invalid"},
            {"Cf-Access-Jwt-Assertion": mint(rsa_pair, aud="unrelated", iss=team)},
        ):
            with (
                pytest.raises(WebSocketDisconnect) as closed,
                browser.websocket_connect(
                    "wss://review.example/api/voice", headers=base_headers | assertion
                ),
            ):
                pytest.fail("Access-denied upgrade reached the voice handler.")
            assert closed.value.code == 1008
        assert not looked_up
        auth = {"Cf-Access-Jwt-Assertion": mint(rsa_pair, aud=aud, iss=team)}
        with browser.websocket_connect(
            "wss://review.example/api/voice", headers=base_headers | auth
        ) as socket:
            assert socket.receive_json()["message"] == "Live voice is disabled."
        assert looked_up == [token]


@pytest.mark.parametrize("change", ("wrong_issuer", "expired", "wrong_signature"))
def test_verifier_checks_signature_issuer_and_lifetime(monkeypatch, rsa_pair, change):
    team = "https://demo.cloudflareaccess.com"
    aud = "fixture-aud-tag-0123456789ab"
    monkeypatch.setattr(
        access_jwt, "_load_keys", lambda _: {"fixture": rsa_pair.public_key()}
    )
    claims = {
        "aud": aud,
        "iss": "https://wrong.cloudflareaccess.com"
        if change == "wrong_issuer"
        else team,
        "sub": "fixture-user",
        "exp": datetime.now(UTC)
        + timedelta(seconds=-30 if change == "expired" else 60),
    }
    signing_key = rsa_pair
    if change == "wrong_signature":
        signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(
        claims, signing_key, algorithm="RS256", headers={"kid": "fixture"}
    )
    with pytest.raises(jwt.InvalidTokenError):
        access_jwt.verify_assertion(token, team, aud)
