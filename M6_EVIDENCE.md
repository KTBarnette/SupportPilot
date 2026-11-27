# M6 offline verification and November 27 handoff

M6 is stacked on M5 `b3e1ede`, whose five hosted jobs passed. The implementation commit is `4b01721` on `codex/m6-observability-resilience`. The original M2 `d9b88be`, M3 `2096dd8`, and M4 `c9ace6d` refs and evidence are preserved. M2 PR #2 stays draft. M1 remains merged at `1aabcf1`. [M5 candidate CI](https://github.com/KTBarnette/SupportPilot/actions/runs/45917362012)

## Observability

The session-scoped **Turn diagnostics** drawer reads up to eight recent turns while they remain in the 256-event journal. The response is built from an allowlist. It contains the prompt profile/version, context message count, event offsets, measured stage durations, redacted tool names and attempt counts, outcome codes, and model usage where reported. It excludes raw prompts, customer text, private tool inputs or results, cookies, secrets and quote or receipt payloads. Measurements retain their server-monotonic or browser-reported source. The browser timing still measures rendering rather than hardware audibility. Missing values display as unavailable.

The Responses adapters collect the standard input and output counts when the provider reports them. The text-generation estimate uses the uncached rates of $0.05 per million input and $0.40 per million output tokens for `gpt-5-nano`. Cached input is conservatively priced at the full input rate. This estimate covers text generation only. The application reservation ledger remains separate. Offline provider fixtures supply labeled test values and were not live reports. The implementation uses the Responses REST/SSE interface with locked HTTPX 0.29.0. [Responses stream schema](https://developers.openai.com/api/reference/resources/responses/streaming-events#response.completed) · [Official pricing](https://developers.openai.com/api/docs/pricing)

## Recovery and security

- An upstream timeout, eligible rate limit, transient transport or interrupted stream can offer one customer-initiated chat retry. The backend rechecks the active session, latest failed turn and cooldown under the same transaction lock as admission. It charges a normal chat reservation for the explicit retry, presents a stable ID for lost acknowledgements, and reuses the existing history entry. Quota and access failures do not offer a retry. No autonomous repeat occurs.
- Voice failures use the same user-facing classification and preserve the conversation. A subsequent utterance starts a new generation with the validated audio path. Grounded or tool-driven action still requires the existing explicit confirmation transaction. The M4 fixture verifies tool retry exhaustion and rollback.
- The diagnostics route requires the current session, denies foreign origins, returns no-cache and browser security headers, and scopes all database reads to the authenticated cookie. The drawer clears after session expiry. Existing quotation, confirmation and receipt controls remain in force.

## Deterministic verification

| Check | Evidence |
|---|---|
| Backend | Ruff and 30 pytest tests. HTTPX mock Responses tests cover stream usage, 429 vs quota classification and no automatic replay. |
| Integration | `m6_evaluate.py` uses PostgreSQL, the real API, and a deterministic provider adapter. It checks 401/403, empty foreign trace, absence of prompt/cookie/adapter marker, eight-turn retention, security headers, usage present/absent, 429 cooldown, timeout recovery, duplicate retry admission, quota rejection and retry exhaustion. The disposable ledger increments once per mock provider attempt and makes no external service calls. |
| Browser | `observability.spec.ts` verifies an available retry, one retained input, successful reply, redacted prompt metadata, measured latency and a numerically correct estimated cost. Refresh preserves the trace within journal retention. |
| Prior gates | Hosted workflow runs the M1–M5 regression suite, M3 deterministic evaluation, all 30 M4 scenarios, real PostgreSQL readiness, the M5 integrated voice fixture and existing AudioWorklet interruption cases. |
| Security and dependencies | Redacted Gitleaks and locked dependency audits run locally and in hosted CI. The application remains loopback-only for this work. The fixture starts without an OpenAI key. |

```sh
docker compose --env-file /dev/null -p supportpilot-m6-test -f compose.yml -f compose.m6-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-m6-test -f compose.yml -f compose.m6-test.yml exec -T app /app/.venv/bin/python m6_evaluate.py
(cd apps/web && SUPPORTPILOT_BASE_URL=http://127.0.0.1:22765 npm run test:e2e -- observability.spec.ts)
```

Use a fresh disposable M6 project so prior mock reservations do not affect the counts. [Private M6 workflow](https://github.com/KTBarnette/SupportPilot/actions/workflows/ci.yml?query=branch%3Acodex%2Fm6-observability-resilience)

## November 27 sequence and open gates

1. Follow the single [M5 integrated physical checklist](M5_EVIDENCE.md#integrated-november-27-acceptance-session). Start on the exact preserved M2 commit for its pending checks. After separate merge authorization and the M2 gate, reconcile M3 through M5 in order. Exercise the flagship once on the reconciled integrated profile and record both output devices, permissions, waveform and partials, audible barge-in, shared receipt and refresh.
2. In the same browser on the integrated candidate, open **Turn diagnostics** after the contract reply and barge-in. Compare the event and measured render stop with the audible result. Validate that a new browser profile has no prior traces. Use the M6 offline fixture to demonstrate 429, timeout and tool failure recovery. Verify actual provider usage only on an authorized canary where the provider reports it.
3. Separately verify M3 live semantic grounding and the still-open M4 provider-directed planning gate. Natural voice comparison remains optional and requires separate authorization and fidelity checks. Preserve originals and create a replacement M6 candidate from the accepted M5 lineage. Apply `4b01721` and this evidence if absent, then rerun hosted and affected manual checks. An independent security review remains a release gate.
4. No paid provider calls took place during M5 or M6. The retained allowance remains **$0.268**. The physical planning reservation is **$0.095** for up to three voice connections, four paid chat turns and one live policy seed. The optional two-sample Realtime synthesis comparison is estimated separately at **$0.03** and the app has no reservation path for it. Use the provider only with explicit authorization and record the actual ledger delta.

No milestone was merged or deployed during M5/M6. Physical, live provider and independent security acceptance gates remain open.
