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

test("opens a top-level reload when session bootstrap cannot reach the app", async ({ page }) => {
  await page.route("**/api/sessions", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByText(/If your sign-in expired, reload the page/).first()).toBeVisible();
  await page.unroute("**/api/sessions");
  await Promise.all([
    page.waitForEvent("framenavigated", { predicate: (frame) => frame === page.mainFrame() }),
    page.getByRole("button", { name: "Reload page", exact: true }).click(),
  ]);
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
});

test("distinguishes a rejected reviewer code from an unavailable login", async ({ page }) => {
  let status = 401;
  await page.route("**/api/sessions", (route) => {
    if (status === 0) return route.abort();
    return route.fulfill({ status, json: {} });
  });
  await page.goto("/");
  const code = page.getByLabel("Reviewer access code");
  const unlock = page.getByRole("button", { name: "Unlock demo" });
  const reload = page.getByRole("button", { name: "Reload page", exact: true });
  const notice = page.getByRole("region", { name: "Reviewer access" }).getByRole("alert");
  await code.fill("synthetic-code");
  await unlock.click();
  await expect(notice).toHaveText("The reviewer code was not accepted.");
  await expect(reload).toHaveCount(0);

  status = 0;
  await code.fill("synthetic-code");
  await unlock.click();
  await expect(notice).toContainText("Reload the page to refresh your sign-in.");
  await expect(reload).toBeVisible();
});
