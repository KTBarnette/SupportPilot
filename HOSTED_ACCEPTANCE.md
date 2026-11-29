# Hosted acceptance and reviewer access

**All hosted gates are PENDING.** Record actual time (Central or UTC), cloud region and hostname, exact runtime/documentation SHA, running image IDs/digests, browser/device/audio route, expected and observed outcomes, safe evidence location, approver and before/after ledger. Use synthetic fixtures only. Never capture cookies, OTPs, codes, keys, raw HTTP responses containing private data or complete provider payloads. Preserve any failed observation. [Cloud runbook](CLOUD_RUNBOOK.md) · [Requirement matrix](RELEASE_COMPLIANCE.md)

## Gate A — Infrastructure

- [ ] Independent VM, authorized personal account/region, eligible resource labels, cost records and review window confirmed.
- [ ] Trusted HTTPS at exact origin. Signed-in and denied Access behaviors correct, alternate host and direct origin fail, cloud SSH CIDR restricted, PostgreSQL internal-only. Verify edge cache bypass and both tested API ingress limits.
- [ ] Running images match reviewed identities, runtime hardening matches the independent disposition, no public app/DB ports, health and readiness return 200, correct pgvector and migration/seed checks pass.
- [ ] Validate key absent and zero-spend settings and ledger before request, secrets outside builds/logs, health and rollback owner assigned.

## Gate B — Zero-spend functional acceptance

- [ ] In fresh Chrome outside the VM, operator OTP opens Access. Omit or give an invalid app code and verify protected API admission is denied. Enter the correct code privately and observe the hardening attributes only of the Secure, HttpOnly, SameSite Strict session cookie. In a second clean authorized profile, positively verify history, observations and receipt isolation. Wrong Origin and wrong Host attempts are rejected through controlled tests.
- [ ] Ask “How many days do I have to request an invoice correction?” Check the active policy in UTC: r02 and 30 days through November 30, 2026, or r03 and 45 days from December 1. Verify the source and SSE progress before terminal, without edge buffering. Ask the weather and confirm unsupported escalation. Check a request for an unverified private fee is denied.
- [ ] Use synthetic `starter-flex` to exercise explicit confirmation. Request Enterprise quote, observe identity, subscription, agreement, applicable policies and quote, and verify no receipt after text “Yes.” Confirm once, then refresh/repeat confirmation and verify the same durable receipt and a single row in PostgreSQL. Preserve `pro-fee` for live acceptance. Stream diagnostics show safe prompt profile and elapsed time. Provider usage remains unavailable in this profile.
- [ ] Restart app and DB following the runbook. Require same history, receipt and ledger, clean health, no surprise admission from a second context, and unchanged budget `0|0|0`. Check available storage and encrypted backup.
- [ ] Voice provider calls are disabled. Any synthetic microphone/edge fixture is logged as mocked. Full audible WSS proof belongs to Gate C.

## Gate C — Separately authorized hosted live-provider acceptance

Kept operator-only. Profile changes recreate **app only** on the same volume. Use a scoped provider key, controlled window, cumulative ledger ceiling and an operator available to stop the connector. Never use historical ledgers as staging credits. One reservation unit is one milli-dollar of admission accounting, and billing may differ. [Source configuration and validation](https://github.com/KTBarnette/SupportPilot/blob/b1afba8ba12f463d01f1db1c0d87fcfba78377b3/apps/api/supportpilot/config.py) · [Synthetic acceptance prompts and profiles](https://github.com/KTBarnette/SupportPilot/blob/b1afba8ba12f463d01f1db1c0d87fcfba78377b3/MANUAL_ACCEPTANCE.md)

| Profile | Proposed reservation change, separately approved | Pass condition |
|---|---|---|
| Incremental live chat and cancel | +2 mills. Set live chat 1, voice 0, RAG and tools empty. | Prompt for six fictional support titles with explanations. Observe ≥2 provider text deltas before completion, one saved final and reported usage if present. In second turn cancel after a partial. Require HTTP 200 with selected body field `cancelled:true`, terminal cancelled SSE and absence of final assistant message after reload. If the body is missed or the response races to completion, preserve PARTIAL and stop if cap exhausted. |
| Grounded voice and planner | +32 mills. Set chat 0, voice 1, RAG offline, tools provider. | Ask cited invoice question and unsupported weather in chat. Verify `pro-fee` and store fictional reference amber. On Chrome speakers within one 75-second voice connection, observe WSS 101, mic waveform, partial and one final caption, spoken response, audible stop during barge-in and recovered turn. Ask recall and Enterprise quote. Check cross-mode recall both directions, two legal provider choices, six executed tool steps and $90/three scoped citations. Speech “Yes” creates no receipt. Confirm explicitly and verify scoped durable receipt/idempotency after refresh. Capture safe latency, usage, estimated cost and separate Worklet render-stop value. |
| Optional scoped canary or device retry | Live embeddings +3 mills, or an additional voice connection +30 mills plus any planned tool selections. Require distinct approval. | Retained live embedding canary at `bbf468c` remains valid historical evidence. If repeated use live RAG, tools empty, and seed before readiness. Verify positive revision and negative escalation. For second audio device capture that route's waveform, captions and audible stop. Never force a real upstream timeout or 429 to demonstrate resilience. |

Suggested initial combined approval is **34 mills** on a new zero ledger (cumulative cap 2 then 34). The voice/planner phase estimates about $0.022 in provider charges based on a maximum 75 seconds of transcription and two small planner calls. The prior acceptance consumed 104 mills in reservations with three admitted voice connections. Historical figures and reservations do not establish invoices. Reservation spending for the two chat requests is limited to two admissions; capture actual model telemetry where reported. [Transcription pricing](https://developers.openai.com/api/docs/models/gpt-live-transcribe) · [Responses model pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)

On the cloud VM in the same staging directory, create `live.yml` with protected permissions. Keep it outside Git. This override has no defaults that allow paid traffic without the operator's runtime inputs.

```yaml
services:
  app:
    environment:
      OPENAI_API_KEY: "${ACCEPT_KEY:?Set the authorized key}"
      SUPPORTPILOT_ALLOW_PAID: "1"
      SUPPORTPILOT_RESERVATION_LIMIT_MILLS: "${ACCEPT_MILLS:?Set the approved cumulative cap}"
      SUPPORTPILOT_LIVE_CHAT: "${ACCEPT_CHAT:?Set 0 or 1}"
      SUPPORTPILOT_LIVE_VOICE: "${ACCEPT_VOICE:?Set 0 or 1}"
      SUPPORTPILOT_RAG_MODE: "${ACCEPT_RAG-}"
      SUPPORTPILOT_TOOLS: "${ACCEPT_TOOLS-}"
```

In Bash with tracing disabled, enter approved values. Use `live.env` with mode 0600, verify the cumulative cap, and keep it outside screenshots or transcript capture.

```sh
umask 077
read -rsp 'Approved provider key: ' accept_key
printf '\n'
printf 'ACCEPT_KEY=%s\n' "$accept_key" > live.env
unset accept_key
# Chat/cancel phase only if approved, on a zero ledger.
printf 'ACCEPT_MILLS=2\nACCEPT_CHAT=1\nACCEPT_VOICE=0\nACCEPT_RAG=\nACCEPT_TOOLS=\n' >> live.env
live_dc() { sudo docker compose -p supportpilot-cloud --env-file review.env --env-file live.env -f compose.yml -f live.yml "$@"; }
live_dc config --quiet
live_dc up -d --no-build --no-deps --wait app
```

For the approved voice phase, regenerate `live.env` in the same way with `ACCEPT_MILLS=34`, chat 0, voice 1, RAG offline, tools provider, then rerun those last two commands. Keep the ledger cumulative and verify readiness and the active profile privately. For the optional separately approved live-RAG phase, add 3 to the cumulative cap, use chat 1, voice 0, RAG live, tools empty. Start only the app without waiting, then seed with `live_dc exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --live`. Recheck readiness and canary. On completion or failure, use `dc up -d --no-build --no-deps --force-recreate --wait app` and verify key absent and flags/cap zero, then remove the temporary key file and revoke/rotate the dedicated key as approved. Investigate safe symptoms before retrying. The closed provider mode may retain nonzero historical reservations. Securely store only sanitized evidence.

## Gate D — Reviewer and delivery checklist

- [ ] Approver grants reviewer access, identities and the start/end of review. Test exact private GitHub candidate link in a clean authorized reviewer context. Personal collaborator access may include write rights, so confirm the authorized access method before inviting. Keep stable main and draft PRs intact.
- [ ] Share exact HTTPS URL and instructions for OTP to an approved reviewer email, app admission code via agreed private channel, current synthetic fixture, microphone Allow, device selection and prompt examples. Access uses the reviewer's own email and requires no operator account. Confirm a clean external device can load independently, complete scope-appropriate checks and restart voice when permitted. Test against the actual reviewer's configured profile.
- [ ] Agree whether reviewers need real voice. Application-level global cap is atomic and starts at zero. There is one concurrent voice connection/app, a 75-second limit, up to six turns and bounded PCM, but no individual persistent spend quota. Per-source request/connection limits and Access restrict exposure without guaranteeing a per-reviewer allowance. If multiple independent voice demos are approved, propose **108 additional mills** beyond recorded acceptance (3 × 30 for voice and up to 18 planner selections). With 34 actually reserved, cumulative ceiling would be 142. Schedule voice windows to avoid collisions, monitor ledger per window and disable the key outside approved use. Estimated maximum transcription for three 75-second connections is about $0.064, plus metered planner usage. Confirm provider-side settings where enforceable, use limits in the application, and treat provider dashboard budget alerts as monitoring. Hard hold if the approved scope requires per-person enforcement or sufficient availability that cannot be demonstrated.
- [ ] Validate app/DB persistence and cost headroom for the review window. Do not use the already-confirmed fixture to promise a new receipt. Publish a list of distinct approved synthetic scenarios or show a permitted prior receipt with provenance. Resolve clean external acceptance, all three links, readable README and timed screen-plus-webcam Loom. Confirm the final allowed visibility independently, retain redacted evidence, then obtain explicit submission authorization.
