# Live planner engineering closure

Base candidate `bbf468cb1d5b3d9bf812bde03f4df318ec254ae5`. Local engineering verification is offline. The historical live traces and their original databases are retained separately.

## What failed

The agreement-first turn `a6e9a5a2-f8f8-4e0d-b543-dd409846c3e0` took 1,234 ms of agent time and the subscription-first turn `f4bac557-4e59-473b-adfa-b849c016ce92` took 1,952 ms. Each consumed one planner reservation and produced `planner_stopped`, no accepted tool choice, quote, or receipt. That disposition only follows a parsed `stop_review` function call. Entitlement, HTTP rejection, malformed output, and timeout have different paths. The provider's reasoning and raw response were intentionally not recorded.

The server already held a verified, eligible owner. The first request sent a normalized focus and empty `completed_checks` list. It offered a mandatory identity recheck alongside `stop_review`, and the prompt directed the model to stop for insufficient evidence without explaining that pending evidence was expected. This gave the model discretion to terminate before a prerequisite check. Both stops are consistent with that prompt and control-flow ambiguity. The private rationale for either decision is unknown. The strict function schema and required tool choice worked at the wire boundary, and there is no evidence of a provider outage or an unsupported API.

## Correction and telemetry

The server executes singleton legal steps, including the mandatory identity recheck and quote preparation. The provider chooses between the subscription and agreement reads and between the two eligible policy topics. Both choices affect execution order. The prompt identifies the authorized workflow and distinguishes pending checks from evidence failures. The tool schema offers only currently legal evidence choices. The server still escalates when identity, agreement, evidence, generation, policy, or budget checks fail. Unexpected provider functions are rejected with no fallback tool. The existing 15-second turn, three-second selection, attempt, lease, scope and confirmation rules still apply. A full quote executes six tool steps and uses two provider selections.

The old planner parsed its decision before extracting usage, so handled stop and shape failures discarded counts even if reported. Usage is now extracted independently of the decision and the planner marks each attempted selection's telemetry as unavailable when it received none. The old voice path used Responses generation counts only when a provider generated the reply. It ignored transcription completion usage, and local policy replies and eSpeak do not generate model token counts. The Realtime adapter now records provider-reported duration or token counts when present. The embeddings adapter now retains reported prompt tokens for live lookup and live seed. A seed reports aggregate request usage to the operator's terminal because it has no chat turn. The diagnostics drawer shows reported measurements and rate-based estimates separately. It has no access to provider invoices, and an omitted, interrupted or unpriced response can still lack usage or a cost estimate.

The wire contract was checked against the public Responses function-calling, Realtime completion and embeddings references using HTTPX 0.29.0 and websockets 16.1.1 from the lockfile. The estimation rates are the published uncached Responses prices and standard embedding and transcription prices at the time of review. [Function calling](https://developers.openai.com/api/docs/guides/function-calling) · [Realtime completion usage](https://developers.openai.com/api/reference/resources/realtime/server-events#conversation.item.input_audio_transcription.completed) · [Embedding usage](https://developers.openai.com/api/reference/resources/embeddings/methods/create) · [Luna pricing](https://developers.openai.com/api/docs/models/gpt-6-luna) · [Transcription pricing](https://developers.openai.com/api/docs/models/gpt-live-transcribe) · [Embedding pricing](https://developers.openai.com/api/docs/models/text-embedding-3-small)

## Bounded live retest — review before running

Use a fresh local Compose project and the reviewed branch commit. Keep the original live database and offline app. The two quotes below require **two reservations each**, for a four-mill project cap. The suite has 10 planner mills available. If both quotes complete, the suite advances from 100 to 104 of 110 mills. The remaining six mills stay unallocated to this retest. A stopped or invalid selection still consumes its reservation. Run each prompt once. Stop if a case fails, preserve the evidence and seek review before another paid attempt.

After explicit authorization, create a temporary Compose overlay and set the absolute path to the existing approved, owner-readable key file without copying or printing its contents:

```sh
export PLANNER_RETEST_KEY_FILE=/absolute/path/to/the/approved/ignored/.env
planner_overlay="$(mktemp)"
cat > "$planner_overlay" <<'YAML'
services:
  app:
    env_file:
      - ${PLANNER_RETEST_KEY_FILE:?Set the path to the approved key file}
    environment:
      SUPPORTPILOT_ALLOW_PAID: "1"
      SUPPORTPILOT_RESERVATION_LIMIT_MILLS: "4"
      SUPPORTPILOT_LIVE_CHAT: "0"
      SUPPORTPILOT_LIVE_VOICE: "0"
      SUPPORTPILOT_RAG_MODE: offline
      SUPPORTPILOT_TOOLS: provider
YAML
planner_compose() {
  docker compose --env-file /dev/null -p supportpilot-live-planner-closure-retest \
    -f compose.yml -f "$planner_overlay" "$@"
}
planner_compose up --build --wait --wait-timeout 90
planner_compose exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --input /app/fixtures/m3
curl --fail http://127.0.0.1:8765/api/ready
planner_compose exec -T db psql -X -qAt -v ON_ERROR_STOP=1 \
  -U supportpilot_local -d supportpilot \
  -c 'SELECT reservations,chat_reservations,policy_seed_reservations FROM m1_voice_budget WHERE singleton;'
```

Expected starting ledger is `0|0|0`. Use a fresh Chrome profile at port 8765 and verify the synthetic `pro-fee` workspace using the committed fixture.

1. Send “What fee applies if I upgrade to Enterprise?” once. Look for live tool progress, provider selection of agreement before subscription, both policy checks, a $90.00 estimate with three citations, and zero receipts. Capture usage or explicit unavailability, duration, and the two-mill ledger delta. Select **Cancel quote**.
2. Send “Can I upgrade my plan to Enterprise?” once. Verify subscription before agreement, both policy checks, the same quote and citations, and zero receipts before approval. Save diagnostics and reconcile the ledger to `0|4|0` if both cases completed. If explicit confirmation is included in the authorized retest, use **Confirm simulated request** once and verify one receipt after refresh. Confirmation makes no provider call.

Save sanitized trace and browser evidence against the exact SHA. Use `planner_compose stop` when finished to keep the database, logs, and receipt evidence.

## Offline validation and release status

The Mac Studio run used CPython 3.13.13, Playwright 1.65.1 with its pinned Chromium build, and Docker Desktop. The app image used the committed Node 26.13.1 base. Host lint and typecheck used Node 26.0.0. No paid requests were made.

| Check | Result |
|---|---|
| Backend lint and tests | Ruff passed. 62 pytest cases passed, including rejected premature stops, unavailable usage, embedding counts and transcription completion deduplication. |
| Chromium | 25 total passed across the base run and isolated M2–M7 fixtures. The 13 fixture-gated skips in the base run were exercised in those isolated profiles. |
| Milestone evaluators | M3 fixture validation, exact vector ranking and 36 held-out cases passed. M4 readiness, 30 historical cases and both mocked provider orders passed, including confirmation, rejection and the budget cap. M5 voice races, M6 diagnostics and recovery, and M7 HTTPS, restart, concurrent budget and checksum readiness passed. |
| Frontend and images | ESLint, TypeScript checks and the containerized Next.js build passed. Both native images built. |

The existing offline instance retained port 20765. The M4 test profile used an isolated local port adapter on 30765. The M7 recovery script used a local project-name override so its checksum test was confined to the disposable test database. Logs are in the worktree's ignored `artifacts/planner-closure/`.

The branch is ready for engineering review and a separately authorized live retest. Deployment readiness remains open until the two live planner cases and corrected telemetry are observed, and the independent final image review and authorized hosted HTTPS acceptance are complete.
