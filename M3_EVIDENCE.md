# M3 offline acceptance evidence

November 26, 2026. Dependent branch `codex/m3-rag-grounding` is based on frozen M2 `d9b88bec451d51cfbf9507fefcf9452bb4a47b48`. The tested implementation commit is `459cba9f882490c921fc71f21416e5b539dd8ea4`. This branch is ready for reconciliation and authorized live validation. M2 physical acceptance and M3 live semantic acceptance remain open.

## Independent review of M2

An independent reviewer compared `d9b88be` with verified main `1aabcf1`, reran 25 backend tests, verified the commit diff and hosted CI, and found no isolation or spending blocker to independent M3 work. [Draft PR #2](https://github.com/KTBarnette/SupportPilot/pull/2) · [M2 CI](https://github.com/KTBarnette/SupportPilot/actions/runs/45907311507)

- M2 readiness only verifies pgvector. A reused volume can appear healthy when migration 003 is absent. M3 readiness checks the session and policy schemas. Apply migrations in order while retaining the volume.
- The reviewer reproduced a same-cookie, different-tab race where a new chat turn cannot stop an older voice answer that already committed its text and is still synthesizing. The same-tab chat flow explicitly stops voice. Canonical history and the budget ledger remained correct. Leave the validated audio pipeline in place and check same-tab behavior at physical acceptance.
- M2's event handler assumed unknown event types were terminal. M3 handles retrieval progress separately and persists citations on canonical messages so both SSE replay and refresh keep them.

## Offline results

| Check | Evidence |
|---|---|
| Fixture integrity | `python3 fixtures/m3/validate_fixtures.py` passed. 12 policy families, 14 revisions, 14 chunks, 22 approved facts, and seven synthetic accounts. |
| PostgreSQL policy suite | Isolated `supportpilot-m3-test` passed four exact pgvector ranking checks and idempotent import. The held-out suite matched all 36 outcomes and recovered every required source group on 21/21 answerable cases. Separate calibration matched all eight outcomes and 5/5 answerable source groups. |
| Grounding | Scoped title, revision and section are persisted with approved text. The database suite checked fee cents and agreement citation, publication after a changed manifest, cancelled leases, and actual offline voice synthesis with an adapter that fails if called. The fault cases covered timeout, incompatible revisions, and an unapproved document. |
| Browser | Chromium on port 19765 passed 12 cases, including the existing ten M1/foundation cases and two M3 cases for citation persistence, effective revision, clarification, and scope denial. The isolated M2 fixture on port 18766 passed all four existing shared-history, replay, cancellation and supersession cases with M3 routing disabled. |
| Build and checks | Docker production export, Ruff, 25 backend tests, ESLint, TypeScript, staged whitespace, and redacted Gitleaks passed. The M3 workflow includes the credential-free isolated suite for a future PR run. |
| Spend | The M3 test container had no OpenAI key and its reservation ledger stayed at zero. The main local stack snapshot stayed at 21 voice and two chat reservations, with $0.268 remaining. |

The lexical fixture adapter uses deterministic vectors and the real pgvector distance operator. These results establish scope, version and grounding behavior in the fixture suite. Live semantic quality still requires the provider canary and holdout. The supplied corpus has one section per document. Ingestion bounds text by bytes and preserves authored section boundaries. Provider token counts remain for the authorized run.

## Reproduce offline

From the project root:

```sh
python3 fixtures/m3/validate_fixtures.py
(cd apps/api && uv run --locked ruff check . && uv run --locked pytest -q)
docker compose -p supportpilot-m3-test -f compose.yml -f compose.m3-test.yml up --build --wait --wait-timeout 90
docker compose -p supportpilot-m3-test -f compose.yml -f compose.m3-test.yml exec -T app /app/.venv/bin/python m3_evaluate.py
(cd apps/web && npm run lint && npm run typecheck)
(cd apps/web && SUPPORTPILOT_BASE_URL=http://127.0.0.1:19765 npm run test:e2e -- foundation.spec.ts voice.spec.ts rag.spec.ts)
SUPPORTPILOT_M2_FIXTURE_PORT=18766 docker compose -p supportpilot-m3-regression -f compose.yml -f compose.m2-test.yml up --build --wait --wait-timeout 90
(cd apps/web && SUPPORTPILOT_M2_FIXTURE_PORT=18766 SUPPORTPILOT_BASE_URL=http://127.0.0.1:18766 npm run test:e2e -- chat.spec.ts)
```

## Reconcile and validate live

1. Complete M2 physical Chrome acceptance on `d9b88be`. After authorized merge, verify remote main and reconcile the stacked M3 branch against that exact main revision. Re-run the offline suite on the resulting head before publishing an M3 candidate.
2. Apply migration 004 to the retained database and verify readiness and the shared reservation balance, including `policy_seed_reservations`. Leave the existing $0.90 app cap in force. Default and isolated test Compose configurations keep paid RAG off.
3. With paid validation authorized, use the deliberate live Compose override, then run the bounded seed command. This is the first paid embedding request and reserves $0.001 only if the approved catalog needs vectors.

```sh
docker compose -f compose.yml -f compose.voice.yml -f compose.rag-live.yml up --build --wait --wait-timeout 90
docker compose -f compose.yml -f compose.voice.yml -f compose.rag-live.yml exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --live
```

4. Run a public invoice-correction question as the canary, then verify dated citations, scoped denial, contract arithmetic under a server-owned synthetic fixture, and absence of unsupported policy claims. Check model access, response timing, charges and reservation delta. Freeze calibrated thresholds before the live holdout. Preserve the existing voice cap. Keep any live evaluation runner behind the same per-turn reservation path.
5. Record live semantic recall and failure dispositions before declaring M3 acceptance. M4 verification, mutation and action workflows remain separate.
