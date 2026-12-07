import { defineConfig, devices } from "@playwright/test";

/**
 * NOTE: Chromium browser binaries could not be downloaded in the sandbox
 * this project was built in (the Playwright CDN download is outside the
 * allowed network egress — the same restriction that blocked spaCy model
 * downloads and live Gemini API calls elsewhere in this project). These
 * specs are written and structurally correct against the actual component
 * selectors in src/, but have NOT been executed end-to-end in this
 * environment. Run `npx playwright install chromium` in a normal dev/CI
 * environment, then `npm run test:e2e`.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 30000,
  retries: 1,
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://localhost:5173",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
  webServer: {
    command: "npm run dev",
    url: "http://localhost:5173",
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
  },
});
