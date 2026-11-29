import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";

test.skip(process.env.SUPPORTPILOT_BASE_URL !== "http://127.0.0.1:21765", "Uses the credential-free M5 voice fixture.");

async function send(page: Page, text: string) {
  await page.getByLabel("Message", { exact: true }).fill(text);
  await page.getByRole("button", { name: "Send", exact: true }).click();
}

test("shares grounded contract and action state through a real voice socket and AudioWorklet", async ({ page }) => {
  const screenshots = process.env.SUPPORTPILOT_SCREENSHOTS;
  if (screenshots) await page.setViewportSize({ width: 1440, height: 1000 });
  await page.addInitScript(() => {
    Object.defineProperty(navigator.mediaDevices, "getUserMedia", {
      value: async () => {
        const context = new AudioContext();
        const target = context.createMediaStreamDestination();
        const tone = context.createOscillator();
        const volume = context.createGain();
        volume.gain.value = 0;
        tone.frequency.value = 943;
        tone.connect(volume).connect(target);
        tone.start();
        await context.resume();
        Object.assign(window, { voiceStimulus: (level: number) => { volume.gain.value = level; } });
        return target.stream;
      },
    });
  });
  await page.goto("/");
  const panel = page.getByRole("region", { name: "Synthetic upgrade requests" });
  const history = page.getByRole("list", { name: "Conversation" });
  await expect(panel).toBeVisible();
  await send(page, "Can I move to Enterprise, and what fee applies?");
  await expect(history).toContainText("Verify your synthetic workspace");
  await page.getByLabel("Synthetic workspace alias").fill("pro-fee");
  await page.getByLabel("Demo verification code").fill("DEMO-02-ONLY");
  await page.getByRole("button", { name: "Verify workspace" }).click();
  await expect(panel).toContainText("Workspace verified.");
  await send(page, "Can I move to Enterprise, and what fee applies?");
  const quote = page.getByRole("region", { name: "Pending upgrade quote" });
  await expect(quote).toContainText("$90.00");
  await expect(quote.getByRole("list", { name: "Quote sources" }).getByRole("listitem")).toHaveCount(3);

  const stimulus = (level: number) => page.evaluate((value) =>
    (window as unknown as { voiceStimulus: (n: number) => void }).voiceStimulus(value), level);
  const audio = page.getByRole("region", { name: "Voice support" });
  const status = audio.getByRole("status");
  const speak = async (capture = false) => {
    await stimulus(0.24);
    await expect(status).toHaveText("Recording");
    await expect(audio.getByText(/What early termina|Can I move to Ente|Yes\./).last()).toBeVisible();
    if (capture && screenshots) {
      await audio.evaluate((element) => element.scrollIntoView({ block: "center" }));
      await page.screenshot({ path: join(screenshots, "05-voice-transcript.png"), animations: "disabled" });
    }
    await stimulus(0);
  };
  await page.getByRole("button", { name: "Start voice" }).click();
  await expect(status).toHaveText("Listening");
  await speak(true);
  await expect(history).toContainText(/estimated.*\$90\.00/i);
  await expect(history.getByRole("list", { name: "Sources" })).toContainText("Verified synthetic agreement");
  await expect(status).toHaveText("Speaking");
  await speak();
  await expect(audio.getByText("Interrupted by speech.")).toBeVisible();
  await expect(audio.getByText("Subscription running", { exact: true })).toBeVisible();
  await expect(status).toHaveText("Speaking");
  await expect(quote).toContainText("$90.00");
  await speak();
  await expect(history.getByText("Yes.", { exact: true })).toBeVisible();
  await expect(panel.getByRole("list", { name: "Upgrade receipts" })).toHaveCount(0);
  await page.getByRole("button", { name: "Confirm simulated request" }).click();
  const receipt = panel.getByRole("list", { name: "Upgrade receipts" }).getByRole("listitem");
  await expect(receipt).toHaveCount(1);
  const recorded = await receipt.textContent();
  await page.getByText("Latest voice timing", { exact: true }).click();
  for (const label of ["Commit to final transcript", "Agent response", "Local synthesis", "Speech onset to render stop"]) {
    await expect(page.locator("dt").filter({ hasText: label }).locator("..")).toContainText(/\d+ ms measured/);
  }
  await send(page, "What is my upgrade receipt?");
  await expect(history).toContainText("Its receipt is visible in the upgrade panel");
  await page.reload();
  await expect(receipt).toHaveText(recorded!);
  await expect(history).toContainText("What early termination fee applies under my verified contract?");
});
