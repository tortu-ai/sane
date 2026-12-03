/**
 * The service worker side of Sane's opt-in PWA shell.
 *
 * An app's `app/sw.ts` (compiled by @serwist/next, see `withSanePwa`) is:
 *
 *   import { installSaneServiceWorker, type SaneWorkerGlobal } from "@tortu-ai/sane-ui/pwa/worker";
 *   declare const self: SaneWorkerGlobal;
 *   installSaneServiceWorker({ precacheEntries: self.__SW_MANIFEST });
 *
 * `self.__SW_MANIFEST` has to be written out in the app's file: the build
 * replaces that exact text with the list of build files to precache.
 */
import {
  CacheFirst,
  ExpirationPlugin,
  NetworkOnly,
  Serwist,
  StaleWhileRevalidate,
  type PrecacheEntry,
  type RuntimeCaching,
  type SerwistPlugin,
} from "serwist";

import {
  classifyRequest,
  isCacheableResponse,
  type CacheClass,
  type SaneCachingOptions,
} from "./rules.js";

export {
  classifyRequest,
  isCacheableResponse,
  neverCacheReason,
  NEVER_CACHE_PREFIXES,
  type CacheClass,
  type RequestLike,
  type ResponseLike,
  type SaneCachingOptions,
} from "./rules.js";

/** The worker global as `app/sw.ts` sees it (only what the shell needs). */
export interface SaneWorkerGlobal {
  __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  location: { origin: string };
}

/** Cache names, prefixed so they never clash with an app's own caches. */
export const SANE_CACHE_NAMES = {
  static: "sane-static",
  image: "sane-images",
  font: "sane-fonts",
} as const;

/** Refuses to store a response that is private, no-store, sets a cookie or is not a 200. */
export const safeResponsePlugin: SerwistPlugin = {
  cacheWillUpdate: async ({ response }) => (isCacheableResponse(response) ? response : null),
};

function workerOrigin(): string {
  const location = (globalThis as { location?: { origin: string } }).location;
  return location?.origin ?? "null";
}

function matcherFor(cls: CacheClass, options: SaneCachingOptions): RuntimeCaching["matcher"] {
  return ({ request }) => classifyRequest(request, workerOrigin(), options) === cls;
}

/**
 * The runtime caching routes, first match wins. The first route sends
 * everything that must not be cached straight to the network, so no later
 * route (or one an app appends) can store it.
 */
export function saneRuntimeCaching(options: SaneCachingOptions = {}): RuntimeCaching[] {
  const days = (n: number) => n * 24 * 60 * 60;
  return [
    { matcher: matcherFor("network-only", options), handler: new NetworkOnly() },
    {
      matcher: matcherFor("static", options),
      handler: new CacheFirst({
        cacheName: SANE_CACHE_NAMES.static,
        plugins: [
          safeResponsePlugin,
          new ExpirationPlugin({ maxEntries: 256, maxAgeSeconds: days(30) }),
        ],
      }),
    },
    {
      matcher: matcherFor("image", options),
      handler: new StaleWhileRevalidate({
        cacheName: SANE_CACHE_NAMES.image,
        plugins: [
          safeResponsePlugin,
          new ExpirationPlugin({ maxEntries: 64, maxAgeSeconds: days(30) }),
        ],
      }),
    },
    {
      matcher: matcherFor("font", options),
      handler: new CacheFirst({
        cacheName: SANE_CACHE_NAMES.font,
        plugins: [
          safeResponsePlugin,
          new ExpirationPlugin({ maxEntries: 16, maxAgeSeconds: days(365) }),
        ],
      }),
    },
  ];
}

export interface SaneServiceWorkerOptions extends SaneCachingOptions {
  /** Pass `self.__SW_MANIFEST` here (see the module comment). */
  precacheEntries: (PrecacheEntry | string)[] | undefined;
}

/**
 * Starts the service worker: precaches the build files, applies the runtime
 * caching rules above and takes over open tabs on the next load.
 */
export function installSaneServiceWorker(options: SaneServiceWorkerOptions): Serwist {
  const { precacheEntries, ...caching } = options;
  const serwist = new Serwist({
    precacheEntries,
    precacheOptions: { cleanupOutdatedCaches: true },
    skipWaiting: true,
    clientsClaim: true,
    // Navigation preload only helps a cached-page strategy; pages are never
    // cached here.
    navigationPreload: false,
    disableDevLogs: true,
    runtimeCaching: saneRuntimeCaching(caching),
  });
  serwist.addEventListeners();
  return serwist;
}
