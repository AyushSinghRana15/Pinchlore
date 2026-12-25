import { defineConfig } from "@playwright/test";

// Runs against the app started with docker compose, in practice mode.
export default defineConfig({
  testDir: "e2e", timeout: 60_000, expect: { timeout: 20_000 }, workers: 3, fullyParallel: true, reporter: "list",
  projects: [
    { name: "phone", testMatch: "journey.spec.ts", use: { viewport: { width: 390, height: 800 } } },
    { name: "laptop", testMatch: "journey.spec.ts", grep: /a filmed recipe/, use: { viewport: { width: 1360, height: 850 } } },
    { name: "website", testMatch: "website.spec.ts" },
  ],
  use: {
    baseURL: process.env.PINCHLORE_URL ?? "http://localhost:4310", channel: "chrome",
    actionTimeout: 15_000, trace: "retain-on-failure",
  },
});
