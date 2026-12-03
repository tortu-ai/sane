// SPDX-License-Identifier: Apache-2.0
/**
 * Accessibility gate: Playwright + axe-core at WCAG 2.1 A and AA.
 *
 * `pnpm test:a11y` (after `pnpm build`) starts two servers and runs
 * a11y.spec.ts, and headers.spec.ts (security headers, CSP and sign-in forms
 * on the same production build), against them:
 *
 *  - the API: start-backend.sh, sane-core on a fresh Postgres database with
 *    ENV=test and throwaway values (see env.ts);
 *  - the screens: `next start` on the production build, which proxies /api/*
 *    to the API.
 *
 * global-setup.ts signs a user up through the ordinary password sign-up,
 * makes them a Sane admin with the operator CLI and saves the session for
 * the signed-in pages. See core/docs/ACCESSIBILITY.md.
 */
import { defineConfig, devices } from "@playwright/test";

import { apiPort, apiUrl, backendEnv, frontendDir, webPort, webUrl } from "./env";

export default defineConfig({
  testDir: ".",
  testMatch: ["a11y.spec.ts", "headers.spec.ts"],
  globalSetup: "./global-setup.ts",
  outputDir: "../test-results/a11y",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  workers: process.env.CI ? 2 : undefined,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  use: {
    baseURL: webUrl,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "bash e2e/start-backend.sh",
      cwd: frontendDir,
      url: `http://127.0.0.1:${apiPort}/api/v1/auth/providers`,
      env: backendEnv,
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      command: `pnpm exec next start -p ${webPort}`,
      cwd: frontendDir,
      url: `${webUrl}/login`,
      env: { NEXT_TELEMETRY_DISABLED: "1", NEXT_PUBLIC_API_URL: apiUrl },
      reuseExistingServer: false,
      timeout: 120_000,
      stdout: "ignore",
      stderr: "pipe",
    },
  ],
});
