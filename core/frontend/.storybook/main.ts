import type { StorybookConfig } from "@storybook/nextjs-vite";

/**
 * Storybook scaffold for the sane-core console.
 *
 * Stories are co-located per component (`components/**\/*.stories.tsx`) rather
 * than in a separate top-level stories/ directory, so a story always sits next
 * to the component it documents. a11y + docs addons are on by default so every
 * primitive gets a WCAG panel and autodocs page.
 */
const config: StorybookConfig = {
  stories: ["../components/**/*.stories.@(ts|tsx)"],
  addons: [
    "@storybook/addon-a11y",
    "@storybook/addon-docs",
  ],
  framework: "@storybook/nextjs-vite",
  staticDirs: [],
};

export default config;
