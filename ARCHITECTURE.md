# Architecture

```mermaid
flowchart LR
    UI["Static Next.js UI"]
    API["FastAPI turn and session service"]
    Agent["Bounded Python agent"]
    DB[("PostgreSQL and pgvector")]
    Text["Responses and Embeddings"]
    Voice["Realtime transcription"]
    UI <-->|"Same-origin HTTP, SSE, and voice WebSocket"| API
    API --> Agent
    API <-->|"Backend WebSocket"| Voice
    Agent --> DB
    Agent --> Text
```

Build one static Next.js frontend and one FastAPI app, with a single public origin and a private database. Use `apps/web`, `apps/api`, `migrations`, `fixtures`, and `apps/web/tests/e2e`. Compose supports local development. Railway is the hosting candidate pending approval and a real HTTPS/SSE/WebSocket smoke. Keep deployment manual and record the deployed commit.

## Session and streaming contracts

Use `POST /api/sessions`, `POST /api/turns`, `GET /api/events` with a replay cursor, `WS /api/voice`, and `POST /api/confirmations/{id}/accept`. Scope each operation to the opaque session cookie. Persist sessions, turns and messages, account fixtures, policies and chunks, pending confirmations, receipts, and a bounded event journal. Enforce a turn lease and generation to reject stale work and expire abandoned turns after restart.

Event envelope contains schema version, sequence, event ID, turn ID, correlation ID, timestamp, modality, type, and bounded payload. Cover retrieval, tool start/result/failure, verification, confirmation, action, answer chunks, interruption, escalation, and terminal states. The drawer exposes redacted prompt metadata, measured latency, reported token counts, and estimated costs. Record unavailable values explicitly.

## Tools and execution states

| Tool | Scope |
|---|---|
| `verify_identity(account_alias, demo_code)` | Establish synthetic identity in the session. Redact the demo code. |
| `get_subscription()` | Retrieve the verified account tier. |
| `get_contract()` | Read structured contract status, fee rule, and version. |
| `retrieve_policy(query, topic)` | Apply server-derived tier and revision filters. Return policy sections and IDs. |
| `prepare_upgrade(target_tier)` | Check eligibility and create a bounded, versioned pending request. |
| `create_upgrade_request(confirmation_id)` | Server-only command invoked by explicit confirmation. Return one synthetic receipt. |

The model selects from allowlisted operations that are legal in the current state. Proposed state progression is received → running → awaiting confirmation, complete, escalated, failed, or cancelled. Recheck ownership, expiry, evidence versions, and eligibility at confirmation. Use a single transaction for consumption and receipt insertion with idempotency and uniqueness. A transient read can retry once inside the shared turn deadline. Initial ceilings are six tool calls, 15 seconds per turn, and three seconds per read. Reject invalid arguments and late generations.

## Grounding and chunking

Start with roughly 12 synthetic policies. Split at headings and paragraph boundaries, target 150–350 tokens, keep rules and exceptions together, and begin with zero overlap. Store revision, tier, effective dates, topic, and citation metadata. Use exact cosine retrieval for the small corpus after tier and effective revision filtering. Start with top four. Verify factual claims against applicable evidence and calculate contract outcomes deterministically. Conflicting, missing, and out-of-scope evidence leads to escalation.

## Voice and security

Primary route sends browser PCM frames through the app to the realtime transcription provider. Client-side voice activity detection commits input and stops local playback immediately on new speech. Use partial captions for UI and one accepted final item per generation for canonical turns. Browser speech synthesis speaks approved answer units. On reconnect load the shared state and create a new audio connection. An interrupted playback never reverses a committed synthetic action. Evaluate native WebRTC with server sideband if the primary feasibility gate misses.

Keep upstream credentials server-side. Bound payload size, counts, time, active audio connections, and spend. Require same-origin session mutations, session ownership for queries, minimal logs, and private database networking. Treat user text and retrieved excerpts as untrusted data.

See [realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription), [server-side controls](https://developers.openai.com/api/docs/guides/realtime-server-controls), and [Railway limits](https://docs.railway.com/networking/public-networking/specs-and-limits). Confirm the locked SDK and authorized model availability before live integration.
