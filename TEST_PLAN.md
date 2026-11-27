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

## M1 voice feasibility

Run the automated checks on the default Compose stack. `tests/test_voice.py` substitutes a synthetic provider and covers origin, budget denial, transcript matching, cancellation, session isolation, and reconnect. `voice.spec.ts` uses synthetic microphone input, a mocked WebSocket, and actual Web Audio playback. A delayed feedback path feeds rendered audio back into the microphone fixture. CI also verifies the budget migration on a fresh PostgreSQL database.

For a separate live provider check from the repository root on macOS, start the live Compose override and generate two synthetic speech files. The script submits paced PCM through the app over loopback, verifies captions before each commit, and checks color recall through a second connection. It reserves two connections.

```sh
mkdir -p artifacts/m1-voice
say -v Samantha 'My fictional reference color is blue. Please remember the color blue.' -o artifacts/m1-voice/first.aiff
say -v Samantha 'What is my fictional reference color? Please repeat the color.' -o artifacts/m1-voice/second.aiff
afconvert -f WAVE -d LEI16@24000 -c 1 artifacts/m1-voice/first.aiff artifacts/m1-voice/first.wav
afconvert -f WAVE -d LEI16@24000 -c 1 artifacts/m1-voice/second.aiff artifacts/m1-voice/second.wav
uv run --project apps/api --locked python apps/api/tests/live_voice_smoke.py artifacts/m1-voice/first.wav artifacts/m1-voice/second.wav
```

For the physical gate, use desktop Chrome at the loopback address. Record Chrome version, input and output setup, permission result, waveform activity, caption appearance while speaking, final transcript, and audible reply. Speak over five consecutive replies and record the on-screen delay from detected speech to the cancellation call for each. Separately note whether the sound stopped promptly and whether the next utterance received a clean answer. Repeat the interruption procedure with speakers and a headset, and check recall after stopping and restarting voice. Keep logs and spoken material synthetic. Record skipped device or Safari checks as gaps.

### Audio-device transition retest

Use desktop Chrome and the opt-in local voice stack. Record the Chrome and macOS versions and the selected system input and output. Keep the same tab open so it retains the session cookie. To correlate the hardware action with the browser signal, run this in Chrome DevTools once before starting voice. It reports the event and time only.

```js
navigator.mediaDevices.addEventListener("devicechange", () => console.info("Media device change", performance.now()));
```

1. Connect AirPods, select them as the system output, and start voice. Use the synthetic instruction “Remember that my fictional reference color is blue. Tell me what you remember.” Verify the waveform, live captions, and audible reply.
2. While the reply is audible, remove the AirPods as in the original report. Record whether macOS retains the AirPods route, switches to speakers, or disconnects Bluetooth. Repeat with an explicit switch to built-in speakers in macOS Sound while the AirPods stay connected. Separately disconnect them while a reply is audible.
3. For an observable device change, expect the active reply to stop, the microphone indicator to clear, and an audio recovery message with **Start voice** available. The completed conversation should remain visible. If the change is handled seamlessly by the OS, verify the reply and next turn are audible on the intended route and the interface returns to listening. Record any clipped speech, silence with a stuck speaking state, duplicate reply, or missing recovery message.
4. With built-in speakers and microphone selected, click **Start voice** if prompted and ask “What is my fictional reference color?” Check that the waveform and live captions resume, that the answer says blue, and that it plays on the speakers. Switch back to AirPods and repeat. Test a device change while speaking as well. A partial utterance may be discarded after the device change. Completed messages should still be visible.
5. Report each trigger, the resulting status, which device actually played audio, and whether recall worked. Complete the separate five-interruption physical gate before closing M1.

Playwright covers synthetic `devicechange`, track end, missing and invalid playback, transient and persistent track mute, track/socket cleanup, and history after reconnect. The real Bluetooth transition and audible recovery require physical observation.

### Built-in speaker feedback and interruption retest

Use the updated loopback app in desktop Chrome and open **Voice diagnostics**. Record the Chrome and macOS versions, selected input and output, speaker volume, and the requested and negotiated microphone settings. The timeline contains no device IDs or diagnostic audio.

1. Start with built-in output and input. Ask three brief questions, one at a time. Stay silent until each reply finishes. Each reply should finish audibly and log one render start and end. Check that the only transcripts, commits, and model requests belong to the three deliberate questions, with no playback stop requests during silence.
2. With built-in speakers and again with AirPods, obtain five consecutive genuine spoken interruptions on each setup. Ask an open-ended fictional support question, interrupt while the reply is audible, and continue the new question naturally. Confirm one accepted onset, one stop request and a render-silence acknowledgment for each interruption, one new transcript, and a subsequent reply. Listen for actual sound stopping separately and record that audio observation alongside graph timing.
3. Use “remember that my fictional reference color is blue” in the last few turns before an interruption or reconnect. Ask for the color after reconnecting in the same tab. Confirm the answer says blue. Repeat the output switch and recovery procedure above without losing completed messages.
4. Use separate connections if the existing 75-second or six-turn cap is reached. One opening question plus five interruptions fits the six-turn cap. Stop as soon as a false turn repeats or playback fails, and report which run, whether there was an echo rejection or accepted onset, and the first unexpected commit or model request. Do not use real account details.

Default CI exercises three consecutive playback cycles with an artificial echo loop, a near-end signal over echo, duplicate playback delivery, and device recovery. The speaker, AirPods, room acoustics and audible stop timing are manual checks.

### Response availability retest

Use desktop Chrome at the local app, in one tab. Open **Voice diagnostics** and click **Start voice**. Ask six brief questions on one connection within 75 seconds, waiting for each audible reply before speaking again. Start with “Remember that my fictional reference color is blue.” On turn four, ask the app to repeat the color so it stays in the six-message history. Ask again on the sixth turn. Verify one final transcript, one answer attempt, one answer, and one audio render per intentional turn. The sixth answer should still recall blue. A seventh start should show the existing turn-limit message. Reconnect in the same tab if needed.

The model is instructed to use one sentence of at most 18 words within the existing 96-token output cap. If a capped answer includes a complete sentence, verify the interface labels the shortened reply and plays only that sentence. If transcription succeeds and an answer fails, record the turn number, approximate local time, visible message and diagnostic category. Preserve the server log lines for that time:

```sh
docker compose logs --timestamps --since 10m app | rg 'voice_turn|voice_answer'
```

The answer log records HTTP status when available, a known provider error code, latency, and numeric usage or rate-limit headers when present. It omits headers with credentials, prompts, transcript text and raw provider errors. Playback synthesis faults have separate events. Compare the failed generation with any cancellation and subsequent successful answer before repeating the test.


### M1 physical acceptance record

The project owner reported a pass on November 26, 2026, using desktop Chrome and commit `3c78bcd44b3932b78a59a157879114aea36942b7`. They confirmed six consecutive voice responses, built-in speaker and AirPods playback, live transcription and waveform feedback, genuine spoken interruptions, absence of unintended audio feedback loops, device-change recovery, and conversation recall. This is user-reported physical evidence. Chrome/macOS versions, raw timing measurements, and separate Safari results were not supplied. Conversation continuity in this M1 test covers the active voice session and reconnect behavior.

The [M1 PR](https://github.com/KTBarnette/SupportPilot/pull/1) records the bounded live provider and simulated regression runs. The [candidate CI run](https://github.com/KTBarnette/SupportPilot/actions/runs/45904596604) passed all five jobs on the physical test revision.


## M2 streaming chat

Run the default Compose, backend, and Playwright suites as before. Then run the isolated synthetic fixture on port 18765:

```sh
docker compose -p supportpilot-m2-test -f compose.yml -f compose.m2-test.yml up --build --wait
(cd apps/web && SUPPORTPILOT_BASE_URL=http://127.0.0.1:18765 npm run test:e2e -- chat.spec.ts)
```

The fixture uses real PostgreSQL and the real app SSE and voice WebSocket endpoints with deterministic adapters. It verifies partial reply rendering, stream replay by last event ID, idempotent send, voice superseding chat, refresh during generation, cancel followed by clean response, conversation recall in both directions, and isolated browser sessions.

### M2 physical desktop Chrome retest

1. Start the live stack on `http://127.0.0.1:8765`. In a fresh tab, type “Remember that my fictional chat reference is amber.” Watch the status and incremental reply. Refresh and verify the message remains.
2. In the same tab, select **Start voice**, allow the mic, and ask “What is my fictional chat reference?” Verify live captions, waveform, audible **amber**, and a single reply in the shared conversation.
3. Say “Remember that my fictional voice reference is cobalt.” Stop voice. Type “What is my fictional voice reference?” Verify the streamed reply says **cobalt**. Consider both references synthetic.
4. Send a text request and click **Stop reply** while its reply is streaming. Send a follow-up and refresh. The stopped assistant draft should be gone, and the follow-up should be present exactly once.
5. In an incognito window, open the same app and verify the conversation is empty. Repeat a genuine spoken interruption and a speaker-to-AirPods transition in the original tab, checking the shared transcript after reconnect. Report browser, setup, and observations.


## M3 offline acceptance

Run `python3 fixtures/m3/validate_fixtures.py`, then run the isolated PostgreSQL evaluation documented in README.md. Use Chromium against port 19765 for `rag.spec.ts`. This suite covers current invoice citations, citation persistence, clarification, and untrusted tier assertions. The database evaluator covers prepared scope and revision cases, agreement citation and arithmetic, rejected stale publication, and the grounded voice answer path with a provider that fails if called. Record real provider semantic evaluation separately after authorization.

## M4 synthetic tools

Run all 30 scenario IDs from `fixtures/m4/acceptance.json` via `m4_evaluate.py` on the credential-free Compose stack. The evaluator drives the shared application, PostgreSQL and pgvector, fixes policy time, and injects deterministic tool and storage faults. Run `tools.spec.ts` after the evaluator to capture the browser path. For setup and the remaining physical and provider gates, see [M4 evidence](M4_EVIDENCE.md).
