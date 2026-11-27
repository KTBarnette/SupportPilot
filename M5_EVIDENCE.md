# M5 integrated voice evidence

M5 is stacked on verified M4 `c9ace6d`. M1 `1aabcf1`, the M2 draft at `d9b88be), and M3 `2096dd8` retain their existing evidence. Application code for this gate is `bd6c26b` and `e42c09f` on `codex/m5-integrated-voice`.

## Offline verification

- `agent.py` owns tool, approved policy and fictional memory routing and the publication contract. Chat and final voice transcripts use it. The opt-in integrated voice profile uses deterministic tools and offline M3 grounding. The underlying voice transport, AudioWorklet, capture constraints and eSpeak renderer still handle playback. For profiles without grounding, both existing Responses transports use the same support instructions. The voice-only 18-word instruction is gone. Its existing 96-token reservation-backed limit still applies to this older fallback transport.
- The integrated Chromium scenario used synthetic microphone frames, a deterministic transcription adapter, real WebSocket/SSE traffic, PostgreSQL/pgvector and real local eSpeak. It verified a chat-created quote, matching cited $90.00 contract estimate through voice, voice tool progress, actual AudioWorklet barge-in, no action from a spoken “Yes,” one receipt after explicit confirmation, chat receipt lookup and refresh.
- The real database evaluator held retrieval, a subscription read and synthesis past supersession. The old generation could not emit playback or record an action. Cancellation of an already-published quote invalidated later acceptance. Bidirectional fictional reference recall used the same canonical context. The isolated ledger stayed at zero.
- Browser regressions include denied microphone permission, synthetic device change, track recovery, waveform, echo rejection, genuine-speech detection with a synthetic source, cross-tab playback, and AudioWorklet stop acknowledgement. These are automated Chrome results. Physical audio and provider acceptance are open.
- During verification, a session snapshot could advance the SSE cursor past active voice progress. The fix restores the current activity from the same snapshot. Voice measurements use server monotonic commit-to-final, agent duration and local synthesis duration, plus the browser AudioWorklet timestamp from accepted speech onset to confirmed render stop. Measurements are labeled by source in the scoped event journal and rehydrate from snapshots while retained. The browser timestamp measures the audio graph. Audibility and hardware latency require physical observation. Missing measurements display as unavailable.

## Synthesis evaluation and cost

eSpeak NG stays the primary offline implementation and the fallback for any later alternative. The shared agent approves the exact text before synthesis. The durable answer remains complete. For a reply over 800 characters, the renderer speaks a whole-sentence excerpt and directs the customer to the full answer in the conversation.

OpenAI’s current guide schedules `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` for shutdown on January 6, 2027. The recommended replacement is `gpt-realtime-2.1-mini` through the Realtime API. Its documented audio output is generative, so its ability to reproduce approved wording and an amount exactly needs a separate live check. It was evaluated as a candidate and remains disconnected from app synthesis. The live check would use only pre-approved synthetic text. Compare the audible output and provider transcript to the approved text, including amounts, and check interruption, playback onset and fallback. Reject the candidate for policy speech if it changes or adds claims. [Speech migration guide](https://developers.openai.com/api/docs/guides/text-to-speech) · [Realtime model](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini)

As checked November 26, the published rates are $0.60 per million text input tokens, $2.40 per million text output tokens and $20 per million audio output tokens for that model. At the documented 20 assistant audio tokens per second, a 30-second sample with an assumed 500 text input and 200 text output tokens is approximately $0.0128 before extra tokens. Two samples suggest a separate **$0.03 planning allowance**. This is an estimate and the app has no alternate synthesis reservation path today. Realtime transcription for the existing voice path is listed at $0.017 per minute and is already covered by the existing $0.03 connection reservation. [Official pricing](https://developers.openai.com/api/docs/pricing) · [Realtime token accounting](https://developers.openai.com/api/docs/guides/realtime-costs)

## Reproduce offline

From a fresh disposable M5 test volume, run the evaluator before the browser test so seed data is available and an earlier simulated receipt cannot affect the flagship.

```sh
docker compose --env-file /dev/null -p supportpilot-m5-test -f compose.yml -f compose.m5-test.yml up --build --wait --wait-timeout 90
docker compose --env-file /dev/null -p supportpilot-m5-test -f compose.yml -f compose.m5-test.yml exec -T app /app/.venv/bin/python m5_evaluate.py
(cd apps/web && SUPPORTPILOT_BASE_URL=http://127.0.0.1:21765 npm run test:e2e -- integrated-voice.spec.ts voice.spec.ts)
```

The branch workflow reruns M1–M5, the dependency audits and the redacted Git secret scan. [Private M5 workflows](https://github.com/KTBarnette/SupportPilot/actions/workflows/ci.yml?query=branch%3Acodex%2Fm5-integrated-voice)

## Integrated November 27 acceptance session

Run only after explicit authorization for live validation. Record Chrome/macOS versions, exact checked-out commit, device routing, outcomes, and application reservation delta. Keep all accounts, audio and transcripts synthetic.

1. Run the [preserved M2 Chrome gate](TEST_PLAN.md#m2-physical-desktop-chrome-retest) on `d9b88be`. Confirm incremental text, amber from chat to voice, cobalt from voice to chat, refresh, cancel and recovery. Record any regression before changing the candidate.
2. Reconcile the current candidate against the accepted dependencies as described below. On the resulting M5 candidate, apply the README’s ordered migrations to the retained database. Use the pro-fee fixture with no prior outstanding request for the flagship. A browser profile alone does not release an earlier workspace receipt. Preserve any earlier simulated request and use an isolated fixture database if necessary. After live authorization, start the integrated profile and seed its approved offline policies:

   ```sh
   docker compose -f compose.yml -f compose.voice.yml -f compose.voice-integrated.yml up --build --wait
   docker compose -f compose.yml -f compose.voice.yml -f compose.voice-integrated.yml exec -T app /app/.venv/bin/python -m supportpilot.rag.seed --input /app/fixtures/m3
   ```

   Verify the key remains in the existing local environment. Open [the local app](http://127.0.0.1:8765). Deny microphone permission once to verify recovery, then allow it using Chrome's site controls. If Chrome retains denial, select site settings, reset Microphone and reload.
3. In desktop Chrome, ask to move to Enterprise, verify `pro-fee` through the fixture form, ask again and check the cited **$90.00**. Start voice on built-in speakers and ask “What early termination fee applies under my verified contract?” Observe waveform, partial captions, final transcript, cited answer and audible playback. While it is speaking, say “Can I move to Enterprise, and what fee applies?” Verify the old audio stops, new tool progress appears and the next quote is $90.00. Say “Yes” and verify no receipt. Select **Confirm simulated request**, return to chat and ask “What is my upgrade receipt?” Refresh and verify the same one receipt and history.
4. Repeat interruption and clean follow-up on AirPods. During playback, start a chat turn in a second tab in the same Chrome profile and verify audible stop, one committed answer and a clean chat reply. Change devices mid-playback, reconnect if prompted and verify shared history. Record both hardware stop observations and the separate browser timing. Test concurrent approval and cancellation in a disposable profile or test fixture where an outstanding receipt does not already exist.
5. Under the separately authorized M3 live profile, run the [M3 bounded live canary and holdout](M3_EVIDENCE.md). M4 provider-directed selection needs a distinct approved adapter/canary and evidence of actual tool choice. The deterministic M5 flagship exercises its orchestration and state, while that provider acceptance remains open.

Planning reservation for the physical sequence is **$0.095** using up to three voice connections at $0.03 each, four paid chat turns at $0.001 each, and one live seed at $0.001. The M5 integrated profile uses offline policy and tool processing. Reconnecting after device tests can consume another voice reservation. Stop at the planned limit and record the ledger before starting a separate canary, optional synthesis trial or a larger live holdout. Today the retained ledger remains **$0.268 available** and paid use was **$0.00**.

## Branch reconciliation

Keep the existing reviewed refs. After each dependency is accepted and merged under separate authorization, fetch verified `origin/main`. Compare tree and patch ancestry with `git cherry` and `git range-diff`, then create a replacement candidate from verified main. Carry missing M3, readiness/playback and M4 commits in order as listed in [M4 evidence](M4_EVIDENCE.md), followed by `bd6c26b`, `e42c09f` and M5 evidence. Preserve migration ordering and reconcile shared session, agent and voice paths. Rerun offline CI and exact affected physical checks on the new head before change approval.
