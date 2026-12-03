/**
 * Caching rules for Sane's opt-in PWA shell, as plain functions so they can
 * be unit-tested without a service worker.
 *
 * The rule: cache only public, build-time assets (hashed JS/CSS chunks,
 * images, fonts) from the app's own origin. Never cache an API response,
 * a page, a React Server Components payload or anything sent with
 * credentials, because those can carry one person's data and a shared
 * device would hand it to the next person.
 */

/** How the service worker treats a request. */
export type CacheClass =
  /** Always straight to the network; never stored. */
  | "network-only"
  /** Hashed build output under /_next/static/: cache first. */
  | "static"
  /** Images: serve the cached copy, refresh it in the background. */
  | "image"
  /** Web fonts: cache first. */
  | "font";

/** The parts of a fetch the rules look at (a subset of Request). */
export interface RequestLike {
  url: string | URL;
  method: string;
  mode?: string;
  destination?: string;
  headers: { get(name: string): string | null };
}

export interface SaneCachingOptions {
  /**
   * Extra same-origin path prefixes that must never be cached, on top of
   * the built-in ones (/api/ and Next's data routes). For example
   * ["/auth/", "/account"].
   */
  neverCachePrefixes?: string[];
}

/** Path prefixes that are never cached, whatever the app adds. */
export const NEVER_CACHE_PREFIXES: readonly string[] = ["/api/", "/_next/data/"];

const IMAGE_EXT = /\.(?:png|jpe?g|gif|svg|webp|avif|ico)$/i;
const FONT_EXT = /\.(?:woff2?|ttf|otf|eot)$/i;

function matchesPrefix(pathname: string, prefix: string): boolean {
  if (pathname.startsWith(prefix)) return true;
  // "/api/" also covers a bare "/api".
  return prefix.endsWith("/") && pathname === prefix.slice(0, -1);
}

/**
 * Why a request must never be cached, or null when the cache rules below
 * may decide. `origin` is the app's own origin (self.location.origin).
 */
export function neverCacheReason(
  request: RequestLike,
  origin: string,
  options: SaneCachingOptions = {},
): string | null {
  const url = new URL(request.url, origin);

  if (request.method.toUpperCase() !== "GET") return "not a GET";
  if (url.origin !== origin) return "another origin";

  const prefixes = [...NEVER_CACHE_PREFIXES, ...(options.neverCachePrefixes ?? [])];
  if (prefixes.some((p) => matchesPrefix(url.pathname, p))) return "never-cache path";

  if (request.headers.get("authorization")) return "sends credentials";

  // Pages: the HTML can depend on who is signed in (middleware redirects on
  // the session cookie), so a page always comes from the network.
  if (request.mode === "navigate" || request.destination === "document") return "a page";

  // React Server Components payloads are rendered per request.
  if (
    request.headers.get("rsc") ||
    request.headers.get("next-router-state-tree") ||
    request.headers.get("next-router-prefetch") ||
    url.searchParams.has("_rsc")
  ) {
    return "a server component payload";
  }

  // Anything with a query string is treated as dynamic, except Next's image
  // optimizer and hashed build output (Next may add ?dpl=<deployment id>).
  if (url.search && url.pathname !== "/_next/image" && !url.pathname.startsWith("/_next/static/")) {
    return "has a query string";
  }

  return null;
}

/** Sorts a request into one of the cache classes. */
export function classifyRequest(
  request: RequestLike,
  origin: string,
  options: SaneCachingOptions = {},
): CacheClass {
  if (neverCacheReason(request, origin, options) !== null) return "network-only";

  const { pathname } = new URL(request.url, origin);
  if (pathname.startsWith("/_next/static/")) {
    if (FONT_EXT.test(pathname)) return "font";
    if (IMAGE_EXT.test(pathname)) return "image";
    return "static";
  }
  if (pathname === "/_next/image" || request.destination === "image" || IMAGE_EXT.test(pathname)) {
    return "image";
  }
  if (request.destination === "font" || FONT_EXT.test(pathname)) return "font";

  // Everything else (a JSON file, a script someone added to public/) goes to
  // the network rather than guessing it is safe to keep.
  return "network-only";
}

/** The parts of a Response the rules look at. */
export interface ResponseLike {
  status: number;
  type?: string;
  headers: { get(name: string): string | null };
}

/**
 * Whether a response may be stored: a plain 200 that the server did not mark
 * private or no-store and that does not set a cookie.
 */
export function isCacheableResponse(response: ResponseLike): boolean {
  if (response.status !== 200) return false;
  if (response.type === "opaque" || response.type === "opaqueredirect") return false;
  const cacheControl = (response.headers.get("cache-control") ?? "").toLowerCase();
  if (/\b(?:no-store|private)\b/.test(cacheControl)) return false;
  if (response.headers.get("set-cookie")) return false;
  const vary = (response.headers.get("vary") ?? "").toLowerCase();
  if (/\b(?:cookie|authorization)\b/.test(vary)) return false;
  return true;
}
