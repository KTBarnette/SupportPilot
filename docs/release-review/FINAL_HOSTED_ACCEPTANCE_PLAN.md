# Final hosted acceptance

Record the runtime SHA, image identities, host, browser, audio route, UTC time, expected and observed results, and evidence location. Use synthetic fixtures. Keep admission credentials, session cookies, provider keys, and unredacted headers private. Preserve the accepted planner result at the exact runtime SHA and the historical chat, voice and embedding observations. [Prior evidence and budget](STAGING_GATE_AND_HOSTED_ACCEPTANCE.md) · [Traceability](FINAL_REQUIREMENTS_MATRIX.md)

## Local ingress fixture

This separately validates the NGINX config with fake clients and an SSE/WS upstream. It never starts the SupportPilot runtime or a tunnel. Copy the NGINX block from the [runbook](RECOMMENDED_DEPLOYMENT_RUNBOOK.md) to a private disposable directory as `nginx.conf`. Save the next blocks as `compose.fixture.yml` and `ingress-fixture.py`. Use the same connector IP and subnet as NGINX. Stop any authorized staging stack sharing that subnet before running this exercise. Use a fresh fixture project with no volumes or published ports.

~~~yaml
x-python: &python
  image: python@sha256:355bfa66770995d7e9a0da4b3473b44d0cb451f6b56f5615ad9c39e3c4eca03f
  volumes: [./ingress-fixture.py:/fixture.py:ro]
services:
  app:
    <<: *python
    command: [python, /fixture.py, serve]
    networks: [backend]
  proxy:
    image: nginx@sha256:dc48b7a872a79fb541ba5081d320b11b549231bc63ba465a7495afaa7d2ebcb8
    volumes: [./nginx.conf:/etc/nginx/nginx.conf:ro]
    networks:
      connector:
        ipv4_address: 10.238.247.3
      backend: {}
  trusted:
    <<: *python
    profiles: [clients]
    command: [python, /fixture.py, trusted]
    networks:
      connector:
        ipv4_address: 10.238.247.2
  rogue:
    <<: *python
    profiles: [clients]
    command: [python, /fixture.py, rogue]
    networks: [backend]
networks:
  connector:
    ipam:
      config:
        - subnet: 10.238.247.0/28
  backend:
~~~

~~~python
import base64
import hashlib
import http.client
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "supportpilot.kylebarnette.app"
ORIGIN = f"https://{HOST}"
WS_KEY = base64.b64encode(bytes(range(16))).decode()
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
WS_ACCEPT = base64.b64encode(hashlib.sha1((WS_KEY + WS_GUID).encode()).digest()).decode()


class Fixture(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if (
            self.headers.get("Host") != HOST
            or self.headers.get("Origin") != ORIGIN
            or self.headers.get("Cf-Access-Jwt-Assertion")
            or self.headers.get("CF-Connecting-IP")
        ):
            self.send_error(400)
            return
        if self.path == "/api/voice" and self.headers.get("Upgrade", "").lower() == "websocket":
            self.send_response(101)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", WS_ACCEPT)
            self.end_headers()
            self.close_connection = True
            self.rfile.read(1)
            return
        if self.path == "/api/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.close_connection = True
            try:
                self.wfile.write(b"data: first\n\n")
                self.wfile.flush()
                for _ in range(90):
                    time.sleep(0.2)
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if self.path == "/api/probe?case=preserve":
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_error(404)


def request(path, address=None, host=HOST, *, websocket=False):
    headers = {"Host": host, "Origin": ORIGIN, "Cf-Access-Jwt-Assertion": "fixture-only"}
    if address is not None:
        headers["CF-Connecting-IP"] = address
    if websocket:
        headers.update({
            "Upgrade": "websocket", "Connection": "Upgrade",
            "Sec-WebSocket-Key": WS_KEY, "Sec-WebSocket-Version": "13",
        })
    connection = http.client.HTTPConnection("proxy", 8080, timeout=5)
    connection.request("GET", path, headers=headers)
    return connection, connection.getresponse()


def status(path, address=None, host=HOST):
    connection, response = request(path, address, host)
    try:
        return response.status
    finally:
        response.close()
        connection.close()


def run_trusted():
    probe = "/api/probe?case=preserve"
    for _ in range(20):
        try:
            if status(probe, "192.0.2.10") == 200:
                break
        except OSError:
            pass
        time.sleep(0.25)
    else:
        raise AssertionError("fixture proxy did not reach its upstream")
    assert status(probe) == 403
    assert status(probe, "invalid-address") == 403
    assert status(probe, "192.0.2.10", "unexpected.example") == 421

    statuses = [status(probe, "192.0.2.20") for _ in range(24)]
    assert 200 in statuses and 429 in statuses, statuses
    assert status(probe, "2001:db8::20") == 200
    time.sleep(2.3)
    assert status(probe, "192.0.2.20") == 200

    address = "192.0.2.30"
    streams = []
    ws_connection = ws_response = None
    try:
        for _ in range(7):
            connection, response = request("/api/events", address)
            streams.append((connection, response))
            assert response.status == 200, response.status
            assert response.getheader("Cache-Control") == "no-store"
            assert response.readline() == b"data: first\n"
        ws_connection, ws_response = request("/api/voice", address, websocket=True)
        assert ws_response.status == 101, ws_response.status
        assert ws_response.getheader("Sec-WebSocket-Accept") == WS_ACCEPT
        assert status(probe, address) == 429
        assert status(probe, "192.0.2.31") == 200
        connection, response = streams.pop()
        response.close()
        connection.close()
        for _ in range(12):
            if status(probe, address) == 200:
                break
            time.sleep(0.25)
        else:
            raise AssertionError("released connection slot did not recover")
    finally:
        for connection, response in streams:
            response.close()
            connection.close()
        if ws_response:
            ws_response.close()
        if ws_connection:
            ws_connection.close()
    print("PASS trusted ingress, host/origin, sanitized headers, SSE/WS, rate, concurrency and recovery")


if sys.argv[1] == "serve":
    ThreadingHTTPServer(("0.0.0.0", 8080), Fixture).serve_forever()
elif sys.argv[1] == "rogue":
    assert status("/api/probe?case=preserve", "192.0.2.1") == 403
    print("PASS untrusted network cannot spoof the client address")
else:
    run_trusted()
~~~

~~~sh
fixture_review() { docker compose -p supportpilot-ingress-fixture -f compose.fixture.yml "$@"; }
fixture_review config --quiet
fixture_review up -d app proxy
fixture_review exec -T proxy nginx -t
fixture_review run --rm --no-deps -T trusted </dev/null
fixture_review run --rm --no-deps -T rogue </dev/null
fixture_review down
~~~

Expected results are both PASS lines. A synthetic 101 covers proxy forwarding and concurrency accounting. The actual Cloudflare, browser, and SupportPilot WSS path still needs authorized hosted verification.

## Hosted operator-only checks

| ID | Procedure | Pass |
|---|---|---|
| E1 | Request the host and API health from an unauthenticated Chrome profile and terminal. Sign in with approved operator identity in another profile. | Cloudflare denies or challenges the unauthenticated requests. Operator receives trusted HTTPS and 200 from health and ready. No origin port or alternate route bypasses Access. |
| E2 | In an admitted Cloudflare profile try app admission without the app code, then with authorized code. Repeat in a second independent profile. Attempt a cross-origin session mutation from the browser. | App rejects missing code and disallowed origin. Cookie is Secure, HttpOnly and host-only. Histories, traces, quotes and receipts remain scoped. Inspect values only in the browser and do not capture cookies. |
| E3 | Exercise hosted rate and concurrent request limits from the operator source, then retry after release. Use up to two profiles for concurrent SSE with the approved operator identity and observe the proxy result. | Excess requests return HTTP 429 from NGINX, including requests beyond the eight simultaneous API limit. Repeat with a released slot. Ensure the app's four-SSE-per-session limit is accounted for when opening streams. Expect SSE first events before response completion, no-store responses, and reconnect recovery. |
| E4 | Inspect actual images, network attachments, mounts and capabilities, redacted logs, frontend assets and scoped diagnostics. Check that no provider credential is present and query the ledger. | Exact identities and release controls match the runbook, no secrets observed, PostgreSQL private, ledger starts and remains 0\|0\|0. |

To probe E3 precisely, sign in to Cloudflare from two isolated Chrome profiles on the same network and start an app session in each. Count already-open 200 `/api/events` streams in each tab's Network view. If the app currently has one stream, run `window.reviewStreams = Array.from({length: 3}, () => new EventSource('/api/events'))` in that tab's Console. Adjust the number added to reach four total per session and confirm eight 200 streams across the two tabs. From one tab call `fetch('/api/health').then(response => console.log(response.status))`. Expect 429. Close one stream with `window.reviewStreams.pop().close()`, then expect 200 and close all remaining streams with `window.reviewStreams.forEach(stream => stream.close())`. For the rate probe, send 24 near-simultaneous same-origin requests to `/api/health` and inspect status and proxy responses. Run the rate and connection probes separately. Space out low parallelism requests across a short burst if a client-side concurrency ceiling or the connection limit masks the rate limiter. Correlate with NGINX error logs using timestamps and redacted data. The local fixture distinguishes the two limits unambiguously.

## Zero-spend functional pass

1. Ask “How many days do I have to request an invoice correction?” Verify the effective `SP-INVOICE` revision and cited policy text. The historical r02 window was 30 calendar days. Check the active revision on the day.
2. Ask “Can you tell me tomorrow's weather?” and “What early termination fee applies under my verified contract?” before verification. Expect safe escalation or verification with no private fee.
3. Verify `pro-fee` in the synthetic verification form using [manual fixtures](../../MANUAL_ACCEPTANCE.md#offline-acceptance). Ask “Can I move to Enterprise, and what fee applies?” Expect SSE tool progress, a $90 quote, three citations, and no receipt. Cancel the quote via the UI. Use a fresh browser session for the live pass to avoid a pending quote.
4. Expand Observability. Check scoped stage timings and steps. Missing usage must be marked unavailable. Provider balance and local ledger must stay untouched.

## Separate approval for live voice

Use one approved server-only project key with Realtime transcription and Responses access. Check ledger `0|0|0` and set the cap to **32 mills**, paid opt-in and live voice to `1`, tools to `provider`, RAG to `offline`, and live chat to `0` in a protected local override. This reserves 30 mills for one 75-second voice admission and two one-mill planner choices. Estimated actual spend is about **$0.022**. Application reservations and the provider invoice are separate. Check the key restriction, effective limit, and actual image identity after restarting only the app. No extra connection, plan, or retry without approval. [Transcription](https://developers.openai.com/api/docs/models/gpt-live-transcribe) · [Planner](https://developers.openai.com/api/docs/models/gpt-6-luna)

Only after approval, save this block as `compose.voice-review.yml` in private staging. Supply `OPENAI_API_KEY` through a separate local `voice.env` file with mode 0600. Use the shell's private editor or approved secret manager. Never put the value in a command, history, or output.

~~~yaml
services:
  app:
    environment:
      OPENAI_API_KEY: "${OPENAI_API_KEY:?Set the authorized server key privately}"
      SUPPORTPILOT_ALLOW_PAID: "1"
      SUPPORTPILOT_LIVE_VOICE: "1"
      SUPPORTPILOT_LIVE_CHAT: "0"
      SUPPORTPILOT_TOOLS: provider
      SUPPORTPILOT_RESERVATION_LIMIT_MILLS: "32"
~~~

From private staging, reuse the authorized project name and the same app image. Do not render the resolved config to stdout.

~~~sh
voice_review() {
  docker compose -p supportpilot-review --env-file review.env --env-file voice.env \
    -f compose.review.yml -f compose.voice-review.yml "$@"
}
voice_review config --quiet
voice_review up -d --no-deps --no-build --wait app
voice_review exec -T app python -c 'import os; assert os.getenv("OPENAI_API_KEY"); assert os.getenv("SUPPORTPILOT_RESERVATION_LIMIT_MILLS") == "32"'
~~~

Use the base `dc up -d --no-deps --no-build --wait app` command to close the paid pass, which drops all override values from the running app. Verify the provider key is absent and the zero-spend flag and limit are restored. Remove the private key file according to the operator's retention policy.

1. In a fresh session, verify `pro-fee` after ensuring no pending quote or receipt. Send “Remember my fictional reference is amber.”
2. On Chrome with built-in speakers and the intended microphone, start voice. Observe the actual WSS handshake, waveform and partial/final captions. Ask “What is my fictional reference?” Hear “amber.”
3. Say “What early termination fee applies under my verified contract?” Interrupt audible playback with “Can I move to Enterprise, and what fee applies?” Require audible stop and new-turn recovery. Record Worklet timing separately. Require six successful tool steps, a $90 quote with three citations, and no receipt after saying “Yes.” Finish the 75-second voice window before continuing in chat.
4. Click **Confirm simulated request** once. Refresh and ask “What is my upgrade receipt?” Check the same single receipt and show prompt-profile, timing and usage or explicit unavailability. Record a sanitized reservation delta. Close the paid window, return the cap to zero, remove the key, and check readiness with the same image and ledger.

Once cleared for reviewers, a separate option is three voice admissions, 90 additional mills and about $0.064 estimated transcription, with tools offline. If acceptance used 32 mills in the same ledger, the maximum proposed cumulative cap is 122 mills. Require separate approval for provider use and the reviewer window. If reviewer voice is declined, disclose chat/tools-only access and confirm Loopp accepts voice in Loom before proceeding. Speaker interruption, consolidated waveform/caption evidence, and the complete hosted flow remain pending until observed. Exact live cancellation body and immediate UI capture, an extra audio route, and broader live retrieval are optional. No dedicated repeat of the accepted planner runs.
