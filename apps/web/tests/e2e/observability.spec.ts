import { expect, test } from "@playwright/test";

test.skip(process.env.SUPPORTPILOT_BASE_URL !== "http://127.0.0.1:22765", "Uses the isolated M6 recovery adapter.");

test("retries a recoverable reply once and displays redacted metrics", async ({ page }) => {
  await page.goto("/");
  const input = page.getByLabel("Message", { exact: true });
  const send = page.getByRole("button", { name: "Send", exact: true });
  const marker = "browser rate first M6_BROWSER_PRIVATE_PROMPT";
  await input.fill(marker);
  await send.click();
  await expect(page.getByText(/rate limiting answers/)).toBeVisible();
  const retry = page.getByRole("button", { name: "Retry reply" });
  await expect(retry).toBeEnabled();
  await retry.click();
  const history = page.getByRole("list", { name: "Conversation" });
  await expect(history).toContainText("Recovered synthetic answer.");
  await expect(history.getByText(marker, { exact: true })).toHaveCount(1);
  await expect(retry).toHaveCount(0);
  await page.getByText("Turn diagnostics", { exact: true }).click();
  const trace = page.getByRole("region", { name: /Trace for chat turn/ }).first();
  await expect(trace).toContainText("100 input and 20 output tokens (provider reported)");
  await expect(trace).toContainText("Estimated text generation cost $0.000013000");
  await expect(trace).toContainText("canonical support v1");
  await expect(trace).not.toContainText(marker);
  await expect(trace).toContainText("measured");
  await page.reload();
  await page.getByText("Turn diagnostics", { exact: true }).click();
  await expect(trace).toContainText("100 input and 20 output tokens");
});
