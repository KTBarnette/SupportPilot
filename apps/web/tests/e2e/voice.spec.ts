import { expect, test, type Page } from "@playwright/test";

const ECHO_TONES = [437, 679];
const RATE = 24_000;
const PLAYBACK_SAMPLES = RATE * 2;

function playbackWav() {
  const wav = Buffer.alloc(44 + PLAYBACK_SAMPLES * 2);
  wav.write("RIFF");
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(RATE, 24);
  wav.writeUInt32LE(RATE * 2, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(PLAYBACK_SAMPLES * 2, 40);
  for (let i = 0; i < PLAYBACK_SAMPLES; i++) {
    const output = ECHO_TONES.reduce((sum, pitch) => sum + Math.sin(2 * Math.PI * pitch * i / RATE), 0);
    wav.writeInt16LE(Math.round(6000 * output), 44 + i * 2);
  }
  return wav.toString("base64");
}

const WAV = playbackWav();

type Stimulus = "speech" | "echo";
type Fixture = {
  setLevel: (signal: Stimulus, level: number) => void;
  tracks: () => string[];
  renderStops: () => number[];
  deviceChange: () => void;
  trackEnd: () => void;
  setMuted: (muted: boolean) => void;
};

async function mockVoice(page: Page, options: { wav?: string; noPlayback?: boolean; duplicate?: boolean; failFirst?: boolean } = {}) {
  await page.addInitScript(() => {
    const tracks: MediaStreamTrack[] = [];
    const renderStops: number[] = [];
    let speech: GainNode;
    let echo: GainNode;
    let micContext: AudioContext;
    const connect = AudioWorkletNode.prototype.connect as (destination: AudioNode) => AudioNode;
    Object.defineProperty(AudioWorkletNode.prototype, "connect", {
      value(this: AudioWorkletNode, destination: AudioNode) {
        const result = connect.call(this, destination);
        this.port.addEventListener("message", ({ data }) => {
          if (data.type === "playback_stopped") renderStops.push(data.generation);
        });
        // Feed the exact rendered output back as a delayed microphone signal.
        const reference = (this.context as AudioContext).createMediaStreamDestination();
        connect.call(this, reference);
        const delay = micContext.createDelay(1);
        delay.delayTime.value = 0.055;
        micContext.createMediaStreamSource(reference.stream).connect(delay).connect(echo);
        return result;
      },
    });
    const fixture: Fixture = {
      setLevel: (signal, level) => { (signal === "speech" ? speech : echo).gain.value = level; },
      tracks: () => tracks.map((track) => track.readyState),
      renderStops: () => [...renderStops],
      deviceChange: () => navigator.mediaDevices.dispatchEvent(new Event("devicechange")),
      trackEnd: () => tracks.at(-1)?.dispatchEvent(new Event("ended")),
      setMuted: (muted) => {
        const track = tracks.at(-1)!;
        Object.defineProperty(track, "muted", { value: muted, configurable: true });
        track.dispatchEvent(new Event(muted ? "mute" : "unmute"));
      },
    };
    Object.defineProperty(window, "voiceFixture", { value: fixture });
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => {
        micContext = new AudioContext();
        const target = micContext.createMediaStreamDestination();
        speech = micContext.createGain();
        echo = micContext.createGain();
        speech.gain.value = echo.gain.value = 0;
        speech.connect(target);
        echo.connect(target);
        const oscillator = micContext.createOscillator();
        oscillator.frequency.value = 943;
        oscillator.connect(speech);
        oscillator.start();
        await micContext.resume();
        tracks.push(...target.stream.getAudioTracks());
        return target.stream;
      },
    });
  });

  const history: { role: string; content: string }[] = [];
  await page.route("**/api/sessions", (route) => route.fulfill({ json: { history } }));
  let closed = 0;
  let starts = 0;
  let commits = 0;
  let supersede: () => void = () => { throw new Error("No fixture voice connection"); };
  await page.routeWebSocket("**/api/voice", (socket) => {
    let generation = 0;
    socket.send(JSON.stringify({ type: "ready", history }));
    supersede = () => {
      socket.send(JSON.stringify({ type: "playback_cancelled", generation }));
      socket.send(JSON.stringify({ type: "playback", generation, wav: WAV }));
    };
    socket.onClose(() => { closed++; });
    socket.onMessage((message) => {
      if (message === "start") {
        generation++;
        starts++;
        socket.send(JSON.stringify({ type: "partial", generation, text: "Synthetic caption" }));
      } else if (message === "commit") {
        commits++;
        history.push({ role: "user", content: "Synthetic transcript" });
        socket.send(JSON.stringify({ type: "final", generation, text: "Synthetic transcript" }));
        socket.send(JSON.stringify({ type: "answer_request", generation }));
        if (options.failFirst && commits === 1) {
          socket.send(JSON.stringify({
            type: "turn_error", generation, reason: "timeout",
            message: "OpenAI did not answer in time. Try your question again.",
          }));
          return;
        }
        history.push({ role: "assistant", content: "Synthetic reply" });
        socket.send(JSON.stringify({ type: "answer", generation, text: "Synthetic reply" }));
        const event = JSON.stringify({ type: "playback", generation, wav: options.wav ?? WAV });
        if (!options.noPlayback) socket.send(event);
        if (options.duplicate) socket.send(event);
      }
    });
  });

  const level = (signal: Stimulus, value: number) => page.evaluate(({ signal, value }) => {
    (window as unknown as { voiceFixture: Fixture }).voiceFixture.setLevel(signal, value);
  }, { signal, value });
  const status = page.getByRole("status");
  const startVoice = async () => {
    await page.getByRole("button", { name: "Start voice" }).click();
    await expect(status).toHaveText("Listening");
  };
  const converse = async () => {
    await level("speech", 0.2);
    await expect(status).toHaveText("Recording");
    await level("speech", 0);
  };

  await page.goto("/");
  await page.getByText("Voice diagnostics", { exact: true }).click();
  return { level, closed: () => closed, starts: () => starts, commits: () => commits, startVoice, converse, status, supersede: () => supersede() };
}

test("three assistant playbacks with speaker leakage produce no false turns", async ({ page }) => {
  const { level, startVoice, converse, status, starts, commits } = await mockVoice(page);
  const events = page.getByRole("list", { name: "Voice events" });
  const waveform = page.getByRole("img", { name: "Microphone waveform" });
  await startVoice();
  for (let turn = 1; turn <= 3; turn++) {
    await converse();
    await expect(status).toHaveText("Speaking");
    await level("echo", 0.4);
    await expect(events.getByText(`Turn ${turn}: playback echo rejected`, { exact: false })).toBeVisible();
    await expect.poll(() => waveform.locator("span").evaluateAll(
      (bars) => bars.some((bar) => (bar as HTMLElement).offsetHeight > 4),
    )).toBe(true);
    await expect(status).toHaveText("Listening");
    await level("echo", 0);
    expect(starts()).toBe(turn);
    expect(commits()).toBe(turn);
  }
  await expect(events.getByText(/playback rendering ended/)).toHaveCount(3);
  await expect(events.getByText(/playback stop requested/)).toHaveCount(0);
  await expect(page.getByRole("list", { name: "Conversation" }).getByRole("listitem")).toHaveCount(6);
});

test("independent near-end speech interrupts amid echo and renders silence once", async ({ page }) => {
  const { level, startVoice, converse, status, starts, commits } = await mockVoice(page, { duplicate: true });
  const events = page.getByRole("list", { name: "Voice events" });
  await startVoice();
  await converse();
  await expect(status).toHaveText("Speaking");
  await level("echo", 0.4);
  await expect(events.getByText(/playback echo rejected/)).toBeVisible();
  await level("speech", 0.19);
  await expect(page.getByLabel("Live caption")).toHaveText("Synthetic caption");
  await expect(events.getByText(/speech onset accepted after 120 ms/)).toBeVisible();
  await expect(events.getByText(/render silence confirmed/)).toBeVisible();
  await level("echo", 0);
  await level("speech", 0);
  await expect(events.getByText(/Turn 2: model request attempted/)).toBeVisible();
  await expect(status).toHaveText("Speaking");
  expect(starts()).toBe(2);
  expect(commits()).toBe(2);
  await expect(events.getByText(/playback rendering started/)).toHaveCount(2);
  await expect(events.getByText(/playback stop requested/)).toHaveCount(1);
});

for (const signal of ["deviceChange", "trackEnd"] as const) {
  test(`recovers from ${signal} during playback and retains conversation`, async ({ page }) => {
    const { converse, startVoice, status, closed } = await mockVoice(page);
    const conversation = page.getByRole("list", { name: "Conversation" });
    await startVoice();
    await converse();
    await expect(status).toHaveText("Speaking");
    await page.evaluate((event) => {
      (window as unknown as { voiceFixture: Fixture }).voiceFixture[event]();
    }, signal);
    await expect(status).toContainText("Select Start voice");
    await expect(conversation.getByRole("listitem")).toHaveCount(2);
    await expect.poll(closed).toBe(1);
    expect(await page.evaluate(() => (
      window as unknown as { voiceFixture: Fixture }
    ).voiceFixture.tracks())).toEqual(["ended"]);

    await startVoice();
    await expect(conversation.getByRole("listitem")).toHaveCount(2);
    await converse();
    await expect(status).toHaveText("Speaking");
    await expect(conversation.getByRole("listitem")).toHaveCount(4);
  });
}

test("missing playback payload offers reconnect with the text answer intact", async ({ page }) => {
  const { converse, startVoice, status, closed } = await mockVoice(page, { noPlayback: true });
  await page.clock.install();
  await startVoice();
  await converse();
  await expect(status).toHaveText("Preparing playback");
  await page.clock.fastForward(9000);
  await expect(status).toContainText("Audio playback stopped responding.");
  await expect.poll(closed).toBe(1);
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Synthetic reply");
});

test("a malformed playback payload leaves voice and the text answer available", async ({ page }) => {
  const { converse, startVoice, status, closed } = await mockVoice(page, { wav: "not audio" });
  await startVoice();
  await converse();
  await expect(status).toHaveText("Playback unavailable. You can keep speaking.");
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Synthetic reply");
  expect(closed()).toBe(0);
});

test("a brief microphone mute recovers in place and a persistent mute offers reconnect", async ({ page }) => {
  const { startVoice, status, closed } = await mockVoice(page);
  await page.clock.install();
  await startVoice();
  const mute = (muted: boolean) => page.evaluate((value) => {
    (window as unknown as { voiceFixture: Fixture }).voiceFixture.setMuted(value);
  }, muted);

  await mute(true);
  await page.clock.fastForward(700);
  await mute(false);
  await page.clock.fastForward(1600);
  await expect(status).toHaveText("Listening");
  expect(closed()).toBe(0);

  await mute(true);
  await page.clock.fastForward(1600);
  await expect(status).toContainText("Microphone audio was interrupted.");
  await expect.poll(closed).toBe(1);
});


test("an answer timeout is actionable and the next turn can recover on the same socket", async ({ page }) => {
  const { converse, startVoice, status, closed } = await mockVoice(page, { failFirst: true });
  const chat = page.getByRole("list", { name: "Conversation" });
  await startVoice();
  await converse();
  await expect(status).toHaveText("OpenAI did not answer in time. Try your question again.");
  await expect(page.getByRole("list", { name: "Voice events" })).toContainText("answer failed (timeout)");
  await expect(chat.getByRole("listitem")).toHaveCount(1);
  await converse();
  await expect(status).toHaveText("Speaking");
  await expect(chat.getByRole("listitem")).toHaveCount(3);
  expect(closed()).toBe(0);
});

test("a shared-turn cancellation stops actual rendering and rejects a late duplicate frame", async ({ page }) => {
  const { startVoice, converse, status, supersede } = await mockVoice(page);
  await startVoice();
  await converse();
  await expect(status).toHaveText("Speaking");
  supersede();
  await expect(status).toHaveText("Playback stopped for a newer turn. Listening.");
  await expect.poll(() => page.evaluate(() =>
    (window as unknown as { voiceFixture: Fixture }).voiceFixture.renderStops(),
  )).toEqual([1]);
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Synthetic reply");
  await converse();
  await expect(status).toHaveText("Speaking");
});

test("microphone denial keeps history and allows another start attempt", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => { throw new DOMException("Permission denied", "NotAllowedError"); },
    });
  });
  await page.route("**/api/sessions", (route) => route.fulfill({
    json: { history: [{ role: "user", content: "Fictional retained reference" }], voice_enabled: true },
  }));
  await page.goto("/");
  const audio = page.getByRole("region", { name: "Voice support" });
  await audio.getByRole("button", { name: "Start voice" }).click();
  await expect(audio.getByRole("status")).toContainText("Microphone permission denied");
  await expect(audio.getByRole("button", { name: "Start voice" })).toBeEnabled();
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Fictional retained reference");
});
