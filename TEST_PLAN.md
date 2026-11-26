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

Run the automated checks on the default Compose stack. `tests/test_voice.py` substitutes a synthetic provider and covers origin, budget denial, transcript matching, cancellation, session isolation, and reconnect. `voice.spec.ts` uses an oscillator for browser capture, a mocked WebSocket, and a speech synthesis stub. CI also verifies the budget migration on a fresh PostgreSQL database.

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

1. Connect AirPods, select them as the system output, and start voice. Use the synthetic instruction “Remember that my fictional reference color is blue. Give me a two-sentence reply.” Verify the waveform, live captions, and audible reply.
2. While the reply is audible, remove the AirPods as in the original report. Record whether macOS retains the AirPods route, switches to speakers, or disconnects Bluetooth. Repeat with an explicit switch to built-in speakers in macOS Sound while the AirPods stay connected. Separately disconnect them while a reply is audible.
3. For an observable device change, expect the active reply to stop, the microphone indicator to clear, and an audio recovery message with **Start voice** available. The completed conversation should remain visible. If the change is handled seamlessly by the OS, verify the reply and next turn are audible on the intended route and the interface returns to listening. Record any clipped speech, silence with a stuck speaking state, duplicate reply, or missing recovery message.
4. With built-in speakers and microphone selected, click **Start voice** if prompted and ask “What is my fictional reference color?” Check that the waveform and live captions resume, that the answer says blue, and that it plays on the speakers. Switch back to AirPods and repeat. Test a device change while speaking as well. A partial utterance may be discarded after the device change. Completed messages should still be visible.
5. Report each trigger, the resulting status, which device actually played audio, and whether recall worked. Complete the separate five-interruption physical gate before closing M1.

Playwright covers synthetic `devicechange`, track end, audio hardware error, missing playback completion, transient and persistent track mute, track/socket cleanup, and late playback callbacks after reconnect. The real Bluetooth transition and audible recovery require physical observation.
