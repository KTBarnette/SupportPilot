# Assessment requirements

Source is the Loopp assessment wording supplied in the project brief. Every row is mandatory. Evidence entries are targets. All rows remain pending until a result and the verified commit are linked.

| ID | Original requirement | Proposed implementation and acceptance | Test and demonstration evidence | Dependency |
|---|---|---|---|---|
| UI-01 | React or Next.js chat experience using SSE or WebSockets | Next.js receives multiple verified SSE chunks before completion | Playwright chat stream, Loom A | M2 |
| UI-02 | Live step status updates | Actual lifecycle events update the UI as work executes | Timed event ordering, Loom A/B/F | M2/M4 |
| UI-03 | Real-time voice toggle and audio waveform feedback | Toggle starts/stops mic input and waveform tracks measured amplitude | Fake media regression and real mic, Loom C | M1/M5 |
| UI-04 | Live transcripts | Partial captions update and resolve to one canonical turn | Event replay and live mic, Loom C/D | M1/M5 |
| UI-05 | Smooth voice interruption handling | Speech stops playback and starts a new turn without stale output or duplicate action | Timing and race tests, Loom D | M1/M5 |
| OBS-01 | Collapsible observability drawer displaying prompt traces, latency metrics, token counts, and estimated cost | Redacted backend trace and clearly labeled measured, estimated, and unavailable data | Trace contract and live smoke, Loom A/B/F | M2/M6 |
| RAG-01 | FastAPI or Node.js backend and vector database containing customer support policies | FastAPI retrieves current synthetic policies from pgvector | Postgres integration and retrieval eval, Loom A | M3 |
| RAG-02 | Confidence thresholds or secondary verification checks | Verify citation, tier, revision, applicability, and consistency before streaming claims | Wrong-tier and contradictory cases, Loom A/E | M3 |
| RAG-03 | Escalation of low-confidence and out-of-scope questions | Emit verified escalation when evidence is insufficient | Negative retrieval cases, Loom E | M3 |
| ORCH-01 | Autonomous reasoning loop using LangGraph, Mastra, or custom state machine and at least three mock tools | Bounded model-selected tools exercise different valid paths | State tests and live execution trace, Loom A/B | M4 |
| ORCH-02 | Verify customer identity, verify subscription tier, verify contract status, retrieve tier-specific documentation or guides, and execute a simulated action | On a verified account derive eligibility and fee, confirm explicitly, return exactly one synthetic receipt | Eligible, blocked, stale, and duplicate cases, Loom B | M3/M4 |
| ORCH-03 | Stream real-time tool execution progress to frontend | Publish start and result or failure as they happen | SSE timing assertions, Loom B/F | M2/M4 |
| RES-01 | Graceful fallback for upstream LLM timeouts and rate limits | Bounded retry, truthful terminal state, preserved session | Timeout and 429 injection, Loom F or linked trace | M6 |
| RES-02 | Simulated tool failure handling | Show failure, preserve session, and produce no false receipt | Controlled fixture failure, Loom F | M4/M6 |
| RES-03 | Seamless session memory across chat and voice | Identity, history, and confirmation survive switch and reconnect | Continuity and isolation cases, Loom C/D | M5 |
| DEL-01 | GitHub repository with complete source and `.env.example` | Clean clone builds with only placeholders and synthetic configuration in source | Clone, build, and scan evidence | M7/M8 |
| DEL-02 | README explaining architecture, chunking decisions, and trade-offs | Document system, chunking, setup, and limits | Independent README run-through | M8 |
| DEL-03 | Publicly accessible working deployment | Clean browser reaches HTTPS demo and its voice and action paths | Public smoke tied to deployed commit | M7 |
| DEL-04 | Five-to-eight-minute Loom with screen and webcam showing chat, voice interruption, multi-step tools, RAG, and guardrails | Recorded public demo plays with intended reviewer access | Review duration, timestamp map, and access | M8 |
| DEL-05 | Submission email with all three links | Verify repository, deployment, and Loom links before authorized send | Reviewer access checks and send record | M8 |

For each verified row append the implementation path, exact test or recording reference, tested commit, environment, outcome, and reviewer.

## M1 voice evidence

| Requirement | Implemented and exercised | Gate evidence still needed |
|---|---|---|
| UI-03 | `apps/web/app/voice.tsx` and `apps/web/public/voice-processor.js` exercised with synthesized browser media by `voice.spec.ts`. | Owner confirmed Chrome microphone and waveform on `3c78bcd`. Demo C remains open. |
| UI-04 | `apps/api/supportpilot/voice.py` handles provider deltas and final item matching. Mocked integration and a live synthetic audio smoke cover partial and final captions. | Owner confirmed live Chrome transcription on `3c78bcd`. Demos C/D remain open. |
| UI-05 | Browser cancels local synthesis on detected speech. Backend cancels pending answers and rejects stale generations. Deterministic Playwright and Pytest cover both paths. | Owner confirmed the requested physical interruption checks with speakers and AirPods on `3c78bcd`. Timing values were not supplied. Demo D remains open. |
| RES-01 | The voice path classifies Responses HTTP failures, timeouts, and incomplete results. Mocked backend and browser tests verify recovery on the same connection and separate synthesis faults. | M6 live failure and resilience evidence. |
| RES-03 | Live synthetic reconnect and owner-reported desktop Chrome recall passed on `3c78bcd`. | Durable cross-modal continuity remains M2/M5 work, demos C/D. |

The [M1 PR evidence](https://github.com/KTBarnette/SupportPilot/pull/1) records the tested revision, validation outcomes, open gates, and financial limits. See the M1 physical acceptance record in TEST_PLAN.md. Release and demonstration evidence remains open.


## M2 candidate evidence

| Requirement | Automated implementation and evidence | Remaining acceptance |
|---|---|---|
| UI-01 | `apps/web/app/chat.tsx`, `apps/api/supportpilot/chat_provider.py` and `conversation.py` render actual SSE deltas. `chat.spec.ts` verifies partial rendering, refresh during a stream, replay and durable completion. | Demo A and release evidence. |
| UI-02 | `conversation.py` emits started, delta, cancellation, failure and completion events. `chat.spec.ts` verifies visible processing updates and cancellation. | Tool-level progress remains M4. |
| RES-03 | `session_store.py` and migration 003 share one PostgreSQL history across both paths. `chat.spec.ts` checks both recall directions with synthetic audio and provider fixtures, refresh, and session isolation. | Physical desktop Chrome switching and later identity, confirmation and demo evidence. |

The M2 draft PR records the exact candidate, live smoke, CI, and remaining manual gate.


## M3 candidate evidence

| ID | Implementation and deterministic evidence | Open acceptance |
|---|---|---|
| RAG-01 | Migration 004 and `apps/api/supportpilot/rag` ingest fixture policies, select effective revisions, filter by verified tier, and rank with real exact pgvector cosine distance. Four ordered ranking checks and 21/21 answerable source-group hits passed in `m3_evaluate.py`. | Live embedding entitlement and semantic holdout, demo A. |
| RAG-02 | Approved fact and evidence checks, account predicates, exact contract arithmetic, and manifest/lease revalidation protect publication. The isolated browser verifies a cited effective revision after refresh. | Authorized live quality assessment and demo A/E. |
| RAG-03 | All 36 held-out fixtures matched their expected route and claims. The suite covers conflicting, missing, unapproved, ambiguous, and out-of-scope evidence along with account denial and timeout. | Authorized live negative checks and demo E. |

See [M3 evidence](M3_EVIDENCE.md) for the exact baseline, commands, and reconciliation gates.

## M4 candidate evidence

| ID | Offline verification | Remaining acceptance |
|---|---|---|
| ORCH-01 | `tools/executor.py` dispatches an allowlisted next step under a shared deadline and attempt ceiling. M4-01/02, 13 and 21–24 cover alternate legal orders, illegal proposals, timeout, retry, and cancellation. | Provider-directed selection and live execution trace. |
| ORCH-02 | Migration 005, `tools/store.py`, the M3 verifier and the chat/voice turn entry points cover identity, contract evidence, eligibility, $90.00, explicit approval and a single durable simulated receipt. M4-01–20 and 25–30 and `tools.spec.ts` exercise the gates. | Physical Chrome shared-mode confirmation and flagship demo B. |
| ORCH-03 / UI-02 | The existing SSE journal emits actual dispatch, retry, result and failure. M4-21 and 26 validate order and replay. `tools.spec.ts` observes an active step and confirmation control. | Live progress recording in demos B/F. |
| RES-02 | M4-21–27 cover transient failure, timeout, retry exhaustion, dead turns, database rollback, and restored durable state. | Authorized live resilience validation and demo F. |

See the [M4 evidence and handoff](M4_EVIDENCE.md) for tested revisions, reproduction, and dependency reconciliation.

## M5 candidate evidence

| ID | Offline evidence | Remaining acceptance |
|---|---|---|
| UI-03 / UI-04 | Real Chromium AudioWorklet synthetic input and real app socket with deterministic partial/final transcription. Existing microphone denial, waveform and recovery checks run. | Physical desktop Chrome input, permission, routing and caption behavior. |
| UI-05 | In-flight retrieval, tool and synthesis races plus actual browser render-stop acknowledgement, duplicate suppression and cross-tab regressions. | Audibility and timing on built-in speakers and AirPods. |
| RES-03 / ORCH-02 / ORCH-03 | The shared agent processes both modalities. The integrated $90.00 scenario preserves evidence, progress, pending action and one receipt across the switch. Bidirectional memory passed in the PostgreSQL fixture. | Integrated physical walkthrough and separately authorized live provider selection. |
| OBS-01 | Scoped stage timing with explicit unavailable values and distinct backend and browser clocks. | Expanded prompt/usage evidence and live timing. |

See [M5 evidence and the consolidated physical procedure](M5_EVIDENCE.md).

## M6 candidate evidence

| ID | Offline evidence | Remaining acceptance |
|---|---|---|
| OBS-01 | Session-scoped diagnostic profile, safe tool traces, timing by source, reported token counts and separately estimated text cost. API and Chromium fixtures validate redaction, retention and unavailable states. | Verify live usage fields and an audible stop alongside measured render timing. |
| RES-01 | HTTPX fixtures classify 429 and quota. PostgreSQL tests cover timeout, server-enforced cooldown, one explicit idempotent retry, failed-draft cleanup and cross-session denial. | Authorized live canary and separate independent security review. |
| RES-02 | The M4 deterministic evaluator and M6 hosted workflow retain tool timeout, retry, cancellation and rollback coverage. | Demonstration evidence for the resilience walkthrough. |

See [M6 evidence](M6_EVIDENCE.md) and the [integrated physical checklist](M5_EVIDENCE.md#integrated-november-27-acceptance-session).

## Release compliance audit

The [release crosswalk](RELEASE_COMPLIANCE.md) records implementation, automated evidence, limitations, pending gates and demonstration steps for every mandatory requirement.
