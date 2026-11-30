# SupportPilot Loom recording script

Target **6:50** with screen and webcam. Rehearse locally at 1440 × 1000 in a clean desktop Chrome profile at 100% zoom. Prepare the **Turn diagnostics** drawer and verify microphone, built-in speakers and recording audio before the approved live window. Authenticate and verify the synthetic workspace off-camera. Keep OTPs, codes, cookies, raw provider payloads and unrelated windows out of frame.

**GO for a credential-free rehearsal. Final recording requires accepted Gate 2 footage of the matching release.** Capture that footage during the single authorized acceptance run. Keep the voice segment continuous and preserve the audible interruption. Retain the approved image ID, short source SHA and profile labels for the recording.

## Credential-free rehearsal

From the pinned UI source, use a fresh local Compose project. The project uses synthetic fixtures and the override binds only to loopback.

```bash
docker compose --env-file /dev/null -p supportpilot-demo-rehearsal -f compose.yml -f compose.m4-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-demo-rehearsal -f compose.yml -f compose.m4-test.yml exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --input /app/fixtures/m3
```

Open `http://127.0.0.1:20765`. Rehearse the cited answer, escalation, confirmation, receipt reload and diagnostics from the table below. Verify `pro-fee` with the matching role fixture in `fixtures/m4/accounts.json`. This rehearsal covers the offline chat and tool paths. Use the existing integrated-voice test for deterministic microphone waveform, captions and render-stop evidence. The final take uses approved live capture for speech and provider metrics.

## Final recording sequence

| Time | Narration and screen actions |
|---|---|
| 0:00–0:35 · Opening | “SupportPilot is a support agent for a fictional B2B product. I’ll show a streamed reply, a grounded policy answer, and the same conversation in chat and voice. An upgrade request is simulated and requires explicit confirmation.” Show the hosted app and short release commit. |
| 0:35–1:25 · Live text | “Watch the titles appear while the reply is still running. On this second turn I can cancel while text is arriving.” Send “Give me six fictional support ticket titles with a short explanation for each.” Show at least two deltas. Send “Give me six more fictional support ticket titles with a short explanation for each.” Cancel after a partial. Show terminal cancellation and the absence of a final assistant reply after reload. Identify the live streaming profile and image. |
| 1:25–2:30 · Grounding and setup | “In the grounded support profile, I’ll ask how long I have to request an invoice correction. The answer cites the applicable revision and section. Weather is outside this policy catalog, and the agent routes me to support.” Send “How many days do I have to request an invoice correction?” and show the source title, revision and section. Send “Can you tell me tomorrow's weather?” and show the support handoff. State r02 and 30 calendar days through November 30 UTC, or r03 and 45 calendar days from December 1. Verify `pro-fee` off-camera and type “Remember my fictional chat reference is amber.” |
| 2:30–3:50 · Voice, interruption, tools | Keep the accepted connection footage continuous. Ask “How many days do I have to request an invoice correction?” Point out waveform, partial and final caption. Once the response is audible, say “What is my fictional chat reference?” Let the audible stop and recovered “amber” play. Say “Remember my fictional voice reference is cobalt,” then “Can I move to Enterprise, and what fee applies?” Show tool progress and the one pending $90 quote with three citations. Say “Yes” while voice is connected. End voice once. |
| 3:50–4:50 · Continuity and confirmation | Type “What is my fictional voice reference?” Point out “cobalt,” the pending quote and the empty receipts panel. “Voice and chat share a conversation. Saying yes left the quote pending. I’ll select Confirm simulated request.” Confirm once and reload the same tab. Show the same receipt. “The subscription stays unchanged.” |
| 4:50–5:40 · Isolation and safeguards | Show the second clean context and ask for an unverified private fee. Show a verification prompt or support handoff. “Each browser gets its own transcript and confirmations. The server checks identity and policy evidence again before accepting the receipt.” Use the saved Gate 1 isolation evidence for the cross-context controls. |
| 5:40–6:50 · Trace and architecture | Expand **Turn diagnostics**. Select the accepted live chat turn for prompt profile, time to first text frame, total latency, provider-reported input and output tokens, and estimated cost. Select the tool or voice turn for the actual step timeline, confirmation gate and receipt ID. Leave unavailable values visible. Distinguish the measured Worklet stop from the audible observation. “Policy sections keep the rule with its exceptions. The server filters by revision and tier before pgvector ranks the evidence. The planner chooses between legal reads; the server controls mandatory steps and the confirmation.” Show a labeled deterministic timeout/retry excerpt, then the pinned source, README and reviewer instructions. |

## Recovery and delivery

- The Gate 2 quote consumes two planner selections. Use the same quote for confirmation, and show the retained accepted footage if its live confirmation view is no longer available.
- If microphone, policy revision, audio, partials, interruption or cancellation fail, keep the incomplete evidence. Any additional provider admission requires a separate approved budget.
- Keep recordings outside the repository. Use a clean viewer account to verify 5–8 minute playback, screen, webcam, audible interruption, all intended segments and authorized visibility. Check the GitHub, hosted URL and Loom together before the submission draft is sent. [Hosted acceptance](HOSTED_ACCEPTANCE.md) · [Submission checklist](SUBMISSION.md)
