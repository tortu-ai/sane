// SPDX-License-Identifier: Apache-2.0
/**
 * The console's security headers: middleware.ts sets the per-request
 * Content-Security-Policy and the fixed headers on every page, and
 * next.config.ts turns X-Powered-By off and sets the fixed headers on every
 * route. e2e/headers.spec.ts checks the same on the production build.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";

import { NONCE_HEADER } from "@tortu-ai/sane-ui/security";

import nextConfig from "@/next.config";
import { middleware } from "@/middleware";
import { consoleCspSources, sourceFor } from "@/lib/security/headers";

function request(path: string, cookie?: string): NextRequest {
  return new NextRequest(`http://localhost:3000${path}`, {
    headers: cookie ? { cookie } : {},
  });
}

function directives(csp: string): Map<string, string[]> {
  return new Map(
    csp.split(";").map((part) => {
      const [name, ...sources] = part.trim().split(/\s+/);
      return [name, sources];
    }),
  );
}

describe("middleware security headers", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("sets a nonce-based policy on a page and hands the nonce to Next", () => {
    vi.stubEnv("NODE_ENV", "production");
    const res = middleware(request("/login"));
    const csp = res.headers.get("content-security-policy");
    expect(csp).toBeTruthy();
    const d = directives(csp!);
    const nonceSource = d.get("script-src")!.find((s) => s.startsWith("'nonce-"));
    expect(nonceSource).toBeDefined();
    expect(d.get("script-src")).toContain("'strict-dynamic'");
    expect(d.get("script-src")).not.toContain("'unsafe-inline'");
    expect(d.get("script-src")).not.toContain("'unsafe-eval'");
    expect(d.get("default-src")).toEqual(["'self'"]);
    expect(d.get("frame-ancestors")).toEqual(["'none'"]);
    expect(d.get("object-src")).toEqual(["'none'"]);
    expect(d.get("base-uri")).toEqual(["'self'"]);
    expect(d.get("form-action")).toEqual(["'self'"]);

    // Next reads the nonce from the request's policy; the layout from x-nonce.
    const nonce = nonceSource!.slice("'nonce-".length, -1);
    expect(res.headers.get(`x-middleware-request-${NONCE_HEADER}`)).toBe(nonce);
    expect(res.headers.get("x-middleware-request-content-security-policy")).toBe(csp);
  });

  it("allows eval only in development, for React Refresh", () => {
    vi.stubEnv("NODE_ENV", "development");
    const csp = middleware(request("/login")).headers.get("content-security-policy")!;
    expect(directives(csp).get("script-src")).toContain("'unsafe-eval'");
  });

  it("makes a new nonce for every request", () => {
    const a = middleware(request("/login")).headers.get("content-security-policy");
    const b = middleware(request("/login")).headers.get("content-security-policy");
    expect(a).not.toBe(b);
  });

  it("sets the fixed headers too, also on the sign-in redirect", () => {
    for (const res of [middleware(request("/login")), middleware(request("/dashboard"))]) {
      expect(res.headers.get("x-frame-options")).toBe("DENY");
      expect(res.headers.get("x-content-type-options")).toBe("nosniff");
      expect(res.headers.get("referrer-policy")).toBe("strict-origin-when-cross-origin");
      expect(res.headers.get("permissions-policy")).toContain("camera=()");
      expect(res.headers.get("permissions-policy")).toContain("geolocation=()");
      expect(res.headers.get("cross-origin-opener-policy")).toBe("same-origin");
      expect(res.headers.get("cross-origin-resource-policy")).toBe("same-origin");
      expect(res.headers.get("cross-origin-embedder-policy")).toBe("credentialless");
      expect(res.headers.get("content-security-policy")).toContain("frame-ancestors 'none'");
    }
    expect(middleware(request("/dashboard")).headers.get("location")).toMatch(/\/login$/);
  });

  it("lets the browser reach the API, the map tiles and Gravatar", () => {
    const d = directives(middleware(request("/login")).headers.get("content-security-policy")!);
    expect(d.get("connect-src")).toEqual(
      expect.arrayContaining(["'self'", "http://localhost:8000", "https://tile.openstreetmap.org"]),
    );
    expect(d.get("img-src")).toEqual(
      expect.arrayContaining(["https://tile.openstreetmap.org", "https://www.gravatar.com"]),
    );
    expect(d.get("worker-src")).toEqual(["'self'", "blob:"]);
  });
});

describe("console CSP sources", () => {
  it("takes the scheme and host of a URL or tile template", () => {
    expect(sourceFor("https://tile.openstreetmap.org/{z}/{x}/{y}.png")).toBe(
      "https://tile.openstreetmap.org",
    );
    expect(sourceFor("https://{s}.tiles.example.com/{z}/{x}/{y}.png")).toBe(
      "https://*.tiles.example.com",
    );
    expect(sourceFor("http://localhost:8000")).toBe("http://localhost:8000");
    expect(sourceFor("/tiles/{z}/{x}/{y}.png")).toBeNull();
    expect(sourceFor("javascript:alert(1)")).toBeNull();
    expect(sourceFor(undefined)).toBeNull();
  });

  it("adds a configured tile server and API", () => {
    const sources = consoleCspSources({
      apiUrl: "https://app.example.com",
      tileUrl: "https://maps.example.com/{z}/{x}/{y}.png",
    });
    expect(sources["connect-src"]).toEqual(["https://app.example.com", "https://maps.example.com"]);
    expect(sources["img-src"]).toContain("https://maps.example.com");
  });
});

describe("next.config", () => {
  it("drops X-Powered-By and sets the fixed headers on every route", async () => {
    expect(nextConfig.poweredByHeader).toBe(false);
    const rules = await nextConfig.headers!();
    const all = rules.find((rule) => rule.source === "/:path*");
    const names = all!.headers.map((h) => h.key.toLowerCase());
    expect(names).toEqual(
      expect.arrayContaining([
        "x-frame-options",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
        "cross-origin-opener-policy",
        "cross-origin-resource-policy",
        "cross-origin-embedder-policy",
      ]),
    );
  });
});

describe("instrumentation-client", () => {
  it("tells Zod not to compile schemas with eval, which the CSP forbids", async () => {
    const { z } = await import("zod");
    await import("@/instrumentation-client");
    expect(z.config().jitless).toBe(true);
  });
});
