// SPDX-License-Identifier: Apache-2.0
/**
 * Security headers and sign-in forms, on the production build.
 *
 * Runs with the accessibility suite (same servers, same signed-in session;
 * see playwright.config.ts). It checks what ZAP's baseline scan looks for:
 *
 *  - every page carries a Content-Security-Policy with a fresh nonce, every
 *    script Next renders carries that nonce, and the pages load with no CSP
 *    violation in the browser;
 *  - pages, static files and the API carry X-Frame-Options,
 *    X-Content-Type-Options, Referrer-Policy, Permissions-Policy and the
 *    Cross-Origin-* policies, and nothing says X-Powered-By;
 *  - the sign-in forms post: submitted without their script (before it
 *    loads, with it off, or by a crawler), the email goes in the request
 *    body, never in the URL (ASVS 5.0 V14.2.1).
 */
import { expect, test, type Page } from "@playwright/test";

import { apiUrl, storageStatePath } from "./env";

/** Keeps the run hermetic: nothing leaves localhost (Gravatar, for one). */
async function stayLocal(page: Page) {
  await page.route(/^https?:\/\/(?!localhost[:/]|127\.0\.0\.1[:/])/, (route) =>
    route.abort("blockedbyclient"),
  );
}

/** Records CSP violations (the event and the console line) from the start. */
async function watchCsp(page: Page): Promise<string[]> {
  const seen: string[] = [];
  page.on("console", (msg) => {
    if (/Content[- ]Security[- ]Policy/i.test(msg.text())) seen.push(msg.text());
  });
  await page.exposeFunction("__saneCspViolation", (line: string) => seen.push(line));
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      const report = (window as unknown as { __saneCspViolation: (l: string) => void })
        .__saneCspViolation;
      report(`${e.effectiveDirective} blocked ${e.blockedURI || "inline"} (${e.sourceFile}:${e.lineNumber})`);
    });
  });
  return seen;
}

function directives(csp: string): Map<string, string[]> {
  return new Map(
    csp.split(";").map((part) => {
      const [name, ...sources] = part.trim().split(/\s+/);
      return [name, sources];
    }),
  );
}

function expectFixedHeaders(headers: Record<string, string>, where: string) {
  expect(headers["x-frame-options"], where).toBe("DENY");
  expect(headers["x-content-type-options"], where).toBe("nosniff");
  expect(headers["referrer-policy"], where).toBe("strict-origin-when-cross-origin");
  expect(headers["permissions-policy"], where).toContain("camera=()");
  expect(headers["cross-origin-opener-policy"], where).toBe("same-origin");
  expect(headers["cross-origin-resource-policy"], where).toBe("same-origin");
  expect(headers["x-powered-by"], where).toBeUndefined();
}

test.describe("security headers", () => {
  test("a page: nonce-based CSP, the fixed headers, a nonce on every script", async ({
    request,
  }) => {
    const res = await request.get("/login");
    expect(res.status()).toBe(200);
    const headers = res.headers();
    expectFixedHeaders(headers, "/login");
    expect(headers["cross-origin-embedder-policy"]).toBe("credentialless");

    const csp = directives(headers["content-security-policy"]);
    expect(csp.get("default-src")).toEqual(["'self'"]);
    expect(csp.get("frame-ancestors")).toEqual(["'none'"]);
    expect(csp.get("object-src")).toEqual(["'none'"]);
    expect(csp.get("base-uri")).toEqual(["'self'"]);
    expect(csp.get("form-action")).toEqual(["'self'"]);
    const scriptSrc = csp.get("script-src") ?? [];
    expect(scriptSrc).toContain("'strict-dynamic'");
    expect(scriptSrc).not.toContain("'unsafe-inline'");
    expect(scriptSrc).not.toContain("'unsafe-eval'");
    const nonce = scriptSrc.find((s) => s.startsWith("'nonce-"))?.slice(7, -1);
    expect(nonce).toBeTruthy();

    const html = await res.text();
    const scripts = html.match(/<script\b[^>]*>/g) ?? [];
    expect(scripts.length).toBeGreaterThan(0);
    for (const tag of scripts) expect(tag).toContain(`nonce="${nonce}"`);

    const again = await request.get("/login");
    expect(again.headers()["content-security-policy"]).not.toBe(headers["content-security-policy"]);
  });

  test("a static file and the sign-in redirect carry the fixed headers", async ({ request }) => {
    const html = await (await request.get("/login")).text();
    const chunk = html.match(/\/_next\/static\/[^"']+\.js/)?.[0];
    expect(chunk).toBeTruthy();
    expectFixedHeaders((await request.get(chunk!)).headers(), chunk!);

    const redirect = await request.get("/dashboard", { maxRedirects: 0 });
    expect(redirect.status()).toBeGreaterThanOrEqual(300);
    expectFixedHeaders(redirect.headers(), "redirect to /login");
    expect(redirect.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");
  });

  test("the API carries its own headers", async ({ playwright }) => {
    const api = await playwright.request.newContext({ baseURL: apiUrl });
    try {
      const headers = (await api.get("/api/v1/health")).headers();
      expect(headers["x-content-type-options"]).toBe("nosniff");
      expect(headers["x-frame-options"]).toBe("DENY");
      expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
      expect(headers["cross-origin-resource-policy"]).toBe("same-site");
    } finally {
      await api.dispose();
    }
  });
});

test.describe("no CSP violations, signed out", () => {
  for (const path of ["/login", "/auth/check-email", "/auth/verify", "/login/two-step"]) {
    test(path, async ({ page }) => {
      await stayLocal(page);
      const violations = await watchCsp(page);
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expect(page.locator("main").first()).toBeVisible();
      expect(violations, `CSP violations on ${path}`).toEqual([]);
    });
  }
});

test.describe("no CSP violations, signed in", () => {
  test.use({ storageState: storageStatePath });

  for (const path of ["/dashboard", "/account", "/admin", "/admin/members", "/settings", "/themes"]) {
    test(path, async ({ page }) => {
      await stayLocal(page);
      const violations = await watchCsp(page);
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      expect(violations, `CSP violations on ${path}`).toEqual([]);
    });
  }
});

test.describe("sign-in forms post", () => {
  test.beforeEach(async ({ page }) => {
    await stayLocal(page);
  });

  test("every form on the login page has method post", async ({ page }) => {
    await page.goto("/login");
    await expect(page.locator("#password")).toBeVisible();
    const methods = await page.locator("form").evaluateAll((forms) =>
      forms.map((form) => (form as HTMLFormElement).method),
    );
    expect(methods.length).toBeGreaterThanOrEqual(2);
    expect(methods.every((method) => method === "post")).toBe(true);
  });

  for (const [name, field] of [
    ["password sign-in", "#password"],
    ["magic-link request", "#magic-link-email"],
  ] as const) {
    test(`${name}, submitted without its script, keeps the email out of the URL`, async ({
      page,
    }) => {
      await page.goto("/login");
      const form = page.locator("form").filter({ has: page.locator(field) });
      await expect(form).toBeVisible();
      // A copy of the form has none of React's handlers, so it submits the
      // way the browser does before the page's script runs.
      await form.evaluate((el) => el.replaceWith(el.cloneNode(true)));
      const email = "no-url@example.com";
      await form.locator('input[type="email"]').fill(email);
      if (field === "#password") await form.locator("#password").fill("not-a-real-password");

      const [submitted] = await Promise.all([
        page.waitForRequest((r) => r.isNavigationRequest() && r.frame() === page.mainFrame()),
        form.evaluate((el) => (el as HTMLFormElement).requestSubmit()),
      ]);
      expect(submitted.method()).toBe("POST");
      expect(submitted.url()).not.toContain("no-url");
      expect(submitted.url()).not.toContain("%40");
      expect(submitted.postData() ?? "").toContain("no-url%40example.com");
      await page.waitForLoadState("load");
      expect(page.url()).not.toContain("no-url");
    });
  }
});
