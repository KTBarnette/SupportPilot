import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  forbidOnly: Boolean(process.env.CI),
  use: {
    baseURL: process.env.SUPPORTPILOT_BASE_URL ?? "http://127.0.0.1:8765",
    ignoreHTTPSErrors: process.env.SUPPORTPILOT_BASE_URL === "https://localhost:23765",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
