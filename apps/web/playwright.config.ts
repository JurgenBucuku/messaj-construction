import { defineConfig } from "@playwright/test";

/** Browser tests run against an isolated, fictional e2e stack (see docs/implementation-status.md). */
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 90000,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:13102",
    viewport: { width: 1360, height: 900 },
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE },
  },
});
