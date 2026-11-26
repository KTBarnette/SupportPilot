import { expect, test } from "@playwright/test";

test("mocked voice shows waveform, captions, and cancels playback on new speech", async ({ page }) => {
  await page.addInitScript(() => {
    let amplitude: GainNode;
    let stopped = 0;
    Object.defineProperty(window, "voiceFixture", {
      value: {
        setLevel: (level: number) => { amplitude.gain.value = level; },
        stopped: () => stopped,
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
        return target.stream;
      },
    });
    Object.defineProperty(window, "SpeechSynthesisUtterance", { value: class {} });
    Object.defineProperties(window.speechSynthesis, {
      getVoices: { value: () => [{ lang: "en-US", localService: true }] },
      speak: { value: () => {} },
      cancel: { value: () => { stopped++; } },
    });
  });

  await page.route("**/api/sessions", (route) => route.fulfill({ json: { history: [] } }));
  let generation = 0;
  await page.routeWebSocket("**/api/voice", (socket) => {
    const emit = (type: string, text: string) => socket.send(JSON.stringify({ type, generation, text }));
    socket.send(JSON.stringify({ type: "ready", history: [] }));
    socket.onMessage((message) => {
      if (message === "start") {
        generation++;
        emit("partial", "Synthetic caption");
      } else if (message === "commit") {
        emit("final", "Synthetic transcript");
        emit("answer", "Synthetic reply");
      }
    });
  });

  const level = (value: number) => page.evaluate((gain) => {
    (window as unknown as { voiceFixture: { setLevel: (n: number) => void } }).voiceFixture.setLevel(gain);
  }, value);

  await page.goto("/");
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
