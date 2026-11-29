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

A static Next.js frontend and FastAPI share one public origin. The current host is OCI ARM64 in Chicago. Cloudflare Access and an outbound HTTP/2 tunnel reach NGINX, which forwards same-origin API and WebSocket traffic to FastAPI. PostgreSQL is on a private Compose network. The running origin validates Access JWTs for HTTP; the connector protects public WebSocket upgrades. The proposed source adds the same JWT validation before the app accepts a WebSocket. [Hosted evidence](GATE1_RESULTS.md) · [Artifact and release audit](FINAL_RELEASE_AUDIT.md)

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

Primary route sends browser PCM frames through the app to the realtime transcription provider. Client-side voice activity detection commits input and stops local playback immediately on new speech. Use partial captions for UI and one accepted final item per generation for canonical turns. Browser Web Audio plays approved answer units synthesized locally. On reconnect load the shared state and create a new audio connection. An interrupted playback never reverses a committed synthetic action. Evaluate native WebRTC with server sideband if the primary feasibility gate misses.

Keep upstream credentials server-side. Bound payload size, counts, time, active audio connections, and spend. Require same-origin session mutations, session ownership for queries, minimal logs, and private database networking. Treat user text and retrieved excerpts as untrusted data.

The app uses the Responses API through HTTPX and connects to Realtime transcription through websockets. It reserves 1 mill per live chat or provider planner selection and 30 mills per voice connection in a shared PostgreSQL ledger. Confined provider access, operator-only windows and a cumulative ceiling bound admission. Provider-reported usage and invoice totals are tracked separately. [Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription) · [Hosted operator plan](FINAL_RELEASE_AUDIT.md)

### M1 implementation

The local Chrome experiment sends mono 24 kHz PCM16 captured in an AudioWorklet. Client-side voice activity detection streams bounded speech audio and commits an utterance after silence. FastAPI uses `gpt-live-transcribe` for Realtime caption deltas and matches the final transcript to the committed item ID. It sends bounded recent history to `gpt-5-nano` through Responses with `store: false` and no tools. FastAPI renders replies offline with Debian bookworm's eSpeak NG 1.51+dfsg-10+deb12u2 and sends the bounded WAV to Chrome over the existing socket. The voice sounds more synthetic than macOS system voices. It adds zero provider calls and exposes the exact audio reference to the browser. A new speech generation cancels local playback and any pending server answer.

The AudioWorklet plays the WAV and compares the microphone with recent rendered samples over a 240 ms delay range before voice detection. It subtracts a high-confidence scaled match from the input and keeps listening for independent speech during playback. Idle onset needs 60 ms above 0.018 RMS. Overlapping playback and its echo tail need 120 ms above 0.025 residual RMS. The capture requests browser echo cancellation and noise suppression with automatic gain control disabled to reduce amplification of residual playback. The additional filter estimates one delayed echo path and needs physical validation under real room, volume and device conditions.

The former browser SpeechSynthesis route exposed no output PCM to this client. Chrome on macOS delegates it to platform speech synthesis. The media capture specification leaves the exact cancellation of `echoCancellation: true` to the user agent. The API settings alone therefore cannot establish that the user's speakers had adequate cancellation. See the [Media Capture specification](https://www.w3.org/TR/mediacapture-streams/#def-constraint-echoCancellation), [Chromium macOS speech backend](https://chromium.googlesource.com/chromium/src/+/HEAD/content/browser/speech/tts_mac.mm), and [Debian eSpeak NG](https://packages.debian.org/bookworm/espeak-ng). A WebRTC-based capture and playout path with a native echo reference remains an alternative if physical feasibility falls short.

Voice diagnostics expose only a bounded local event timeline and selected negotiated track settings. They distinguish accepted microphone onset, a stop request, confirmed silence in an AudioWorklet render quantum, transcript commit, and model request attempt. Render timing excludes device buffering and the acoustic path. No voice audio, transcripts, or hardware IDs enter this diagnostic timeline.

An opaque HttpOnly cookie identifies bounded process-local history for the voice reconnect test. PostgreSQL persists the global experiment reservations. The M2–M5 design still covers durable session and turn state, grounded answers, and cross-modal continuity.

The wire contracts come from the [Realtime transcription guide](https://developers.openai.com/api/docs/guides/realtime-transcription) and [Responses create reference](https://developers.openai.com/api/reference/resources/responses/methods/create), checked November 26, 2026. The lock pins websockets 16.1.1 and HTTPX 0.29.0. Pricing checked against the [transcription model](https://developers.openai.com/api/docs/models/gpt-live-transcribe) and [answer model](https://developers.openai.com/api/docs/models/gpt-5-nano) pages is $0.017 per minute of audio and $0.05/$0.40 per million input/output text tokens. Reserving $0.03 covers 75 seconds at the audio rate, six requests budgeted at 6,000 input and 96 output tokens each, and additional headroom. This is an application estimate. Provider-billed spend requires separate usage evidence.


### M2 streaming and shared persistence

The opaque `supportpilot_session` cookie authorizes one PostgreSQL session. Chat and voice use the same `support_messages` history and acquire a durable turn lease in `support_turns`. Transactional session locking serializes supersession, cancellation, and completed-message writes. A chat stream writes bounded draft deltas to the journal while only completed assistant replies enter conversation history. Voice continues through the existing transcription and local playback stack. A cancelled or expired lease cannot write a late answer. The same mechanism handles a browser switching modality or reconnecting mid-turn.

`POST /api/turns` reuses a caller UUID on retry. `GET /api/events` emits versioned SSE events with a per-session sequence. It replays from `Last-Event-ID` and requests a fresh snapshot when the 256-event journal no longer covers a cursor. Journal observation is independent of the provider worker. The browser uses one conversation display for both modalities.

Chat consumes documented `response.output_text.delta` events from OpenAI Responses using the locked HTTPX 0.29.0 public streaming API and treats `response.completed` as the terminal success event. The chat request uses a separate prompt and 384-token maximum. Voice keeps its 96-token bound and short-response instruction. Both use the same model, six-message context, app reservation ledger, and restricted runtime credential. See the [OpenAI streaming events reference](https://developers.openai.com/api/reference/resources/responses/streaming-events), checked November 26, 2026.

A chat turn reserves one mill ($0.001). At the documented GPT-5 nano rates, a conservative 6,000 input tokens and 384 output tokens cost about $0.000454. The ledger adds chat reservations to the existing voice reservations and enforces the same $0.90 ceiling transactionally. Tests use an isolated Compose database with synthetic providers. The default stack has no provider credential.


### M3 grounded policy path

M3 is a dependent branch from the reviewed M2 candidate. With the policy mode enabled, both modalities use the same fact and citation verifier after text input or final transcription. It selects a documented intent and approved fact, applies server-owned workspace and date scope, and renders the approved answer. Degree of match and competing evidence can prevent publication. The verifier uses no generative policy selector in this slice. The existing microphone, echo filter, Realtime transport and local audio rendering remain the voice path.

Migration 004 adds approved policy revisions, source sections, model-specific vectors, approved facts, server-owned synthetic bindings and persisted message citations. The seed publishes an entire catalog transactionally and reuses vectors for unchanged text and embedding metadata. Exact cosine rank uses only approved, effective, authorized sources. A policy answer requires a live durable turn, the same authorized workspace and the same published manifest at the final write. Clarifications and escalations carry no policy claims. Fee arithmetic uses verified agreement fields and rounds once to cents.

The default stack keeps M3 routing disabled. The isolated fixture stack uses lexical vectors and the real pgvector operator without credentials or reservation consumption. The separately enabled live adapter uses the documented 1,536-dimensional `text-embedding-3-small` model and fails closed if its catalog is incomplete. The original chat and voice reservations remain in force. A paid seed batch reserves $0.001 from the same ledger before a provider request. Live embeddings, semantic recall and thresholds await authorized validation. [Embeddings reference](https://developers.openai.com/api/reference/resources/embeddings/methods/create) · [pgvector 0.8.2](https://github.com/pgvector/pgvector/blob/v0.8.2/README.md)

## M4 offline implementation

The shared chat and final voice-transcript boundary can invoke the M4 executor with synthetic tools and offline M3 grounding. The deterministic selector chooses only a currently legal next step. The server bounds tool attempts, deadlines and retries, and stores verification expiry, versioned quotes and simulated receipts in PostgreSQL. Contract amounts are computed with the existing M3 arithmetic and checked against approved evidence. Confirmation is a separate same-origin action, and a session-locked transaction rechecks identity, expiry, subscription/contract versions and policy evidence before recording the receipt and progress event. An outstanding simulated request is unique per workspace and target. Voice uses the existing capture, transport and rendering path.
