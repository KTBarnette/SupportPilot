# SupportPilot offline M4 handoff · November 27, 2026

## Status and revisions

| Milestone | Revision and state |
|---|---|
| M1 | Closed and present on verified remote main `1aabcf1`. Its prior physical evidence is in [TEST_PLAN.md](TEST_PLAN.md#m1-physical-acceptance-record). |
| M2 | Original reviewed `d9b88be` preserved. PR #2 remains draft. Physical acceptance remains open. |
| M3 | Original offline evidence head `2096dd8` preserved locally. M3's live semantic gate remains open. |
| Reconciliation | `codex/m3-m4-reconciliation` carries `7459f52` (schema readiness), `0f2eba2` (cross-tab playback), and `1fa2996` (two-tab regression). |
| M4 | `codex/m4-tool-orchestration`, feature commit `ad7c7f4`; `9c3c354` adds an AudioWorklet rendering regression. Offline acceptance is the scope of this handoff. |

PR #2 is [draft at d9b88be](https://github.com/KTBarnette/SupportPilot/pull/2). M4 was pushed to the existing private origin for CI. The repository remains private, with no branch merges or deployments.

## M2 risk dispositions

- **Readiness on retained volumes.** The readiness endpoint checks the required tables in the current schema. A PostgreSQL regression applies the migrations in order and verifies liveness stays healthy, readiness is 503 before the required schema exists, and a pre-existing reservation survives. Reapplying additive migrations keeps the retained volume. The M4 candidate additionally requires migration 005.
- **Cross-tab stale playback.** The voice connection uses the latest durable `started` event as playback authority, separately from whether the answer text has committed. A guarded final delivery prevents late WAV emission after newer admission. A scoped watcher sends a supersession signal for already queued playback. The browser stops the matching worklet generation and discards late duplicates and decoded audio. The validated capture, transcription, audio synthesis and echo handling paths remain in use. Backend and Chromium regressions exercise both held synthesis and queued playback, and preserve one durable assistant message and the newer chat reply. The rendering regression observes the worklet acknowledge stopping and confirms a duplicate frame cannot restart it. Physical speakers and AirPods retest remains open.

## Offline evidence

| Check | Result |
|---|---|
| Backend | `uv run --locked ruff check .` and `uv run --locked pytest -q` in `apps/api`. 27 tests passed, including the two new playback regressions. |
| Fresh and retained schema | `readiness_regression.py` on real PostgreSQL in the disposable Compose stack. Missing required schema returned 503, liveness remained 200, complete schema returned 200, and the synthetic pre-existing reservation survived. |
| M1–M3 browser regression | Foundation, voice and RAG specs, plus the isolated M2 chat suite. Covers echo rejection, genuine interruption, device and track recovery, streaming, session isolation, citations, and bidirectional chat/voice recall. |
| M3 policy evaluation | Four exact pgvector rank checks and idempotent seed. All 36 held-out and eight calibration cases passed. Required sources appeared in the top four for 21/21 answerable held-out cases. Offline voice publication, stale manifest and cancelled lease checks passed. |
| M4 acceptance | `m4_evaluate.py` executed all 30 scenario IDs in `fixtures/m4/acceptance.json` using PostgreSQL, M3 pgvector, ASGI requests, an injected clock and deterministic faults. The suite covers authorized and denied reads, both legal planner orders, $90.00/waived/rounding, policy conflicts, explicit confirmation, replay, concurrency, stale terms, retry and deadlines, cancellation, journal recovery, and voice-originated approval with chat receipt recall. Voice uses final transcript injection and real local eSpeak. |
| M4 browser | `tools.spec.ts` verified visible tool activity, cited $90.00 quote after verification, no mutation after “Yes.”, explicit button confirmation, exactly one receipt after refresh, and receipt lookup. A separate container restart check observed the same stored receipt and the same response on replay after restarting the app service. |
| Security and dependencies | Strict origin, session and explicit decision checks, scoped replay, unauthorized/duplicate acceptance and transaction rollback exercised by M4 tests. Redacted Gitleaks staged and history scans passed. Root `.env` is ignored and untracked. `npm audit --audit-level=high` reported zero vulnerabilities and pinned `pip-audit` found no known vulnerabilities. No dependency changes. |

All provider-side effects in default M4 verification are disabled. The isolated M4 ledger reported zero reservations. The retained app ledger reads 21 voice, 2 chat and 0 policy seed reservations, leaving **$0.268 of $0.90**. Paid provider spend for this work was **$0.00**.

## Reproduce offline

Use a fresh disposable M4 database. Install frontend dependencies and Chromium with `npm ci` and `npx playwright install chromium` from `apps/web` if they are absent. An outstanding request created by the browser demonstration deliberately survives browser and worker restarts and blocks another request for the same synthetic workspace. To repeat, remove the volume for the named **test project only** or use a fresh test project and port. Preserve the retained development database.

```sh
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python readiness_regression.py
docker compose --env-file /dev/null -p supportpilot-m4-test -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python m4_evaluate.py
(cd apps/web && SUPPORTPILOT_BASE_URL=http://127.0.0.1:20765 npm run test:e2e -- tools.spec.ts)
```

Use the checked-in Compose M2 and M3 configurations for the preceding regression gates. The readiness and M4 evaluator run before the M4 browser test. Future CI runs execute the same order. All five hosted jobs passed in [the private candidate run](https://github.com/KTBarnette/SupportPilot/actions/runs/45915312994) on `ad7c7f4`. The later browser-only test addition and evidence commit also trigger the [branch workflow](https://github.com/KTBarnette/SupportPilot/actions/workflows/ci.yml?query=branch%3Acodex%2Fm4-tool-orchestration).

## November 27 sequence

1. Confirm the exact target before physical testing. Use the preserved M2 candidate to record the [M2 Chrome gate](TEST_PLAN.md#m2-physical-desktop-chrome-retest), including text-to-voice recall of amber, voice-to-text recall of cobalt, refresh, and cancellation. Record the actual Chrome/macOS versions and results. Only merge under an applicable authorization after its gate passes.
2. Fetch current `origin/main` after a separately authorized M2 merge, verify its tree against the accepted M2 implementation, and create a new reconciliation branch from that verified main. Use `git cherry` or `git range-diff` to identify already-present patches. Apply the M3 feature/evidence commits `459cba9` and `2096dd8` if absent. Apply the readiness and voice fixes plus their two-tab regression in the order above if absent. Also apply the browser worklet regression `9c3c354` before the physical audio retest if it has not landed. Resolve conflicts at the shared session and readiness paths. Keep the old review refs for comparison. Apply ordered SQL migrations to a retained test volume without dropping it, then rerun all affected offline evidence.
3. On the reconciled M3 candidate, retest same-tab voice on speakers and AirPods. In two same-profile tabs, let a voice answer start speaking in tab A, then send a chat message in tab B. Verify prompt audible stop in A, one retained answer in shared history and a clean response in B. Repeat on both outputs. Check different browser profiles remain independent. Use the M3 [bounded live canary](M3_EVIDENCE.md) only after live spending is authorized. Record live semantic quality and new reservation delta before M3 acceptance.
4. After accepted M3 is on verified main through an authorized merge, create the replacement M4 candidate from that exact revision. Cherry-pick `ad7c7f4` and the M4 evidence follow-ups, omitting patches already present. Reapply migration 005 to a retained test volume, rerun all 30 cases and the prior regressions, and run hosted CI on the new candidate. Recheck any cited evidence against the new revision.
5. The current planner is deterministic. Provider-directed selection and its execution trace are still required by ORCH-01. Before enabling a provider adapter, verify the locked client contract, keep the same tool allowlist and timeout/attempt budget, reserve under the existing cap, and run only an authorized bounded proof. The flagship browser walkthrough asks the Enterprise question, uses the `pro-fee` fixture through the verification form, reviews the cited $90.00 estimate, confirms once and verifies the same receipt after refresh. For the physical gate, initiate the inquiry through desktop Chrome voice, confirm using the same tab's control, then ask for the receipt in chat. No subscription update or charge is part of the demonstration.
