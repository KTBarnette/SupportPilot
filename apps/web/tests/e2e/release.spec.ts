import { expect, test, type Page } from "@playwright/test";

const origin = "https://localhost:23765";
const code = "local-only-reviewer-fixture-not-a-secret";
test.skip(process.env.SUPPORTPILOT_BASE_URL !== origin, "Uses the loopback HTTPS release profile.");

async function unlock(page: Page) {
  await page.goto("/");
  const input = page.getByLabel("Reviewer access code");
  await expect(input).toBeVisible();
  await input.fill(code);
  await input.press("Tab");
  await expect(page.getByRole("button", { name: "Unlock demo" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
}

async function send(page: Page, value: string) {
  await page.getByLabel("Message", { exact: true }).fill(value);
  await page.getByRole("button", { name: "Send", exact: true }).click();
}

test("gates admission, protects HTTPS cookies, bounds concurrent SSE and releases capacity", async ({ page, context }) => {
  const deny = await context.request.post(`${origin}/api/sessions`, { headers: { Origin: origin } });
  expect(deny.status()).toBe(401);
  const foreign = await context.request.post(`${origin}/api/sessions`, {
    headers: { Origin: "https://other.example" }, data: { reviewer_code: code },
  });
  expect(foreign.status()).toBe(403);
  await unlock(page);
  const cookies = await context.cookies();
  const session = cookies.find((item) => item.name === "__Host-supportpilot_session");
  expect(session).toMatchObject({ secure: true, httpOnly: true, sameSite: "Strict", path: "/" });
  expect(await page.evaluate(() => document.cookie)).not.toContain("supportpilot_session");
  const ready = await context.request.get(`${origin}/api/ready`);
  expect(ready.status()).toBe(200);
  expect(ready.headers()["strict-transport-security"]).toContain("max-age=");
  expect(ready.headers()["permissions-policy"]).toContain("microphone=(self)");

  const connected = await page.evaluate(() => new Promise<string>((resolve, reject) => {
    const socket = new WebSocket(new URL("/api/voice", location.href.replace(/^https/, "wss")));
    socket.onmessage = ({ data }) => { socket.close(); resolve(JSON.parse(data).type); };
    socket.onerror = () => reject(new Error("Release audio handshake failed"));
  }));
  expect(connected).toBe("ready");

  const statuses = await page.evaluate(async () => {
    const handles = Array.from({ length: 5 }, () => new AbortController());
    try {
      const replies = await Promise.all(handles.map((handle) => fetch("/api/events", { signal: handle.signal })));
      return replies.map((response) => response.status);
    } finally {
      for (const handle of handles) handle.abort();
    }
  });
  expect(statuses.filter((status) => status === 429)).toHaveLength(2);
  await expect.poll(() => page.evaluate(async () => {
    const handle = new AbortController();
    try { return (await fetch("/api/events", { signal: handle.signal })).status; }
    finally { handle.abort(); }
  })).toBe(200);
});

test("records one receipt across tabs and keeps a separate reviewer session isolated", async ({ page, context, browser }) => {
  await unlock(page);
  const tab = await context.newPage();
  await tab.goto("/");
  await expect(tab.getByText("Connected", { exact: true })).toBeVisible();
  await page.getByLabel("Synthetic workspace alias").fill("pro-fee");
  await page.getByLabel("Demo verification code").fill("DEMO-02-ONLY");
  await page.getByRole("button", { name: "Verify workspace" }).click();
  await expect(page.getByText(/Workspace verified/)).toBeVisible();
  await send(page, "Can I move to Enterprise, and what fee applies?");
  const quote = page.getByRole("region", { name: "Pending upgrade quote" });
  await expect(quote).toContainText("$90.00");
  await expect(quote.getByRole("button", { name: "Confirm simulated request" })).toHaveAccessibleName("Confirm simulated request");
  const snapshot = await context.request.post(`${origin}/api/sessions`, { headers: { Origin: origin } });
  const confirmationId = (await snapshot.json()).confirmation.confirmation_id;
  const accept = `${origin}/api/confirmations/${confirmationId}/accept`;
  const other = await browser.newContext({ ignoreHTTPSErrors: true });
  try {
    const external = await other.newPage();
    await unlock(external);
    const denied = await other.request.post(accept, { headers: { Origin: origin }, data: { decision: "accept" } });
    expect(denied.status()).toBe(404);
    const posted = await Promise.all([
      context.request.post(accept, { headers: { Origin: origin }, data: { decision: "accept" } }),
      tab.request.post(accept, { headers: { Origin: origin }, data: { decision: "accept" } }),
    ]);
    const results = await Promise.all(posted.map(async (response) => {
      expect(response.status()).toBe(200);
      return response.json();
    }));
    expect(results[0].receipt).toEqual(results[1].receipt);
    await page.reload();
    await expect(page.getByRole("list", { name: "Upgrade receipts" }).getByRole("listitem")).toHaveCount(1);
    await expect(external.getByRole("list", { name: "Upgrade receipts" })).toHaveCount(0);
  } finally {
    await other.close();
  }
});
