import { expect, test, type Page } from "@playwright/test";

const fixturePort = process.env.SUPPORTPILOT_M2_FIXTURE_PORT ?? "18765";
test.skip(process.env.SUPPORTPILOT_BASE_URL !== `http://127.0.0.1:${fixturePort}`, "Uses the isolated PostgreSQL provider fixture");

async function send(page: Page, value: string) {
  await page.getByLabel("Message", { exact: true }).fill(value);
  await page.getByRole("button", { name: "Send" }).click();
}

async function voiceTurn(page: Page, marker: number) {
  return page.evaluate((value) => new Promise<string>((resolve, reject) => {
    const ws = new WebSocket(location.origin.replace("http:", "ws:") + "/api/voice");
    let reply = "";
    ws.onmessage = ({ data }) => {
      const event = JSON.parse(data);
      if (event.type === "ready") {
        ws.send("start");
        const frame = new Uint8Array(4800).fill(value);
        ws.send(frame);
        ws.send(frame);
        ws.send("commit");
      } else if (event.type === "answer") {
        reply = event.text;
      } else if (event.type === "playback") {
        ws.close();
        resolve(reply);
      } else if (event.type === "error" || event.type === "turn_error") {
        ws.close();
        reject(new Error(event.message));
      }
    };
    ws.onerror = () => reject(new Error("Fixture voice socket failed"));
    ws.onclose = () => reject(new Error("Fixture voice socket closed early"));
  }), marker);
}

test("streams from the backend and shares durable history with voice in both directions", async ({ page, browser }) => {
  await page.goto("/");
  await send(page, "Remember my chat reference is amber.");
  const partial = page.getByLabel("Streaming reply");
  await expect(partial).toContainText("This is a streamed synthetic reply.");
  await expect(page.getByText("Receiving reply", { exact: true })).toBeVisible();

  // Refresh while the provider is still streaming. The server worker keeps running.
  await page.reload();
  const history = page.getByRole("list", { name: "Conversation" });
  await expect(history).toContainText("Remember my chat reference is amber.");
  await expect(history).toContainText("The chat turn completed.");
  expect(await voiceTurn(page, 1)).toBe("Your chat reference is amber.");
  expect(await voiceTurn(page, 2)).toBe("I will remember your voice reference.");
  await expect(history).toContainText("Remember my voice reference is cobalt.");
  await send(page, "What is my voice reference?");
  await expect(history).toContainText("Your voice reference is cobalt.");
  await page.reload();
  await expect(history).toContainText("Your voice reference is cobalt.");

  const other = await browser.newContext();
  try {
    const privatePage = await other.newPage();
    await privatePage.goto("/");
    await expect(privatePage.getByText("Connected", { exact: true })).toBeVisible();
    await expect(privatePage.getByRole("list", { name: "Conversation" }).getByRole("listitem")).toHaveCount(0);
    await send(privatePage, "What is my voice reference?");
    await expect(privatePage.getByRole("list", { name: "Conversation" })).toContainText("No voice reference is available.");
  } finally {
    await other.close();
  }
});

test("cancels an active reply and keeps a later turn clean", async ({ page }) => {
  await page.goto("/");
  await send(page, "cancel fixture");
  await expect(page.getByLabel("Streaming reply")).toContainText("This is a streamed synthetic reply.");
  await page.getByRole("button", { name: "Stop reply" }).click();
  await expect(page.getByText("Reply cancelled.", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Streaming reply")).toHaveCount(0);
  await send(page, "Follow-up after cancellation.");
  const history = page.getByRole("list", { name: "Conversation" });
  await expect(history).toContainText("The chat turn completed.");
  await expect(history).not.toContainText("This stale reply must never be saved.");
});

test("replays after a lost SSE connection and deduplicates a retried submission", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Connected", { exact: true })).toBeVisible();
  const result = await page.evaluate(async () => {
    const id = crypto.randomUUID();
    const init = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, text: "Fictional replay request." }),
    };
    if (!(await fetch("/api/turns", init)).ok || !(await fetch("/api/turns", init)).ok) {
      throw new Error("Both idempotent submissions should be accepted");
    }
    async function until(after: number, stopAt: string) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 5000);
      const response = await fetch("/api/events", {
        headers: { "Last-Event-ID": String(after) },
        signal: controller.signal,
      });
      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      const received: { sequence: number; type: string; payload: { text?: string; role?: string } }[] = [];
      let pending = "";
      try {
        for (;;) {
          const next = await reader.read();
          if (next.done) throw new Error("SSE stopped before the expected event");
          pending += decoder.decode(next.value, { stream: true });
          let boundary = pending.indexOf("\n\n");
          while (boundary >= 0) {
            const event = pending.slice(0, boundary).split("\n").find((line) => line.startsWith("data: "));
            pending = pending.slice(boundary + 2);
            if (event) {
              const data = JSON.parse(event.slice(6));
              received.push(data);
              if (data.type === stopAt) return received;
            }
            boundary = pending.indexOf("\n\n");
          }
        }
      } finally {
        clearTimeout(timer);
        controller.abort();
      }
    }

    const first = await until(0, "delta");
    const after = first.at(-1)!.sequence;
    const next = await until(after, "completed");
    return {
      newEventsOnly: next.every((event) => event.sequence > after),
      userMessages: [...first, ...next].filter((event) =>
        event.type === "message" && event.payload.role === "user").length,
      replayedSecondDelta: next.some((event) => event.type === "delta" && event.payload.text === "The chat turn completed."),
    };
  });
  expect(result).toEqual({ newEventsOnly: true, userMessages: 1, replayedSecondDelta: true });
});

test("a new voice turn supersedes an active chat draft without committing stale text", async ({ page }) => {
  await page.goto("/");
  await send(page, "Remember my chat reference is amber. cancel fixture");
  await expect(page.getByLabel("Streaming reply")).toContainText("This is a streamed synthetic reply.");
  expect(await voiceTurn(page, 1)).toBe("Your chat reference is amber.");
  await expect(page.getByLabel("Streaming reply")).toHaveCount(0);
  await expect(page.getByText("Your chat reference is amber.", { exact: true })).toBeVisible();
  await expect(page.getByText("This stale reply must never be saved.")).toHaveCount(0);
});

for (const queued of [false, true]) {
  test(`cross-tab chat retires ${queued ? "queued" : "still-synthesizing"} voice playback`, async ({ page, context }) => {
    await page.goto("/");
    await expect(page.getByText("Connected", { exact: true })).toBeVisible();
    const tab = await context.newPage();
    await tab.goto("/");
    await expect(tab.getByText("Connected", { exact: true })).toBeVisible();
    const received = await page.evaluateHandle((marker) => {
      const events: string[] = [];
      const socket = new WebSocket(location.origin.replace("http:", "ws:") + "/api/voice");
      socket.onmessage = ({ data }) => {
        const event = JSON.parse(data);
        events.push(event.type);
        if (event.type === "ready") {
          socket.send("start");
          const frame = new Uint8Array(4800).fill(marker);
          socket.send(frame);
          socket.send(frame);
          socket.send("commit");
        }
      };
      return { events, socket };
    }, queued ? 2 : 3);
    await expect.poll(() => received.evaluate((state) => state.events)).toContain(queued ? "playback" : "answer");
    await send(tab, "Open a newer chat turn in this tab.");
    await expect.poll(() => received.evaluate((state) => state.events)).toContain("playback_cancelled");
    const journal = await received.evaluate(({ events, socket }) => { socket.close(); return events; });
    expect(journal.filter((type) => type === "answer")).toHaveLength(1);
    expect(journal.filter((type) => type === "playback")).toHaveLength(queued ? 1 : 0);
    const history = tab.getByRole("list", { name: "Conversation" });
    await expect(history).toContainText("The chat turn completed.");
    await expect(history.getByText(queued ? "I will remember your voice reference." : "This fixture waits before playback.", { exact: true })).toHaveCount(1);
  });
}
