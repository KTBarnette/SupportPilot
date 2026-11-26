# Test plan

| Layer | Acceptance evidence |
|---|---|
| Unit | State transitions, argument rejection, fee rules, expiry, idempotency, cancellation, redaction, and cost math. |
| Integration | Real pgvector seed and migration, allowed-tier retrieval, replay ordering, concurrent duplicate confirms, and rollback and restart behavior. |
| Retrieval eval | At least 20 labeled synthetic prompts. Target expected-source recall@4 of at least 90% on answerable prompts, zero unsupported contract claims, and correct escalation on all negatives. |
| Orchestration | Eligible and blocked upgrade, different valid tool paths, confirmation required, one receipt under replay and interruption. |
| Browser regression | Playwright tests streaming, actual progress, citations, the drawer, failures, voice UI with fake media, reconnect, and two isolated sessions. |
| Live voice | Physical desktop Chrome check with headset and speakers and a Safari compatibility check. Record waveform, partials, permission, reconnect, and five consecutive clean interruptions with proposed detection-to-stop target of 300 ms. Track audible stop independently where measurable. |
| Failure and security | Timeout, 429, tool timeout, injected tool failure, conflicting evidence, invalid arguments, cross-session reads and writes, expired session, quota, and secret or trace exposure. |
| Public smoke | Fresh browser on authorized HTTPS deploy. Check URL, readiness, chat streaming, voice, interruption, synthetic receipt, and reviewer links. Record tested commit and environment. |

Default CI uses no AI credentials and reports deterministic results. Record manual and live validation independently with revision, command or procedure, date, environment, result, and evidence reference.
