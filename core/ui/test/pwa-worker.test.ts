import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CacheFirst, NetworkOnly, StaleWhileRevalidate, type RuntimeCaching } from "serwist";

import { SANE_CACHE_NAMES, safeResponsePlugin, saneRuntimeCaching } from "../src/pwa/worker.js";

/**
 * The Serwist routes built from the rules: the first route answers every
 * never-cache request from the network, and each cache route only matches
 * its own class of asset.
 */

const ORIGIN = "https://app.example";

type MatchArgs = Parameters<Exclude<RuntimeCaching["matcher"], RegExp | string>>[0];

function match(route: RuntimeCaching, path: string, init: RequestInit = {}): boolean {
  const url = new URL(path, ORIGIN);
  const request = new Request(url, init);
  const matcher = route.matcher as (args: MatchArgs) => boolean;
  return matcher({ url, request, sameOrigin: url.origin === ORIGIN, event: {} as MatchArgs["event"] });
}

beforeEach(() => {
  vi.stubGlobal("location", { origin: ORIGIN });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("saneRuntimeCaching", () => {
  const [networkOnly, staticRoute, imageRoute, fontRoute, ...rest] = saneRuntimeCaching();

  it("has the network-only route first and nothing after the font route", () => {
    expect(networkOnly.handler).toBeInstanceOf(NetworkOnly);
    expect(staticRoute.handler).toBeInstanceOf(CacheFirst);
    expect(imageRoute.handler).toBeInstanceOf(StaleWhileRevalidate);
    expect(fontRoute.handler).toBeInstanceOf(CacheFirst);
    expect(rest).toHaveLength(0);
  });

  it("names its caches with the sane- prefix", () => {
    expect((staticRoute.handler as CacheFirst).cacheName).toBe(SANE_CACHE_NAMES.static);
    expect((imageRoute.handler as StaleWhileRevalidate).cacheName).toBe(SANE_CACHE_NAMES.image);
    expect((fontRoute.handler as CacheFirst).cacheName).toBe(SANE_CACHE_NAMES.font);
  });

  it("sends API calls and authenticated requests to the network only", () => {
    for (const path of ["/api/v1/me", "/api/v1/plugins/maps/tile.png"]) {
      expect(match(networkOnly, path)).toBe(true);
      expect(match(staticRoute, path)).toBe(false);
      expect(match(imageRoute, path)).toBe(false);
      expect(match(fontRoute, path)).toBe(false);
    }
    const authed = { headers: { Authorization: "Bearer x" } };
    expect(match(networkOnly, "/logo.png", authed)).toBe(true);
    expect(match(imageRoute, "/logo.png", authed)).toBe(false);
  });

  it("routes each static asset to its own cache", () => {
    expect(match(staticRoute, "/_next/static/chunks/app.js")).toBe(true);
    expect(match(imageRoute, "/logo.png")).toBe(true);
    expect(match(fontRoute, "/_next/static/media/geist.woff2")).toBe(true);
    expect(match(networkOnly, "/_next/static/chunks/app.js")).toBe(false);
  });

  it("passes app never-cache prefixes through", () => {
    const [scoped] = saneRuntimeCaching({ neverCachePrefixes: ["/account/"] });
    expect(match(scoped, "/account/avatar.png")).toBe(true);
  });

  it("puts the safe-response plugin on every cache route", () => {
    for (const route of [staticRoute, imageRoute, fontRoute]) {
      expect((route.handler as CacheFirst).plugins).toContain(safeResponsePlugin);
    }
  });
});

describe("safeResponsePlugin", () => {
  type Param = Parameters<NonNullable<typeof safeResponsePlugin.cacheWillUpdate>>[0];
  const willUpdate = safeResponsePlugin.cacheWillUpdate!;
  const call = (response: Response) =>
    willUpdate({ response, request: new Request(ORIGIN), event: {} as Param["event"] });

  it("keeps a cacheable response and drops a private one", async () => {
    const good = new Response("x");
    expect(await call(good)).toBe(good);
    expect(await call(new Response("x", { headers: { "Cache-Control": "private" } }))).toBeNull();
  });
});
