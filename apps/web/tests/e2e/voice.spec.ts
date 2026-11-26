import { expect, test, type Page } from "@playwright/test";

async function mockVoice(page: Page) {
  await page.addInitScript(() => {
    let amplitude: GainNode;
    let stopped = 0;
    const tracks: MediaStreamTrack[] = [];
    let utterance: SpeechSynthesisUtterance;
    let firstEnd: (() => void) | undefined;
    Object.defineProperty(window, "voiceFixture", {
      value: {
        setLevel: (level: number) => { amplitude.gain.value = level; },
        stopped: () => stopped,
        tracks: () => tracks.map((track) => track.readyState),
        deviceChange: () => navigator.mediaDevices.dispatchEvent(new Event("devicechange")),
        trackEnd: () => tracks.at(-1)?.dispatchEvent(new Event("ended")),
        setMuted: (muted: boolean) => {
          const track = tracks.at(-1)!;
          Object.defineProperty(track, "muted", { value: muted, configurable: true });
          track.dispatchEvent(new Event(muted ? "mute" : "unmute"));
        },
        hardwareError: () => {
          utterance.onerror?.({ error: "audio-hardware" } as SpeechSynthesisErrorEvent);
        },
        lateEnd: () => firstEnd?.(),
      },
    });
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => {
        const context = new AudioContext();
        const oscillator = context.createOscillator();
        const target = context.createMediaStreamDestination();
        amplitude = context.createGain();
        amplitude.gain.value = 0;
        oscillator.connect(amplitude).connect(target);
        oscillator.start();
        await context.resume();
        tracks.push(...target.stream.getAudioTracks());
        return target.stream;
      },
    });
    Object.defineProperty(window, "SpeechSynthesisUtterance", { value: class {} });
    Object.defineProperties(window.speechSynthesis, {
      getVoices: { value: () => [{ lang: "en-US", localService: true }] },
      speak: { value: (next: SpeechSynthesisUtterance) => {
        utterance = next;
        const onend = next.onend;
        firstEnd ??= () => onend?.call(next, {} as SpeechSynthesisEvent);
        next.onstart?.({} as SpeechSynthesisEvent);
      } },
      cancel: { value: () => { stopped++; } },
    });
  });

  const history: { role: string; content: string }[] = [];
  await page.route("**/api/sessions", (route) => route.fulfill({ json: { history } }));
  let closed = 0;
  await page.routeWebSocket("**/api/voice", (socket) => {
    const emit = (type: string, text: string) => socket.send(JSON.stringify({ type, generation, text }));
    let generation = 0;
    socket.send(JSON.stringify({ type: "ready", history }));
    socket.onClose(() => { closed++; });
    socket.onMessage((message) => {
      if (message === "start") {
        generation++;
        emit("partial", "Synthetic caption");
      } else if (message === "commit") {
        history.push(
          { role: "user", content: "Synthetic transcript" },
          { role: "assistant", content: "Synthetic reply" },
        );
        emit("final", "Synthetic transcript");
        emit("answer", "Synthetic reply");
      }
    });
  });

  const level = (value: number) => page.evaluate((gain) => {
    (window as unknown as { voiceFixture: { setLevel: (n: number) => void } }).voiceFixture.setLevel(gain);
  }, value);

  await page.goto("/");
  return { level, closed: () => closed };
}

type Fixture = {
  deviceChange: () => void;
  trackEnd: () => void;
  setMuted: (muted: boolean) => void;
  hardwareError: () => void;
  lateEnd: () => void;
  tracks: () => string[];
  stopped: () => number;
};

test("mocked voice shows waveform, captions, and cancels playback on new speech", async ({ page }) => {
  const { level } = await mockVoice(page);
  await page.getByRole("button", { name: "Start voice" }).click();
  await expect(page.getByRole("status")).toHaveText("Listening");
  await level(0.2);
  await expect(page.getByLabel("Live caption")).toHaveText("Synthetic caption");
  const waveform = page.getByRole("img", { name: "Microphone waveform" });
  await expect.poll(() => waveform.locator("span").evaluateAll(
    (bars) => bars.some((bar) => (bar as HTMLElement).offsetHeight > 4),
  )).toBe(true);
  await level(0);
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Synthetic reply");
  await expect(page.getByRole("status")).toHaveText("Speaking");
  await level(0.2);
  await expect(page.getByText(/Playback cancel call after detection/)).toBeVisible();
  expect(await page.evaluate(() => (
    window as unknown as { voiceFixture: { stopped: () => number } }
  ).voiceFixture.stopped())).toBe(1);
  await page.getByRole("button", { name: "Stop voice" }).click();
  await expect(page.getByRole("status")).toHaveText("Voice off");
});


for (const signal of ["deviceChange", "trackEnd", "hardwareError", "noPlaybackEnd"] as const) {
  test(`recovers from ${signal} during playback and retains conversation`, async ({ page }) => {
    const { level, closed } = await mockVoice(page);
    if (signal === "noPlaybackEnd") await page.clock.install();
    const status = page.getByRole("status");
    const start = page.getByRole("button", { name: "Start voice" });
    const conversation = page.getByRole("list", { name: "Conversation" });
    await start.click();
    await expect(status).toHaveText("Listening");
    await level(0.2);
    await expect(status).toHaveText("Recording");
    await level(0);
    await expect(status).toHaveText("Speaking");

    if (signal === "noPlaybackEnd") {
      await page.clock.fastForward(46_000);
    } else {
      await page.evaluate((event) => {
        (window as unknown as { voiceFixture: Fixture }).voiceFixture[event]();
      }, signal);
    }
    await expect(status).toContainText("Select Start voice");
    await expect(conversation.getByRole("listitem")).toHaveCount(2);
    await expect.poll(closed).toBe(1);
    expect(await page.evaluate(() => {
      const fixture = (window as unknown as { voiceFixture: Fixture }).voiceFixture;
      return { tracks: fixture.tracks(), cancellations: fixture.stopped() };
    })).toEqual({ tracks: ["ended"], cancellations: 1 });

    await start.click();
    await expect(status).toHaveText("Listening");
    await expect(conversation.getByRole("listitem")).toHaveCount(2);
    await level(0.2);
    await expect(status).toHaveText("Recording");
    await level(0);
    await expect(status).toHaveText("Speaking");
    await page.evaluate(() => (window as unknown as { voiceFixture: Fixture }).voiceFixture.lateEnd());
    await expect(status).toHaveText("Speaking");
    await expect(conversation.getByRole("listitem")).toHaveCount(4);
  });
}


test("a brief microphone mute recovers in place and a persistent mute offers reconnect", async ({ page }) => {
  const { closed } = await mockVoice(page);
  await page.clock.install();
  await page.getByRole("button", { name: "Start voice" }).click();
  const status = page.getByRole("status");
  await expect(status).toHaveText("Listening");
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
