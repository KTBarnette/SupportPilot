import { expect, test } from "@playwright/test";

test("the production export and database readiness share an origin", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "SupportPilot" })).toBeVisible();

  const response = await page.request.get("/api/ready");
  await expect(response).toBeOK();
  expect(await response.json()).toEqual({ status: "ready" });
});

test("default Compose denies live voice without a provider credential", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Start voice" }).click();
  await expect(page.getByRole("status")).toHaveText("Live voice is disabled.");
});
