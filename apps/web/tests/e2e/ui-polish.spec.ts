import { expect, test, type Page } from "@playwright/test";
import { join } from "node:path";

test.skip(process.env.SUPPORTPILOT_BASE_URL !== "http://127.0.0.1:20765", "Uses the credential-free M4 tool stack.");
test.use({ viewport: { width: 1440, height: 1000 }, reducedMotion: "reduce" });

async function capture(page: Page, filename: string) {
  const folder = process.env.SUPPORTPILOT_SCREENSHOTS;
  if (folder) await page.screenshot({ path: join(folder, filename), animations: "disabled" });
}

test("shows published sources and live execution without inventing provider metrics", async ({ page }) => {
  await page.goto("/");
  const chat = page.getByRole("region", { name: "Support chat" });
  const input = chat.getByLabel("Message", { exact: true });
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  await expect(chat.getByRole("heading", { name: "How can I help?" })).toBeVisible();
  await capture(page, "01-conversation.png");
  await page.getByText("Turn diagnostics", { exact: true }).click();
  await chat.getByRole("button", { name: "Invoice corrections" }).click();
  await expect(input).toBeFocused();
  await expect(input).toHaveValue("How many days do I have to request an invoice correction?");
  await chat.getByRole("button", { name: "Send", exact: true }).click();
  await expect(chat.getByRole("list", { name: "Sources" })).toContainText("Invoice correction requests");
  const trace = page.getByRole("region", { name: /Trace for chat turn/ });
  await expect(trace.getByText("Retrieval started", { exact: true })).toBeVisible();
  await expect(trace.getByText("Turn completed", { exact: true })).toBeVisible();
  await expect(trace.locator(".trace-metrics")).toContainText("Unavailable");
  await trace.getByText("Grounding evidence", { exact: true }).click();
  await expect(trace.getByRole("list", { name: "Trace sources" })).toContainText("Invoice correction requests");
  await expect(trace.getByText(/Retrieval scores are unavailable/)).toBeVisible();
  await capture(page, "02-grounding-and-engineering.png");

  await page.setViewportSize({ width: 390, height: 844 });
  const viewportFits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  expect(viewportFits).toBe(true);
  await expect(input).toBeVisible();
});

test("keeps confirmation explicit and ties public tool metadata to a durable receipt", async ({ page }) => {
  await page.goto("/");
  const workspace = page.getByRole("region", { name: "Synthetic upgrade requests" });
  await workspace.getByLabel("Synthetic workspace alias").fill("pro-rounding");
  await workspace.getByLabel("Demo verification code").fill("DEMO-07-ONLY");
  await workspace.getByRole("button", { name: "Verify workspace" }).click();
  await expect(workspace).toContainText("Workspace verified.");
  await page.getByText("Turn diagnostics", { exact: true }).click();
  await page.getByLabel("Message", { exact: true }).fill("Can I move to Enterprise, and what fee applies?");
  await page.getByRole("button", { name: "Send", exact: true }).click();

  const quote = page.getByRole("region", { name: "Pending upgrade quote" });
  const trace = page.getByRole("region", { name: /Trace for chat turn/ });
  await expect(quote).toContainText("Enterprise upgrade estimate");
  await expect(trace.getByText("Human confirmation required", { exact: true })).toBeVisible();
  await trace.getByText("Tools & safeguards", { exact: true }).click();
  await expect(trace.getByText(/Attempt 1 · Call ID/).first()).toBeVisible();
  await expect(trace).not.toContainText("DEMO-07-ONLY");
  await expect(workspace.getByRole("list", { name: "Upgrade receipts" })).toHaveCount(0);
  await quote.evaluate((element) => element.scrollIntoView({ block: "center" }));
  await capture(page, "03-tool-confirmation.png");
  // Commit the confirmation on the server while the browser still awaits its
  // response. The SSE receipt must survive the overlapping snapshot refresh.
  let releaseResponse!: () => void;
  const responseGate = new Promise<void>((resolve) => { releaseResponse = resolve; });
  const acceptPath = "**/api/confirmations/*/accept";
  await page.route(acceptPath, async (route) => {
    const response = await route.fetch();
    await responseGate;
    await route.fulfill({ response });
  }, { times: 1 });
  const receipt = workspace.getByRole("list", { name: "Upgrade receipts" }).getByRole("listitem");
  const confirmationResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && response.url().endsWith("/accept"));
  try {
    await quote.getByRole("button", { name: "Confirm simulated request" }).click();
    await expect(receipt).toContainText("Simulated request recorded");
  } finally {
    releaseResponse();
  }
  expect((await confirmationResponse).status()).toBe(200);
  await expect(receipt).toHaveCount(1);
  await expect(trace.getByText("Simulated request recorded", { exact: true })).toBeVisible();
  await receipt.evaluate((element) => element.scrollIntoView({ block: "center" }));
  await capture(page, "04-transaction-receipt.png");
  const receiptId = await receipt.locator("code").textContent();
  await page.reload();
  await expect(receipt.locator("code")).toHaveText(receiptId!);
  await page.getByText("Turn diagnostics", { exact: true }).click();
  await expect(trace.getByText("Simulated request recorded", { exact: true })).toBeVisible();
  await workspace.getByLabel("Synthetic workspace alias").fill("starter-flex");
  await workspace.getByLabel("Demo verification code").fill("DEMO-01-ONLY");
  await workspace.getByRole("button", { name: "Verify workspace" }).click();
  await expect(receipt).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "How can I help?" })).toBeVisible();
  await page.getByText("Turn diagnostics", { exact: true }).click();
  await expect(page.getByText("No recent turns", { exact: true })).toBeVisible();
  await expect(trace).toHaveCount(0);
});
