import { defineConfig } from "vitest/config";

/**
 * Unit tests for @tortu-ai/sane-ui: token fidelity (styles/themes.css),
 * Button conformance and the PWA shell's caching rules. Node environment,
 * no browser.
 */
export default defineConfig({
  test: {
    name: "sane-ui",
    environment: "node",
    include: ["test/**/*.test.ts"],
  },
});
