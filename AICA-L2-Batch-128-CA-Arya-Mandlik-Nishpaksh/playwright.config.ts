import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end journeys (DEVELOPMENT_PLAN §9, Phase 6). They click through the real app in a
 * browser, against a local Supabase stack loaded with the demo firm. See README → End-to-end tests.
 * The journeys change the demo data, so run them on a fresh local database, never on the live app.
 *
 * Playwright starts a stand-in for Microsoft Graph (tests/e2e/mock-graph.mjs) and the built app
 * (`npm run build` first) with fake Entra settings that point at it, so nothing reaches Microsoft.
 */
const MOCK = "http://127.0.0.1:4010";

export default defineConfig({
  testDir: "tests/e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    viewport: { width: 1440, height: 900 },
    trace: "off",
    screenshot: "only-on-failure",
  },
  webServer: [
    { command: "node tests/e2e/mock-graph.mjs", url: `${MOCK}/__sent`, reuseExistingServer: false },
    {
      command: "npx next start -p 3000",
      url: "http://localhost:3000/login",
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        ENTRA_TENANT_ID: "e2e-tenant", ENTRA_CLIENT_ID: "e2e-client", ENTRA_CLIENT_SECRET: "e2e-not-a-secret",
        E2E_GRAPH_URL: MOCK, E2E_LOGIN_URL: MOCK,
      },
    },
  ],
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
});
