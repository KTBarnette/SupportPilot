# SupportPilot

SupportPilot is a fictional B2B support assistant with a shared chat and voice conversation. It answers approved policy questions with sources, calculates a synthetic Enterprise upgrade estimate, and records one simulated request after you explicitly confirm. The reviewer profile uses synthetic identity and account fixtures.

## Run locally

Install Docker with Compose support. Start the default app and PostgreSQL on loopback. The default starts without provider configuration.

```sh
docker compose --env-file /dev/null up --build --wait
curl --fail http://127.0.0.1:8765/api/ready
```

Open [the local app](http://127.0.0.1:8765) to check readiness. If Docker Desktop cannot mount a macOS Documents checkout, use a checkout outside that folder. Use the isolated, no-key M4 tool fixture for an interactive offline demo of policy retrieval and confirmation. Start from a fresh named Compose project for each flagship receipt. The PostgreSQL image is now Alpine-based. Preserve older Debian volumes and use a logical dump and restore if you need their contents.

```sh
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --input /app/fixtures/m3
```

Open [the offline tool demo](http://127.0.0.1:20765). Ask “Can I move to Enterprise, and what fee applies?” Verify `pro-fee` with its code from [the synthetic fixture](fixtures/m4/accounts.json), then ask again. Review the three sources and $90.00 estimate. Select **Confirm simulated request**. Refresh to see the same durable receipt. An outstanding request remains unique across browser sessions.

## Architecture and tradeoffs

| Area | Implementation |
|---|---|
| Web and API | Static Next.js and FastAPI share one origin. Text streams over SSE, microphone PCM over WebSocket. A bounded event journal supports replay and recovery. |
| Shared session | An opaque HttpOnly cookie identifies PostgreSQL history, the current turn lease, verified fixture context, confirmation and receipt. Text and final voice transcripts use one agent pipeline. |
| Policy retrieval | Heading and subsection boundaries keep each clause and its exceptions together. Seeds retain document ID, revision, effective dates, tier, source text, checksum and embedding model. PostgreSQL filters current approved revisions and permitted tiers before exact pgvector cosine ranking. The selected similarity floor is 0.10 for deterministic embeddings or 0.70 for live embeddings, with a 0.06 conflict margin. The verifier checks agreed source groups, fact consistency, workspace scope and policy manifest before any claim is published. |
| Tool orchestration | A bounded state machine selects allowlisted legal steps. It verifies scope, reads subscription and agreement, retrieves applicable policy, and creates a versioned quote. The default selects deterministically. The opt-in GPT-6 Luna Responses planner orders the account and policy evidence checks. The server performs mandatory checks where only one step is legal, validates the evidence, and controls publication and confirmation. A complete estimate uses two provider selections within the 15-second turn deadline. |
| Confirmation | The user confirms with a dedicated control. Server transactions recheck ownership, age, policy and version. Unique constraints bind one receipt to the action and one outstanding upgrade to the account and target. Speech, text and retries of a cancelled quote cannot create an action. |
| Voice | Chromium AudioWorklet captures 24 kHz mono PCM. Local speech detection separates near-end speech from playback echo, interrupts audio immediately, and advances the generation. eSpeak NG renders approved text with the same Worklet reference used for echo suppression. New turns in other tabs retire stale playback. |
| Reliability | Bounded leases, journal retention, provider deadlines and one explicit eligible chat retry constrain failures. The diagnostics drawer reports safe metadata, latency, and provider-reported usage and estimated cost when available. Browser render timing and audible hardware results are separate evidence. |
| Release | One replica fits the current connection model. Exact vector search suits a small policy corpus. eSpeak reduces cost and preserves the exact policy text at the expense of a more synthetic voice. Identity, policy and receipt flows use synthetic fixtures scoped to this assessment. |

## Environment and safeguards

Use the root `.env` for a locally authorized provider smoke. Copy `.env.example` only when there is no existing `.env`. Edit the key locally and keep it outside Git, build arguments, screenshots and logs. The production service receives secrets at runtime. Test commands use `--env-file /dev/null` to avoid ambient credentials.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | Server-only key for live OpenAI features. Optional in deterministic profiles. |
| `DATABASE_URL` | Compose supplies the local URL. Production requires password authentication, a database and the DNS name accepted by the release validator. The cloud Compose deployment supplies that name as an internal alias. |
| `SUPPORTPILOT_ENV`, `SUPPORTPILOT_ORIGIN`, `SUPPORTPILOT_REVIEWER_CODE` | Release profile, canonical HTTPS origin and secret reviewer admission code. |
| `SUPPORTPILOT_RAG_MODE` | Omit for the basic profile. Set to `offline` for deterministic embeddings or explicitly approved `live` for the provider embedding adapter. |
| `SUPPORTPILOT_TOOLS` | Use `offline` for deterministic selection or `provider` for Responses-based selection. Both require offline RAG. Provider mode also requires the key, explicit paid opt-in, and an available reservation. |
| `SUPPORTPILOT_LIVE_CHAT`, `SUPPORTPILOT_LIVE_VOICE` | Opt-in runtime provider paths. Local overlays and the physical procedure describe the combinations. |
| `SUPPORTPILOT_ALLOW_PAID`, `SUPPORTPILOT_RESERVATION_LIMIT_MILLS` | Production requires explicit model-spend opt-in and a cap. Default production cap is zero. Local default is 900 milli-dollars ($0.90). The database rejects new provider reservations beyond the configured ceiling. Final invoiced usage can differ from reservation units. |
| `PORT` | Production listener port, default 8080 inside the container. |

Release admission requires a reviewer code and a Secure, host-only cookie. The app rejects cross-origin mutations and audio, bounds mutation bodies, WebSocket messages, event streams and provider work, and exposes no raw prompts in diagnostics. PostgreSQL is private, and the release profile checks immutable migrations and the selected catalog at readiness. See [security audit](SECURITY_AUDIT.md) and [deployment guide](DEPLOYMENT.md).

## Reproduce verification

```sh
(cd apps/api && uv sync --locked && uv run --locked ruff check . && uv run --locked pytest -q)
(cd apps/web && npm ci && npm run lint && npm run typecheck && npm run build)
python3 fixtures/m3/validate_fixtures.py
scripts/rehearse-release.sh
```

The private CI workflow runs the complete browser/Compose matrix using synthetic data. The [test plan](TEST_PLAN.md), [deployment rehearsal](DEPLOYMENT.md#local-production-rehearsal) and [assessment crosswalk](RELEASE_COMPLIANCE.md) map exact fixtures, expected evidence and reproduction steps. Preserve the data volume during recovery. For the legacy local Compose profile, apply retained-volume migrations sequentially following the relevant milestone evidence. The release profile runs and validates them at startup.

## Release status

The latest verified runtime is [`b1afba8`](https://github.com/KTBarnette/SupportPilot/tree/b1afba8ba12f463d01f1db1c0d87fcfba78377b3). The closure branch carries the deployment configuration and operator documentation. Hosted CI and earlier local/live acceptance are documented by tested SHA. Independent cloud staging, reviewer admission and final recording are pending. The hosted configuration starts with deterministic policy retrieval and tools. Live transcription and model-directed planning require an authorized provider profile. Incremental model chat and live embeddings are exercised with separate profiles. Browser render-stop telemetry and audible interruption are recorded separately.

[Architecture](ARCHITECTURE.md) · [Closure and evidence](RELEASE_CLOSURE.md) · [Cloud decision](CLOUD_DECISION.md) · [Deployment runbook](CLOUD_RUNBOOK.md) · [Hosted acceptance](HOSTED_ACCEPTANCE.md) · [Demo](DEMO_SCRIPT.md) · [Submission](SUBMISSION.md)
