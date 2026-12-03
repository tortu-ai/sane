// SPDX-License-Identifier: Apache-2.0
/**
 * Accessibility gate for sane-core's own screens.
 *
 * Every page below is scanned by axe-core with the WCAG 2.0 and 2.1 A and AA
 * rules, in the light and the dark theme, and any violation fails the test.
 * WCAG AA is the release gate; AAA is the goal (core/docs/ACCESSIBILITY.md).
 *
 * There are no exceptions. If one is ever needed (a design call nobody has
 * made yet), scope it to one rule on one selector with `.exclude()` or
 * `.disableRules()` on that page only, with a comment saying why and who
 * owns the decision, and call it out in the pull request.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page, type TestInfo } from "@playwright/test";

import { storageStatePath } from "./env";

const WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const THEMES = ["light", "dark"] as const;

/** Keeps the run hermetic: nothing leaves localhost (Gravatar, for one). */
async function stayLocal(page: Page) {
  await page.route(/^https?:\/\/(?!localhost[:/]|127\.0\.0\.1[:/])/, (route) =>
    route.abort("blockedbyclient"),
  );
}

/** Checks the theme next-themes applied matches the emulated color scheme. */
async function expectTheme(page: Page, theme: (typeof THEMES)[number]) {
  const html = page.locator("html");
  if (theme === "dark") await expect(html).toHaveClass(/\bdark\b/);
  else await expect(html).not.toHaveClass(/\bdark\b/);
}

async function expectNoViolations(page: Page, testInfo: TestInfo, label: string) {
  await page.waitForLoadState("networkidle");
  const results = await new AxeBuilder({ page }).withTags(WCAG_TAGS).analyze();
  if (results.violations.length > 0) {
    await testInfo.attach(`axe-${label}.json`, {
      body: JSON.stringify(results.violations, null, 2),
      contentType: "application/json",
    });
  }
  const found = results.violations.map((v) => ({
    rule: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.map((n) => ({
      target: n.target.join(" "),
      summary: n.failureSummary,
    })),
  }));
  expect(found, `axe found WCAG A/AA violations on ${label}`).toEqual([]);
}

for (const theme of THEMES) {
  test.describe(`signed out, ${theme}`, () => {
    test.use({ colorScheme: theme });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
    });

    test("login", async ({ page }, testInfo) => {
      await page.goto("/login");
      await expect(page.getByLabel("Email me a sign-in link")).toBeVisible();
      await expect(page.getByLabel("Password")).toBeVisible();
      await expectTheme(page, theme);
      await expectNoViolations(page, testInfo, "login");
    });

    test("login, create an account", async ({ page }, testInfo) => {
      await page.goto("/login");
      await page.getByRole("button", { name: "Create an account" }).click();
      await expect(page.getByRole("button", { name: "Create account" })).toBeVisible();
      await expectNoViolations(page, testInfo, "login-register");
    });

    test("check your email", async ({ page }, testInfo) => {
      await page.goto("/auth/check-email");
      await expect(page.getByRole("link", { name: "Back to sign in" })).toBeVisible();
      await expectTheme(page, theme);
      await expectNoViolations(page, testInfo, "check-email");
    });

    test("verify, no token", async ({ page }, testInfo) => {
      await page.goto("/auth/verify");
      await expect(page.getByText("No sign-in link found")).toBeVisible();
      await expectNoViolations(page, testInfo, "verify-missing-token");
    });

    test("verify, used or expired link", async ({ page }, testInfo) => {
      await page.goto("/auth/verify?token=not-a-real-token");
      await expect(page.getByText("That link can no longer be used")).toBeVisible();
      await expect(page.getByLabel("Email")).toBeVisible();
      await expectNoViolations(page, testInfo, "verify-refused");
    });
  });

  test.describe(`signed in, ${theme}`, () => {
    test.use({ colorScheme: theme, storageState: storageStatePath });

    test.beforeEach(async ({ page }) => {
      await stayLocal(page);
    });

    test("home, with the group switcher", async ({ page }, testInfo) => {
      await page.goto("/dashboard");
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      const switcher = page.getByLabel("Group", { exact: true });
      await expect(switcher).toBeVisible();
      await expect(switcher).toHaveValue(/.+/);
      await expectTheme(page, theme);
      await expectNoViolations(page, testInfo, "dashboard");
    });

    test("home, a module opened in the sidebar", async ({ page }, testInfo) => {
      await page.goto("/dashboard");
      await page.getByRole("button", { name: "Expand Quarry" }).click();
      await expect(page.getByRole("button", { name: "Collapse Quarry" })).toBeVisible();
      await expectNoViolations(page, testInfo, "dashboard-module-open");
    });

    test("account and profile", async ({ page }, testInfo) => {
      await page.goto("/account");
      await expect(page.getByRole("heading", { name: "Account", level: 1 })).toBeVisible();
      await expect(page.getByLabel("Email")).toHaveValue("a11y-admin@example.com");
      await expect(page.getByRole("button", { name: "System" })).toBeVisible();
      await expectTheme(page, theme);
      await expectNoViolations(page, testInfo, "account");
    });

    const SETTINGS_SECTIONS = [
      "Modules",
      "Connections",
      "Domains",
      "Appearance",
      "Security",
      "System",
      // Admin only: the user from global-setup.ts is a Sane admin.
      "Developer Tools",
    ];

    for (const section of SETTINGS_SECTIONS) {
      test(`settings, ${section}`, async ({ page }, testInfo) => {
        await page.goto("/settings");
        const nav = page.getByRole("navigation", { name: "Settings sections" });
        await nav.getByRole("button", { name: section }).click();
        await expect(page.getByRole("heading", { name: section, level: 2 })).toBeVisible();
        if (section === "Developer Tools") {
          await expect(page.getByRole("switch", { name: "Enable developer tools" })).toBeVisible();
        }
        await expectNoViolations(page, testInfo, `settings-${section}`);
      });
    }
  });
}
