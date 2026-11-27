"""Exercise checksum readiness and receipt persistence on the owned disposable stack."""

import json
import ssl
import subprocess
import uuid
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, HTTPCookieProcessor, Request, build_opener

ORIGIN = "https://localhost:23765"
COMPOSE = [
    "docker", "compose", "--env-file", "/dev/null", "-p", "supportpilot-m7-test",
    "-f", "compose.yml", "-f", "compose.m7-test.yml",
]


def compose(*args):
    return subprocess.run([*COMPOSE, *args], capture_output=True, check=True, text=True).stdout.strip()


def query(sql):
    return compose("exec", "-T", "db", "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
                   "-U", "supportpilot_local", "-d", "supportpilot", "-c", sql)


def main():
    client = build_opener(HTTPSHandler(context=ssl._create_unverified_context()),
                          HTTPCookieProcessor(CookieJar()))

    def request(path, data=None):
        encoded = json.dumps(data).encode() if data is not None else None
        req = Request(ORIGIN + path, encoded, {"Origin": ORIGIN, "Content-Type": "application/json"})
        with client.open(req, timeout=8) as response:
            return json.load(response)

    digest = query("SELECT sha256 FROM support_schema_migrations WHERE name='005_upgrade_requests.sql'")
    assert len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest)
    query("UPDATE support_schema_migrations SET sha256=repeat('0',64) WHERE name='005_upgrade_requests.sql'")
    try:
        try:
            request("/api/ready")
        except HTTPError as exc:
            assert exc.code == 503
        else:
            raise AssertionError("Readiness accepted an unexpected migration checksum.")
        assert request("/api/health") == {"status": "ok"}
    finally:
        query(f"UPDATE support_schema_migrations SET sha256='{digest}' WHERE name='005_upgrade_requests.sql'")

    request("/api/sessions", {"reviewer_code": "local-only-reviewer-fixture-not-a-secret"})
    assert request("/api/identity/verify", {"account_alias": "pro-waived", "demo_code": "DEMO-03-ONLY"})["status"] == "verified"
    request("/api/turns", {"id": str(uuid.uuid4()), "text": "Can I move to Enterprise, and what fee applies?"})
    import time

    quote = None
    for _ in range(30):
        quote = request("/api/sessions", {})["confirmation"]
        if quote:
            break
        time.sleep(0.1)
    assert quote and quote["snapshot"]["fee_usd_cents"] == 0
    path = f"/api/confirmations/{quote['confirmation_id']}/accept"
    receipt = request(path, {"decision": "accept"})["receipt"]
    compose("restart", "app")
    compose("up", "--no-build", "--wait", "--wait-timeout", "40")
    assert request("/api/ready") == {"status": "ready"}
    assert request("/api/sessions", {})["receipts"] == [receipt]
    assert request(path, {"decision": "accept"})["receipt"] == receipt
    assert query("SELECT count(*) FROM support_schema_migrations") == "5"
    assert query("SELECT reservations + chat_reservations + policy_seed_reservations FROM m1_voice_budget") == "0"
    print("Checksum drift refused readiness; HTTPS restart preserved the original receipt and zero reservations.")


if __name__ == "__main__":
    main()
