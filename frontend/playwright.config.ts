import { defineConfig } from "@playwright/test";

// Runs against the app started with docker compose, in practice mode.
export default defineConfig({
  testDir: "e2e", timeout: 60_000, expect: { timeout: 20_000 }, workers: 3, fullyParallel: true, reporter: "list",
  use: {
    baseURL: process.env.PINCHLORE_URL ?? "http://localhost:4310", channel: "chrome", viewport: { width: 390, height: 800 },
    actionTimeout: 15_000, trace: "retain-on-failure",
  },
});
