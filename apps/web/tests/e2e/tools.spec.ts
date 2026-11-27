import { expect, test, type Page } from "@playwright/test";

test.skip(process.env.SUPPORTPILOT_BASE_URL !== "http://127.0.0.1:20765", "Uses the credential-free M4 tool stack.");

async function send(page: Page, value: string) {
  await page.getByLabel("Message", { exact: true }).fill(value);
  await page.getByRole("button", { name: "Send", exact: true }).click();
}

test("shows real tool progress, a grounded $90 quote and one durable simulated receipt", async ({ page }) => {
  await page.goto("/");
  const panel = page.getByRole("region", { name: "Synthetic upgrade requests" });
  await expect(panel).toBeVisible();
  await send(page, "Can I move to Enterprise, and what fee applies?");
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Verify your synthetic workspace");
  await page.getByLabel("Synthetic workspace alias").fill("pro-fee");
  await page.getByLabel("Demo verification code").fill("DEMO-02-ONLY");
  await page.getByRole("button", { name: "Verify workspace" }).click();
  await expect(panel).toContainText("Workspace verified.");
  await send(page, "Can I move to Enterprise, and what fee applies?");
  await expect(panel.getByText("Subscription running", { exact: true })).toBeVisible();
  const quote = page.getByRole("region", { name: "Pending upgrade quote" });
  await expect(quote).toContainText("$90.00");
  await expect(quote.getByRole("list", { name: "Quote sources" }).getByRole("listitem")).toHaveCount(3);
  await send(page, "Yes.");
  await expect(quote).toBeVisible();
  await expect(page.getByRole("list", { name: "Upgrade receipts" })).toHaveCount(0);
  await page.reload();
  await expect(quote).toContainText("$90.00");
  await page.getByRole("button", { name: "Confirm simulated request" }).click();
  const receipts = page.getByRole("list", { name: "Upgrade receipts" }).getByRole("listitem");
  await expect(receipts).toHaveCount(1);
  const visible = await receipts.first().textContent();
  expect(visible).toContain("$90.00");
  await page.reload();
  await expect(receipts).toHaveText(visible!);
  await expect(quote).toHaveCount(0);
  await send(page, "What is my upgrade receipt?");
  await expect(page.getByRole("list", { name: "Conversation" })).toContainText("Its receipt is visible in the upgrade panel");
});
