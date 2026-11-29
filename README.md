# SupportPilot

SupportPilot is a full-stack support agent for a fictional B2B SaaS. It answers policy questions with citations, carries context between chat and voice, and can record a simulated Enterprise upgrade after explicit confirmation.

**Start here** · [Reviewer quick-start](REVIEWER_GUIDE.md) · [Exact runtime source](https://github.com/KTBarnette/SupportPilot/tree/b1afba8ba12f463d01f1db1c0d87fcfba78377b3) · [Runtime CI](https://github.com/KTBarnette/SupportPilot/actions/runs/46094897763) · [Assessment evidence](RELEASE_COMPLIANCE.md)

The pinned baseline below provides a reproducible offline evaluation. The OCI deployment passed operator-only, zero-spend hosted acceptance. Live hosted acceptance, independent reviewer access and the Loom are pending. [Gate 1 evidence](GATE1_RESULTS.md) · [Final release audit and operator plan](FINAL_RELEASE_AUDIT.md)

## Run the offline demo

Use Docker Engine or Docker Desktop with Compose v2.24.4 or later. The first build downloads dependencies and base images. The demo needs no provider key. Choose a new project name if the demo volume already has the simulation you want to replay. On macOS, clone outside Documents if Docker Desktop lacks permission to mount that folder.

```sh
git clone https://github.com/KTBarnette/SupportPilot.git supportpilot-review
cd supportpilot-review
git switch --detach b1afba8ba12f463d01f1db1c0d87fcfba78377b3
export REVIEW_PROJECT=supportpilot-review
docker compose --env-file /dev/null -p "$REVIEW_PROJECT" -f compose.yml -f compose.m4-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p "$REVIEW_PROJECT" -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --input /app/fixtures/m3
curl --fail http://127.0.0.1:20765/api/ready
```

Open [the local demo](http://127.0.0.1:20765) and follow the [reviewer prompts and synthetic account guide](REVIEWER_GUIDE.md). This profile fixes the policy date to November 26, 2026 and adds a short tool delay for visible progress. The no-key profile covers grounding, tool progress, confirmation and receipt persistence. It does not provide live microphone transcription. The base Compose stack on port 8765 is a foundation smoke profile, with grounding and tools supplied by overlays.

Stop the local demo with the same project and Compose files. The volume retains receipts and history.

```sh
docker compose --env-file /dev/null -p "$REVIEW_PROJECT" -f compose.yml -f compose.m4-test.yml down
```

## Architecture and trade-offs

| Area | Design |
|---|---|
| Web and API | FastAPI serves a static Next.js export from one origin. SSE carries text deltas when the profile emits them, plus progress and terminal events. Voice uses a separate WebSocket for audio and transcripts. A bounded PostgreSQL event journal supports replay after reconnect. |
| Grounding and chunking | Each chunk follows a policy heading/subsection so a rule and its exceptions stay together. Stable IDs, revision dates, tier, visibility, checksum and source metadata make a citation auditable. PostgreSQL filters approved, effective and entitled revisions before exact pgvector cosine ranking. Exact search is simple for this small corpus. |
| Confidence and publication | Similarity floors are 0.10 for the deterministic embedding adapter and 0.70 for the live adapter, with a 0.06 conflict margin. These scores are specific to each mode. The verifier also checks fact consistency, source groups, workspace scope and the catalog manifest. Uncertain cases clarify or escalate. |
| Tools and actions | A bounded state machine checks fixture identity, subscription, contract and tier policy, then prepares a versioned quote. The default path is deterministic. In the authorized provider profile GPT-6 Luna orders eligible reads and the server validates the calls and performs mandatory steps. Confirming is a separate transaction that rechecks ownership, plan, state, expiry and evidence. Unique constraints make replay return a single outcome. |
| Voice and shared state | Chromium AudioWorklet sends 24 kHz mono PCM over WSS in production. The provider transcribes audio, and the same agent path uses final transcripts or typed text. eSpeak NG plays the approved answer. Local speech detection and generation fencing stop playback and discard stale audio. The same session cookie resolves PostgreSQL history, verified workspace and receipts. Changing workspace clears scoped context. |
| Reliability | Timeouts, throttling and failed tool reads terminate safely. An eligible failed chat turn offers one explicit retry, with cooldown after throttling. The session journal and version checks protect against stale completions, while durable receipts survive refresh and restart. Fault injection and physical audio have separate evidence. |
| Observability and cost | Expand **Turn diagnostics** for a redacted prompt profile, stage/tool timings and provider usage where available. Counts and estimated cost are labeled, and missing data stays unavailable. The shared reservation ledger limits admission to paid calls. Estimates and reservation units can differ from invoices. |
| Release scope | One replica matches current concurrency limits. Production uses a Secure host-only cookie, exact Host and Origin checks, and a private password-authenticated database. Synthetic fixture codes model roles. eSpeak gives controlled wording and lower synthesis cost, with a less natural voice. |

## Configuration

The committed [environment template](.env.example) is complete for operator-supplied app settings. Docker supplies the static directory and the release alias for private database DNS. Railway’s environment marker is platform-injected when applicable. Cloud-only credentials and settings are covered by the [operator runbook](CLOUD_RUNBOOK.md).

| Setting | Use |
|---|---|
| `DATABASE_URL`, `PORT` | Compose provides the local URL. Production requires password authentication and the accepted internal DNS name. The app listens on 8080 by default in the container. |
| `SUPPORTPILOT_ENV`, `SUPPORTPILOT_ORIGIN`, `SUPPORTPILOT_REVIEWER_CODE` | Production mode, one canonical HTTPS origin and the private app admission code. |
| `SUPPORTPILOT_RAG_MODE`, `SUPPORTPILOT_TOOLS` | Deterministic or live embeddings, and deterministic or provider tool ordering. Both tool profiles require offline RAG. |
| `OPENAI_API_KEY`, `SUPPORTPILOT_LIVE_CHAT`, `SUPPORTPILOT_LIVE_VOICE` | Server-only key and live provider switches. Incremental provider chat and the grounded voice/planner demo use different profiles. |
| `SUPPORTPILOT_ALLOW_PAID`, `SUPPORTPILOT_RESERVATION_LIMIT_MILLS` | Paid opt-in and capped database reservations. Production defaults to zero. Keep the key absent for the no-spend demo. |

Keep keys and admission codes outside Git, build arguments, logs and recordings. The offline commands above bypass ambient Compose `.env` settings.

## Verification

From the pinned checkout, use the Node and Python versions in `.node-version` and `.python-version`.

```sh
(cd apps/api && env -u OPENAI_API_KEY uv run --locked ruff check . && env -u OPENAI_API_KEY uv run --locked pytest -q)
(cd apps/web && npm ci && npm run lint && npm run typecheck && npm run build)
python3 fixtures/m3/validate_fixtures.py
```

The [full test plan](TEST_PLAN.md) covers the Playwright profiles and deterministic recovery fixtures. The [assessment crosswalk](RELEASE_COMPLIANCE.md) shows implementation, local evidence, live evidence and open hosted gates. [Architecture details](ARCHITECTURE.md) · [Hosted acceptance](HOSTED_ACCEPTANCE.md)
