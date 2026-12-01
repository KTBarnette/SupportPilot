# SupportPilot Mac Studio handoff

**HANDOFF GO · November 30, 2026 Central.** Production cutover and zero-spend acceptance passed. Gate 2, reviewer access, Loom and submission are pending. Production is operator-only at [SupportPilot](https://supportpilot.kylebarnette.app/).

## 1. Synchronize the Mac Studio

Private repository `KTBarnette/SupportPilot`. Frozen release branch `codex/release-engineering-closure`, commit `86b089466b6c5c41440060601afe0fe31b8a6455`. The handoff branch adds this document only. Open a new or existing clean clone with Studio-authorized GitHub SSH access.

```sh
git clone git@github.com:KTBarnette/SupportPilot.git SupportPilot  # first time only
cd SupportPilot
git status --short
git fetch --prune origin
git switch codex/final-workstation-handoff
git merge --ff-only origin/codex/final-workstation-handoff
test "$(git rev-parse origin/codex/release-engineering-closure)" = 86b089466b6c5c41440060601afe0fe31b8a6455
git diff --name-only origin/codex/release-engineering-closure HEAD
cat FINAL_HANDOFF.md
```

Expect a clean status before switching and only `FINAL_HANDOFF.md` in the branch diff. Use the [frozen source tree](https://github.com/KTBarnette/SupportPilot/tree/86b089466b6c5c41440060601afe0fe31b8a6455) for reviewer source and runtime comparisons. Committed delivery artifacts include README, placeholder-only `.env.example`, architecture, requirement and evidence matrices, hosted runbooks, timed demo script, reviewer guide and submission draft. The November 30 cutover acceptance and OCI finance clearance lived under the MacBook's ignored `artifacts/production-cutover/`; their handoff facts are captured here. The committed November 29 reports describe the earlier baseline and pre-cutover gates. The release commands and reviewer flow remain relevant, using this handoff's SHA and both overlays.

Authenticate to production in desktop Chrome with the approved operator email, Cloudflare Access email OTP, then the privately supplied app admission code under **Unlock demo**. Workspace verification uses its own synthetic alias and verification code. Perform all admission off-camera. Establish Studio access to the existing SupportPilot management route with host-key verification and the authorized SSH network path. Use the approved private channel for authentication material and backup recovery access. Keep local env files, keys, OCI tokens, raw logs, backup payload and decryption key outside Git. A different Studio egress address may require a separately authorized access change. Preserve the existing SSH ACL and operator-only Access policy during handoff.

## 2. Acceptance and safe suspension

- **Hosted CI PASS, exact SHA, attempt 2.** Repository baseline, secret scan, backend lint/tests/dependency audit, frontend lint/types/build/dependency audit, and Compose integration/Playwright all passed. Attempt 1 hit a RAG browser selector ambiguity. Deterministic CI uses synthetic providers and fixtures. [GitHub Actions](https://github.com/KTBarnette/SupportPilot/actions/runs/46339800035/attempts/2)
- **Production PASS, November 30 at 10:33 a.m. CST.** Zero-spend cutover confirmed exact ARM64 images, origin HTTP/WSS JWT gates, hardened independent sessions, live HTTPS SSE and progress, cited r02 invoice answer, weather escalation and foreign receipt rejection. Three durable receipts survived with the same fingerprint. Positive same-owner replay is exact-SHA CI evidence. Production physical audio and live model usage remain pending.
- **Suspension PASS, November 30 at 7:13 p.m. CST.** HTTPS curl returned 302 to the Access edge with valid TLS. Strict-host-key SSH, filtered Docker inspection, internal HTTP probes and PostgreSQL `BEGIN READ ONLY` confirmed the exact revision and four images, running services, healthy app/DB, origin health/readiness 200, no published ports, unchanged resource limits, absent provider key, paid/chat/voice flags and cap zero, offline RAG/tools and ledger `0|0|0`. Three existing receipts remain. Zero quotes or receipts for `pro-fee` and `pro-review-1` through `pro-review-3`. Cutover state is `accepted`, the watchdog and cutover workers are closed, and `live.env` is absent. Gate 2 was never opened. No provider calls, comprehensive reruns or production modifications in this handoff.
- **Rollback retained.** Prior app/DB/proxy images verified on the VM, with unchanged connector and protected configuration. The encrypted off-host backup `supportpilot-precutover-86b0894-20261130T021856Z.pgdump.fernet` was restored in isolation during acceptance. Its local SHA-256 was rechecked as `37536eb1d963061cdcb78de7a64bcb2f405d970017783f28b4a2fcfdfde4abd6`. Keep the encrypted backup and separate recovery key accessible through the approved private path. Preserve the database volume, internal DB network, Access, HTTP/WSS JWT, and existing rollback files. The accepted app ID is `sha256:77112f5f988b3ab7f12eeceda9c01a0a6b00e3416e59bc14941079a29b272caf`.
- **OCI finance PASS, authenticated November 30 snapshot.** OCI CLI 3.93.0 / SDK 2.186.0 reported $298.95 of $300 promotional credit available and $1.05 gross used, reconciled to A2 OCPU and memory SKU use. Boot volume, egress and telemetry posted $0. Existing Chicago footprint is one A2 Flex 1 OCPU / 8 GB with 50 GB boot storage. Modeled gross total through December 21 at 9:59 p.m. CST is $18.19, including posted usage, with $6.81 headroom below the approved $25 gross ceiling. Expected OCI cash cost is $0 within this footprint. Trial credit expires December 28 at 5:59:59 p.m. CST. Billing can lag. Provider reservations and provider billing are separate from OCI.

## 3. Original Loopp requirements

IDs follow the [original requirement map](ASSESSMENT_REQUIREMENTS.md). Implementation paths and retained evidence are in the [compliance matrix](RELEASE_COMPLIANCE.md).

| ID | Requirement and accepted evidence | Final evidence still due |
|---|---|---|
| UI-01 | Next.js streaming chat via SSE. Deterministic deltas and hosted SSE passed. | Live model deltas and clean cancellation. |
| UI-02 | In-flight step status. Hosted progress passed. | Capture progress on the live planner turn. |
| UI-03 | Voice toggle and waveform. Synthetic browser audio passed. | Physical microphone on Studio. |
| UI-04 | Live transcripts. WSS and partial-to-final deduplication covered in CI. | Live partial and one canonical final per utterance. |
| UI-05 | Voice interruption. Worklet and race tests passed. | Audible stop and recovery on the actual recording route. |
| OBS-01 | Collapsible safe prompt, latency, usage and estimated-cost drawer passed in deterministic checks. | Live usage where reported and actual timing. |
| RAG-01 | FastAPI and pgvector policy retrieval passed in CI and hosted zero-spend acceptance. | Record the UTC-effective citation. |
| RAG-02 | Tier, revision and evidence checks passed. | Show source and scope in the take. |
| RAG-03 | Insufficient evidence and out-of-scope escalation passed including hosted weather denial. | Show the weather handoff. |
| ORCH-01 | Custom state machine and chained mock tools passed in CI. | Two legal live planner selections and six executed steps. |
| ORCH-02 | Identity, tier, contract, policy and simulated action passed with explicit, idempotent confirmation. | Live pending quote and one durable receipt. |
| ORCH-03 | Real tool progress passed in CI and hosted offline profile. | Capture live planner/tool timeline. |
| RES-01 | Bounded timeout/429 handling and cancellation passed deterministically. | Live cancellation and retained deterministic failure excerpt. |
| RES-02 | Simulated tool retry, failure and safe handoff passed in CI. | Show labeled retained evidence. |
| RES-03 | Shared state passed in CI and hosted session isolation passed. | Live bidirectional chat/voice recall. |
| DEL-01 | Complete private GitHub source with placeholder-only env example passed CI. | Verify approved reviewer can read and clone. |
| DEL-02 | README covers setup, architecture, chunking and trade-offs. | Verify the pinned README opens for reviewer. |
| DEL-03 | Working hosted HTTPS passed for operator. | Independent approved reviewer access and flows. |
| DEL-04 | Screen + webcam Loom, 5–8 minutes. Script ready. | Record, approve sharing and verify playback. |
| DEL-05 | Reply with GitHub, hosted demo and Loom. Draft ready. | Verify all three links and obtain send approval. |

## 4. Studio readiness and Gate 2 authorization

1. Connect an external microphone or AirPods. Mac Studio has no built-in microphone. In macOS, Chrome and Loom select the intended microphone, webcam and separate speakers if available, preferably the intended loudspeaker route for the audible barge-in check. Verify site mic permission, input meter, camera framing, output volume and Loom's system audio capture using an offline/local test and a harmless desktop audio clip. Play back the unshared test and check both mic and desktop audio, webcam, screen legibility and absence of feedback. If using AirPods for output, prove actual capture of app-like playback on that route and state the route in the evidence. Use 1440 × 1000 at 100% zoom in a clean Chrome profile. Keep sign-in, OTP, codes, key entry and unrelated windows off-screen. Hold Gate 2 until this check passes.
2. Obtain explicit approval for one operator-only live acceptance window, its exact-image risk scope, spend, live flags, emergency-stop operator, and scoped short-lived project credential. The proposed cumulative app admission caps are **2 then 34 mills** (USD 0.002 and USD 0.034 equivalent admission accounting). The retained provider estimate is about $0.022 for the bounded flow, pending actual billing. If approval requires an invoice hard cap, confirm the provider can enforce it before activation. This handoff authorizes zero paid calls.
3. Use [Gate 2 execution and stop plan](GATE1_RESULTS.md#gate-2-execution-plan) and [Gate C credential and profile procedure](HOSTED_ACCEPTANCE.md#gate-c--separately-authorized-hosted-live-provider-acceptance). Both baseline and live config must use `review.env`, `compose.yml`, `oci-limits.yml` and the already staged `$HOME/supportpilot-cutover-86b089466b6c5c41440060601afe0fe31b8a6455/evidence/cutover-images.yml` on the VM; append the protected live override last for live mode. Approval must cover the runbook's app-only profile switches and return to baseline with the same accepted image, `--no-build --pull never --no-deps`, and the same DB volume. Establish a separate emergency-stop shell before admitting requests. Start at `0|0|0`; Phase A requires `0|2|0`; expected end `1|4|0`. No extra admissions, embeddings, second voice connection or retries without separate approval. Reconcile the ledger and provider usage independently. On completion restore zero-spend baseline, remove the key file, revoke the scoped key and verify health, final ledger and one receipt. Use the documented stop procedure immediately on drift or loss of oversight.

## 5. Continuous 6:50 recording

Use [the full narration script](DEMO_SCRIPT.md) with the current frozen SHA. Capture accepted live footage in the single approved run. The voice sequence itself must fit one 75-second connection even though its edit slot spans 80 seconds. Preserve the audible interruption without a cut.

| Time | Action and expected response |
|---|---|
| 0:00–0:35 | Show hosted app and `86b0894`. Explain fictional B2B support, grounded policy, shared chat/voice state and explicit approval for a simulated upgrade. |
| 0:35–1:25 | Phase A. “Give me six fictional support ticket titles with a short explanation for each.” Show ≥2 provider deltas and one saved final. “Give me six more fictional support ticket titles with a short explanation for each.” Cancel after a partial. Capture HTTP 200 and `cancelled:true`, terminal cancelled SSE and absence of a final after reload. |
| 1:25–2:30 | Phase B. “How many days do I have to request an invoice correction?” Show title, section and effective citation, **r02 / 30 calendar days through November 30 UTC, r03 / 45 calendar days from December 1 UTC**. “Can you tell me tomorrow's weather?” Expect support escalation. Verify `pro-fee` off-camera and type “Remember my fictional chat reference is amber.” |
| 2:30–3:50 | Start the 75-second stopwatch with voice. Capture WSS 101, waveform, partial and canonical final captions. Say “How many days do I have to request an invoice correction?” During audible playback interrupt with “What is my fictional chat reference?” Hear old audio stop and recovered “amber.” Say “Remember my fictional voice reference is cobalt.” Then “Can I move to Enterprise, and what fee applies?” Show live progress and one pending $90 quote with three citations. Say “Yes” and show zero receipts. Stop voice once. |
| 3:50–4:50 | In the same tab type “What is my fictional voice reference?” Expect “cobalt.” Select **Confirm simulated request** once. Reload and show the same receipt ID; the subscription is unchanged. |
| 4:50–5:40 | In a clean context, “What early termination fee applies under my verified contract?” Expect a verification prompt or support handoff before verification. Show retained cross-context control evidence. |
| 5:40–6:50 | Open **Turn diagnostics**. Show prompt profile, first delta, total latency, reported token counts, clearly labeled cost estimate or unavailable fields, tool timeline and receipt ID. Distinguish audible observation from Worklet stop timing. Explain policy section chunking, revision/tier filtering and server-owned mandatory steps. Show a labeled deterministic timeout/retry excerpt, pinned README and reviewer guide. |

## 6. Reviewer and submission

After Gate 2 passes, obtain separate approval for the named reviewer, timing, private GitHub read and Cloudflare Access, private app admission, Loom audience and any live provider allowance. Use one fresh approved reviewer identity and Chrome profile from an external network, with approved OTP email, app admission code, desktop audio permissions and one unused `pro-review-1`, `pro-review-2` or `pro-review-3` fixture. Schedule serial windows and revoke access between slots. A live slot requires separate allowance and caps starting at actual cumulative ledger plus 2 then plus 34 mills. Follow the [reviewer guide](REVIEWER_GUIDE.md) and [reviewer window plan](FINAL_RELEASE_AUDIT.md#independent-reviewer-access), using the frozen source link above.

- [ ] **GitHub.** Approved reviewer opens the frozen tree, README, placeholder-only env and reviewer guide, and verifies read or clone access.
- [ ] **Hosted.** Approved reviewer completes trusted HTTPS, OTP and app admission in a fresh profile, then exercises approved chat, citation, voice, SSE/WSS and fixture/receipt scope. Verify the production SHA matches the recording.
- [ ] **Loom.** After applicable sharing approval, verify full 5–8 minute playback as the intended viewer. Confirm screen, webcam, operator voice, application audio, audible barge-in, guardrails, timing and audience. Replace the placeholder only after verification.

Reply to the original **Next Steps: AI Engineer Technical Assessment** thread after explicit send approval.

> Hello Loopp team,
>
> Thanks for the opportunity. Here is SupportPilot, my full-stack customer support agent assessment.
>
> - [GitHub source](https://github.com/KTBarnette/SupportPilot/tree/86b089466b6c5c41440060601afe0fe31b8a6455)
> - [Live demo](https://supportpilot.kylebarnette.app/)
> - Loom walkthrough — <VERIFIED_LOOM_URL>
>
> The walkthrough shows streaming chat, cited policy answers, live voice interruption, and a simulated upgrade that requires explicit confirmation. The README covers local setup, policy chunking, architecture, and trade-offs.
>
> Please use the reviewer email address and access window arranged separately. The demo works in desktop Chrome with microphone permission. I’ll share the admission details privately.
>
> Best,
>
> Kyle

Manual gates remaining are Studio authenticated management access and equipment playback, explicit Gate 2 approval and key access, exact-release live evidence and zero-spend restoration, approved reviewer access, authorized Loom sharing and verified playback, and final send approval. No blocker to workstation suspension was found.

## Mac Studio Codex prompt

```text
Resume SupportPilot from the private KTBarnette/SupportPilot repository, branch codex/final-workstation-handoff. Read FINAL_HANDOFF.md and AGENTS.md. Follow the handoff synchronization commands and verify the release branch and production are pinned to 86b089466b6c5c41440060601afe0fe31b8a6455. This is a workstation handoff. Preserve existing production, security controls, database, rollback artifacts and cumulative ledger. Keep secrets out of Git, chat, recordings and logs.

Work in this order:
1. Synchronize and confirm approved Studio GitHub, Cloudflare and strict-host-key SupportPilot management access. Reuse the recorded acceptance. Limit new production checks to read-only health, frozen image, key absence, flags, ledger and reserved fixtures.
2. Mac Studio has no built-in mic. Verify external microphone or AirPods, webcam, speakers, Chrome permissions and Loom system audio using an unshared zero-provider-spend test. Play it back and verify screen, webcam, mic and desktop audio before Gate 2.
3. Obtain explicit Gate 2 approval for the operator-only window, exact-image risk scope, scoped provider credential, 2 then 34 cumulative admission mills, app-only profile switches and emergency stop. Hold all paid calls until approval. Use both accepted Compose overlays and record the before state.
4. Run the one approved live acceptance and capture the 6:50 Loom using the exact prompts in FINAL_HANDOFF.md. Keep the one 75-second voice segment continuous. Stop on failure and preserve evidence. Restore the accepted zero-spend profile, remove and revoke the key, and verify health, ledger and receipt counts. Seek separate approval for any additional provider use.
5. Obtain explicit named reviewer and Loom sharing approvals. Verify the pinned GitHub source, hosted demo and full Loom playback from approved independent reviewer contexts. Keep the submission draft ready and report exact links.
6. Ask for explicit final approval to reply to the original Loopp thread. Treat Loom publication and sending as separately authorized actions.

Make no feature, UI or code changes. Skip production builds, redeployments, comprehensive regressions and security re-audits. Stop only for a failed gate, missing access or authorization, and report the exact blocker.
```
