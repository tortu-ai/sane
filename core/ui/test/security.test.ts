// SPDX-License-Identifier: Apache-2.0
import { describe, expect, it } from "vitest";

import {
  NONCE_HEADER,
  buildContentSecurityPolicy,
  createNonce,
  saneSecurity,
  securityHeaders,
  withSaneSecurityHeaders,
} from "../src/security/index.js";

function directives(csp: string): Map<string, string[]> {
  return new Map(
    csp.split(";").map((part) => {
      const [name, ...sources] = part.trim().split(/\s+/);
      return [name, sources];
    }),
  );
}

describe("createNonce", () => {
  it("is 128 random bits in base64, new every time", () => {
    const a = createNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(createNonce()).not.toBe(a);
  });
});

describe("buildContentSecurityPolicy", () => {
  it("is strict by default", () => {
    const d = directives(buildContentSecurityPolicy("abc123==", { dev: false }));
    expect(d.get("default-src")).toEqual(["'self'"]);
    expect(d.get("script-src")).toEqual(["'self'", "'nonce-abc123=='", "'strict-dynamic'"]);
    expect(d.get("object-src")).toEqual(["'none'"]);
    expect(d.get("base-uri")).toEqual(["'self'"]);
    expect(d.get("form-action")).toEqual(["'self'"]);
    expect(d.get("frame-ancestors")).toEqual(["'none'"]);
    expect(d.get("connect-src")).toEqual(["'self'"]);
    expect(d.has("upgrade-insecure-requests")).toBe(false);
  });

  it("allows eval in development only", () => {
    expect(buildContentSecurityPolicy("n", { dev: true })).toContain("'unsafe-eval'");
    expect(buildContentSecurityPolicy("n", { dev: false })).not.toContain("'unsafe-eval'");
  });

  it("extends and overrides directives", () => {
    const d = directives(
      buildContentSecurityPolicy("n", {
        dev: false,
        extend: {
          "img-src": ["https://tiles.example.com", "'self'"],
          "media-src": ["https://media.example.com"],
        },
        override: { "frame-src": ["https://www.youtube-nocookie.com"] },
        upgradeInsecureRequests: true,
      }),
    );
    expect(d.get("img-src")).toEqual(["'self'", "data:", "blob:", "https://tiles.example.com"]);
    expect(d.get("media-src")).toEqual(["https://media.example.com"]);
    expect(d.get("frame-src")).toEqual(["https://www.youtube-nocookie.com"]);
    expect(d.has("upgrade-insecure-requests")).toBe(true);
  });

  it("refuses a source that would smuggle in another directive", () => {
    for (const bad of ["https://a.example; script-src *", "a,b", "", "a\nb"]) {
      expect(() => buildContentSecurityPolicy("n", { extend: { "img-src": [bad] } })).toThrow();
    }
    expect(() => buildContentSecurityPolicy("n", { extend: { "img-src; x": ["a"] } })).toThrow();
    expect(() => buildContentSecurityPolicy("n'; script-src *")).toThrow();
  });
});

describe("securityHeaders", () => {
  it("sets the fixed headers", () => {
    const h = Object.fromEntries(securityHeaders().map(({ key, value }) => [key, value]));
    expect(h).toMatchObject({
      "X-Frame-Options": "DENY",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Cross-Origin-Opener-Policy": "same-origin",
      "Cross-Origin-Resource-Policy": "same-origin",
      "Cross-Origin-Embedder-Policy": "credentialless",
    });
    expect(h["Permissions-Policy"]).toContain("camera=()");
    expect(h["Permissions-Policy"]).toContain("microphone=()");
    expect(h["Permissions-Policy"]).toContain("geolocation=()");
    expect(h["Permissions-Policy"]).toContain("fullscreen=(self)");
  });

  it("takes an app's permissions and cross-origin choices", () => {
    const h = Object.fromEntries(
      securityHeaders({
        permissions: { geolocation: ["self"], camera: ["self", "https://cam.example.com"] },
        coep: false,
        coop: "same-origin-allow-popups",
      }).map(({ key, value }) => [key, value]),
    );
    expect(h["Permissions-Policy"]).toContain("geolocation=(self)");
    expect(h["Permissions-Policy"]).toContain('camera=(self "https://cam.example.com")');
    expect(h["Cross-Origin-Embedder-Policy"]).toBeUndefined();
    expect(h["Cross-Origin-Opener-Policy"]).toBe("same-origin-allow-popups");
  });
});

describe("saneSecurity", () => {
  it("puts the nonce and policy on the request and the headers on the response", () => {
    const security = saneSecurity(new Headers({ accept: "text/html" }), { csp: { dev: false } });
    expect(security.requestHeaders.get("accept")).toBe("text/html");
    expect(security.requestHeaders.get(NONCE_HEADER)).toBe(security.nonce);
    expect(security.requestHeaders.get("content-security-policy")).toBe(
      security.contentSecurityPolicy,
    );
    expect(security.contentSecurityPolicy).toContain(`'nonce-${security.nonce}'`);

    const response = security.apply(new Response("ok"));
    expect(response.headers.get("content-security-policy")).toBe(security.contentSecurityPolicy);
    expect(response.headers.get("x-frame-options")).toBe("DENY");
    expect(response.headers.get("x-content-type-options")).toBe("nosniff");
  });
});

describe("withSaneSecurityHeaders", () => {
  it("turns X-Powered-By off and keeps the app's own headers after Sane's", async () => {
    const config = withSaneSecurityHeaders()({
      output: "standalone" as const,
      async headers() {
        return [{ source: "/embed", headers: [{ key: "X-Frame-Options", value: "SAMEORIGIN" }] }];
      },
    });
    expect(config.output).toBe("standalone");
    expect(config.poweredByHeader).toBe(false);
    const rules = await config.headers!();
    expect(rules.map((r) => r.source)).toEqual(["/:path*", "/embed"]);
    expect(rules[0].headers.map((h) => h.key)).toContain("X-Content-Type-Options");
  });
});
