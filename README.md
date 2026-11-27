# SupportPilot

SupportPilot is a technical assessment for a fictional B2B SaaS support agent. The planned demo follows a synthetic customer from an Enterprise upgrade question through policy retrieval, contract verification, explicit confirmation, and a simulated receipt.

## Status

M1 voice feasibility passed and merged at `1aabcf1`. M2 adds streaming chat and a shared PostgreSQL conversation. Retrieval, tools, deployment, and the Loom remain future milestones.

## Run locally

Start Docker Desktop, then run:

```sh
docker compose up --build --wait
```

Open http://127.0.0.1:8765. `/api/health` checks process liveness and `/api/ready` requires the local database and pgvector. Run `docker compose down` to stop the stack. The database has no published port and uses passwordless authentication on an isolated Compose network for synthetic local development only. Hosted configuration will use authenticated database access.

For component checks, use Node from `.node-version`, Python from `.python-version`, npm, and uv.

```sh
(cd apps/api && uv sync --locked && uv run --locked ruff check . && uv run --locked pytest -q)
(cd apps/web && npm ci && npm run lint && npm run typecheck && npm run build)
(cd apps/web && npx playwright install chromium && npm run test:e2e)
```

The Playwright smoke expects the Compose stack to be running. GitHub Actions checks repository hygiene, scans for secrets, audits dependencies, and runs the locked builds and tests. These checks require no paid provider credentials. Live provider and hardware tests have separate acceptance evidence.

## Run live chat and voice

Set `OPENAI_API_KEY` in the ignored repository-root `.env` with mode `600`. Only the explicit live override passes the key into the backend container at runtime. The local frontend connects to FastAPI on the same origin. Use synthetic speech exclusively.

For an existing Compose database, apply the additive migrations while the database is up. The commands preserve the existing reservation counter and stored conversations.

```sh
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U supportpilot_local -d supportpilot < migrations/002_voice_budget.sql
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U supportpilot_local -d supportpilot < migrations/003_shared_sessions.sql
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U supportpilot_local -d supportpilot < migrations/004_policy_grounding.sql
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U supportpilot_local -d supportpilot < migrations/005_upgrade_requests.sql
```

```sh
docker compose -f compose.yml -f compose.voice.yml up --build --wait
```

Open http://127.0.0.1:8765 in desktop Chrome. Send a chat message to see the response arrive incrementally, or select **Start voice**, permit microphone access, and use a fictional reference color. The microphone waveform tracks audio energy, live captions appear during speech, and the local eSpeak NG engine generates replies for browser playback. Speak during playback to interrupt it. Open **Voice diagnostics** to see the negotiated microphone settings and the browser render and turn timing. Stop and restart voice, then ask for the color to check that the same browser session retains context.

Voice permits one upstream connection at a time, up to 75 seconds, 60 seconds of submitted audio, and six turns. PostgreSQL reserves $0.03 for a voice connection and $0.001 for a chat turn against one $0.90 ceiling per retained database. Reservations persist through cancellation and failures. The browser session lasts 30 minutes and can display its latest 60 messages after refresh or app restart. Both modalities use the same six most recent bounded messages as model context. Keep the database volume to preserve conversation and reservations.

Stop voice in the browser when finished. To return to the default credential-free app and retain the local database, run:

```sh
docker compose up --wait
```

See the [test plan](TEST_PLAN.md#m1-voice-feasibility) for the synthetic live smoke and physical Chrome procedure.

## Planning documents

- [Assessment requirements](ASSESSMENT_REQUIREMENTS.md)
- [Product specification](PRODUCT_SPEC.md)
- [Architecture and chunking decisions](ARCHITECTURE.md)
- [Milestones and approval gates](IMPLEMENTATION_PLAN.md)
- [Test plan](TEST_PLAN.md)
- [Demo script](DEMO_SCRIPT.md)
- [Definition of done](DEFINITION_OF_DONE.md)

All application and test data are synthetic. Keep actual credentials outside source control.


## Offline policy grounding

Use the isolated M3 stack at port 19765. It uses a separate PostgreSQL volume and requires no provider key.

```sh
docker compose -p supportpilot-m3-test -f compose.yml -f compose.m3-test.yml up --build --wait --wait-timeout 90
docker compose -p supportpilot-m3-test -f compose.yml -f compose.m3-test.yml exec -T app /app/.venv/bin/python m3_evaluate.py
```

Open http://127.0.0.1:19765 and ask “How long do I have to request an invoice correction?” The cited result uses the fixture clock. To test paid embeddings later, follow the authorization and migration gates in [M3 evidence](M3_EVIDENCE.md).

## Offline upgrade orchestration

Start the isolated fixture, then seed its synthetic M3 policies and run the M4 acceptance suite.

```sh
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python m4_evaluate.py
```

Open http://127.0.0.1:20765. Ask “Can I move to Enterprise, and what fee applies?”, verify the synthetic `pro-fee` workspace with its code in [the fixture](fixtures/m4/accounts.json), then ask again. Review the cited $90.00 estimate and confirm with the button. Refresh to see the same receipt. Use a fresh isolated test volume for a repeat demonstration because the outstanding simulated request is deduplicated across browser sessions.

See the [November 27 handoff](M4_EVIDENCE.md) for dependency reconciliation, exact local checks, and outstanding acceptance.

For the integrated voice fixture, physical gate and budget, see [M5 evidence](M5_EVIDENCE.md).

Use **Turn diagnostics** to inspect recent redacted timing and Responses usage where present. See [M6 evidence](M6_EVIDENCE.md) for offline recovery verification and the integrated handoff.
