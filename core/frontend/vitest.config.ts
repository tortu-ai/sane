import path from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

import { storybookTest } from "@storybook/addon-vitest/vitest-plugin";

import { playwright } from "@vitest/browser-playwright";

const dirname =
  typeof __dirname !== "undefined" ? __dirname : path.dirname(fileURLToPath(import.meta.url));

/**
 * Vitest projects for the sane-core console.
 *
 *  - `unit`  : plain node-environment tests (token hex fidelity, Button
 *              conformance, API client, auth store). No browser, dependency-light — this is what CI
 *              runs (`pnpm test:unit`).
 *  - `storybook`: play-function / a11y tests over the co-located stories, run
 *              in a headless Chromium via Playwright. Scaffolded here; run
 *              locally with `pnpm test:storybook` (needs `playwright install`).
 */
export default defineConfig({
  test: {
    projects: [
      {
        resolve: {
          alias: { "@": dirname },
        },
        // tsconfig keeps JSX as-is for Next; unit tests that render a
        // component to static markup need it compiled.
        oxc: { jsx: { runtime: "automatic" } },
        test: {
          name: "unit",
          environment: "node",
          include: ["test/**/*.test.ts"],
        },
      },
      {
        extends: true,
        plugins: [
          storybookTest({ configDir: path.join(dirname, ".storybook") }),
        ],
        test: {
          name: "storybook",
          browser: {
            enabled: true,
            headless: true,
            provider: playwright({}),
            instances: [{ browser: "chromium" }],
          },
        },
      },
    ],
  },
});
