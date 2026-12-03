import { describe, expect, it } from "vitest";

import {
  classifyRequest,
  isCacheableResponse,
  neverCacheReason,
  type RequestLike,
} from "../src/pwa/rules.js";

/**
 * The PWA shell's caching rules. The promise to apps: an API response, a
 * page or anything sent with credentials is never stored by the service
 * worker; only public build assets are.
 */

const ORIGIN = "https://app.example";

function req(
  path: string,
  init: { method?: string; mode?: string; destination?: string; headers?: Record<string, string> } = {},
): RequestLike {
  const headers = new Headers(init.headers ?? {});
  return {
    url: path.startsWith("http") ? path : `${ORIGIN}${path}`,
    method: init.method ?? "GET",
    mode: init.mode ?? "cors",
    destination: init.destination ?? "",
    headers,
  };
}

describe("never cached", () => {
  it.each([
    "/api",
    "/api/",
    "/api/v1/me",
    "/api/v1/auth/session",
    "/api/v1/plugins/maps/layers.png",
    "/api/v1/fonts/inter.woff2",
  ])("API path %s goes to the network", (path) => {
    expect(classifyRequest(req(path), ORIGIN)).toBe("network-only");
    expect(neverCacheReason(req(path), ORIGIN)).toBe("never-cache path");
  });

  it("does not mistake /apiary for /api", () => {
    expect(neverCacheReason(req("/apiary.png"), ORIGIN)).toBeNull();
  });

  it("never caches Next's data routes", () => {
    expect(classifyRequest(req("/_next/data/build/page.json"), ORIGIN)).toBe("network-only");
  });

  it.each(["POST", "PUT", "PATCH", "DELETE"])("never caches a %s", (method) => {
    expect(classifyRequest(req("/_next/static/chunks/app.js", { method }), ORIGIN)).toBe("network-only");
  });

  it("never caches a request that carries an Authorization header", () => {
    const r = req("/_next/static/chunks/app.js", { headers: { Authorization: "Bearer x" } });
    expect(neverCacheReason(r, ORIGIN)).toBe("sends credentials");
  });

  it("never caches a page (navigation or document)", () => {
    expect(classifyRequest(req("/workspace", { mode: "navigate" }), ORIGIN)).toBe("network-only");
    expect(classifyRequest(req("/", { destination: "document" }), ORIGIN)).toBe("network-only");
    expect(classifyRequest(req("/logo.png", { mode: "navigate" }), ORIGIN)).toBe("network-only");
  });

  it("never caches a React Server Components payload", () => {
    expect(classifyRequest(req("/workspace", { headers: { RSC: "1" } }), ORIGIN)).toBe("network-only");
    expect(
      classifyRequest(req("/workspace", { headers: { "Next-Router-State-Tree": "x" } }), ORIGIN),
    ).toBe("network-only");
    expect(
      classifyRequest(req("/workspace", { headers: { "Next-Router-Prefetch": "1" } }), ORIGIN),
    ).toBe("network-only");
    expect(classifyRequest(req("/workspace?_rsc=abc"), ORIGIN)).toBe("network-only");
  });

  it("never caches another origin, even a font or an image", () => {
    expect(classifyRequest(req("https://fonts.example/inter.woff2"), ORIGIN)).toBe("network-only");
    expect(classifyRequest(req("https://tiles.example/1/2/3.png"), ORIGIN)).toBe("network-only");
  });

  it("never caches a public file with a query string", () => {
    expect(classifyRequest(req("/avatar.png?user=42"), ORIGIN)).toBe("network-only");
  });

  it("never caches anything it does not recognise as a static asset", () => {
    expect(classifyRequest(req("/data.json"), ORIGIN)).toBe("network-only");
    expect(classifyRequest(req("/workspace"), ORIGIN)).toBe("network-only");
  });

  it("honours an app's own never-cache prefixes", () => {
    const opts = { neverCachePrefixes: ["/account/"] };
    expect(classifyRequest(req("/account/avatar.png"), ORIGIN, opts)).toBe("network-only");
    expect(classifyRequest(req("/account"), ORIGIN, opts)).toBe("network-only");
    expect(classifyRequest(req("/account/avatar.png"), ORIGIN)).toBe("image");
  });
});

describe("cached", () => {
  it("caches hashed build output cache-first", () => {
    expect(classifyRequest(req("/_next/static/chunks/app-1a2b.js"), ORIGIN)).toBe("static");
    expect(classifyRequest(req("/_next/static/css/1a2b.css?dpl=abc"), ORIGIN)).toBe("static");
  });

  it("caches same-origin images", () => {
    expect(classifyRequest(req("/favicon.ico"), ORIGIN)).toBe("image");
    expect(classifyRequest(req("/_next/image?url=%2Flogo.png&w=64&q=75"), ORIGIN)).toBe("image");
    expect(classifyRequest(req("/_next/static/media/logo.1a2b.svg"), ORIGIN)).toBe("image");
    expect(classifyRequest(req("/brand/mark", { destination: "image" }), ORIGIN)).toBe("image");
  });

  it("caches same-origin fonts", () => {
    expect(classifyRequest(req("/_next/static/media/geist.1a2b.woff2"), ORIGIN)).toBe("font");
    expect(classifyRequest(req("/fonts/inter.woff"), ORIGIN)).toBe("font");
  });
});

describe("isCacheableResponse", () => {
  const ok = (headers: Record<string, string> = {}, status = 200) =>
    new Response("x", { status, headers });

  it("stores a plain 200", () => {
    expect(isCacheableResponse(ok())).toBe(true);
    expect(isCacheableResponse(ok({ "Cache-Control": "public, max-age=31536000, immutable" }))).toBe(true);
  });

  it("refuses anything but a 200", () => {
    expect(isCacheableResponse(ok({}, 404))).toBe(false);
    expect(isCacheableResponse(ok({}, 500))).toBe(false);
    expect(isCacheableResponse(new Response(null, { status: 204 }))).toBe(false);
  });

  it("refuses private and no-store responses", () => {
    expect(isCacheableResponse(ok({ "Cache-Control": "private, max-age=60" }))).toBe(false);
    expect(isCacheableResponse(ok({ "Cache-Control": "no-store" }))).toBe(false);
  });

  it("refuses a response that sets a cookie or varies on it", () => {
    expect(isCacheableResponse({ status: 200, headers: new Headers({ "Set-Cookie": "a=b" }) })).toBe(false);
    expect(isCacheableResponse(ok({ Vary: "Cookie" }))).toBe(false);
    expect(isCacheableResponse(ok({ Vary: "Accept-Encoding, Authorization" }))).toBe(false);
  });

  it("refuses opaque responses", () => {
    expect(isCacheableResponse({ status: 0, type: "opaque", headers: new Headers() })).toBe(false);
  });
});
