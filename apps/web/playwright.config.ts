import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL: process.env.SUPPORTPILOT_BASE_URL ?? "http://127.0.0.1:8765" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
