// SPDX-License-Identifier: Apache-2.0
/**
 * Security headers for the screens of a Sane app (Next.js 15).
 *
 * Two pieces, so every response is covered:
 *
 *  - `withSaneSecurityHeaders()` wraps next.config: it turns off
 *    `X-Powered-By` and adds the fixed headers (X-Frame-Options,
 *    X-Content-Type-Options, Referrer-Policy, Permissions-Policy and the
 *    Cross-Origin-*-Policy trio) to every route, static files included.
 *  - `saneSecurity()` runs in middleware.ts on every page request: it makes a
 *    fresh nonce, builds the Content-Security-Policy around it, hands both to
 *    Next.js on the request (Next stamps the nonce on its own scripts) and
 *    sets the policy, and the fixed headers again, on the response.
 *
 *   // next.config.ts
 *   import { withSaneSecurityHeaders } from "@tortu-ai/sane-ui/security";
 *   export default withSaneSecurityHeaders()(nextConfig);
 *
 *   // middleware.ts
 *   import { saneSecurity } from "@tortu-ai/sane-ui/security";
 *   export function middleware(request: NextRequest) {
 *     const security = saneSecurity(request.headers, {
 *       csp: { extend: { "img-src": ["https://tiles.example.com"] } },
 *     });
 *     const response = NextResponse.next({ request: { headers: security.requestHeaders } });
 *     return security.apply(response);
 *   }
 *
 *   // app/layout.tsx: pages must render per request for the nonce to land
 *   const nonce = (await headers()).get(NONCE_HEADER) ?? undefined;
 *   <ThemeProvider nonce={nonce} ...>
 *
 * Nothing here imports Next.js at run time, so it tests in plain Node.
 */
import type { NextConfig } from "next";

/** The request header that carries the nonce to the pages (`headers().get`). */
export const NONCE_HEADER = "x-nonce";

/** CSP directives this module knows. Others can be added through `extend`. */
export type CspDirective =
  | "default-src"
  | "script-src"
  | "style-src"
  | "img-src"
  | "font-src"
  | "connect-src"
  | "media-src"
  | "frame-src"
  | "worker-src"
  | "manifest-src"
  | "object-src"
  | "base-uri"
  | "form-action"
  | "frame-ancestors"
  | (string & {});

export type CspSources = Partial<Record<CspDirective, readonly string[]>>;

export interface SaneCspOptions {
  /**
   * Sources added to Sane's defaults, per directive: a map tile server in
   * `img-src` and `connect-src`, an analytics host in `connect-src`. A
   * directive Sane doesn't set (`media-src`, say) is added.
   */
  extend?: CspSources;
  /**
   * Directives replaced outright. Use sparingly: `{"frame-src": ["https://www.youtube-nocookie.com"]}`.
   * Overriding `script-src` drops the nonce unless you add `'nonce-…'` yourself.
   */
  override?: CspSources;
  /**
   * Development mode: adds `'unsafe-eval'` to script-src (React Refresh and
   * Next's dev overlay need it). Default: `process.env.NODE_ENV === "development"`.
   * Never set it for a production build.
   */
  dev?: boolean;
  /** Adds `upgrade-insecure-requests`. Default false (the proxy handles https). */
  upgradeInsecureRequests?: boolean;
}

/**
 * Sane's default policy, before the nonce. Scripts run only when they carry
 * the page's nonce, or when a script that does loads them ('strict-dynamic'
 * lets Next's chunks load); 'self' is the fallback for browsers that
 * predate 'strict-dynamic'. Styles allow inline: React's `style` attributes
 * and the libraries Sane uses (Base UI, next-themes, MapLibre) set inline
 * styles, and CSS can't run script. `blob:` workers and images are for
 * MapLibre.
 */
export const SANE_CSP_DEFAULTS: Readonly<Record<string, readonly string[]>> = Object.freeze({
  "default-src": ["'self'"],
  "script-src": ["'self'", "'strict-dynamic'"],
  "style-src": ["'self'", "'unsafe-inline'"],
  "img-src": ["'self'", "data:", "blob:"],
  "font-src": ["'self'", "data:"],
  "connect-src": ["'self'"],
  "worker-src": ["'self'", "blob:"],
  "manifest-src": ["'self'"],
  "object-src": ["'none'"],
  "base-uri": ["'self'"],
  "form-action": ["'self'"],
  "frame-ancestors": ["'none'"],
});

/** Header values that would break out of their directive (`;`, `,`, newlines). */
const UNSAFE_SOURCE = /[;,\s]/;
const DIRECTIVE_NAME = /^[a-z][a-z-]*$/;

function checkSources(directive: string, sources: readonly string[]): void {
  if (!DIRECTIVE_NAME.test(directive)) {
    throw new Error(`Content-Security-Policy: "${directive}" is not a directive name.`);
  }
  for (const source of sources) {
    if (!source || UNSAFE_SOURCE.test(source)) {
      throw new Error(
        `Content-Security-Policy: ${JSON.stringify(source)} in ${directive} is not a single source ` +
          "(no spaces, commas or semicolons).",
      );
    }
  }
}

/** A fresh, unguessable nonce (128 random bits, base64). One per response. */
export function createNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

/** The Content-Security-Policy header value for one response. */
export function buildContentSecurityPolicy(nonce: string, options: SaneCspOptions = {}): string {
  if (!/^[A-Za-z0-9+/_-]+={0,2}$/.test(nonce)) {
    throw new Error("Content-Security-Policy: the nonce must be base64.");
  }
  const dev = options.dev ?? process.env.NODE_ENV === "development";
  const directives = new Map<string, string[]>();
  for (const [name, sources] of Object.entries(SANE_CSP_DEFAULTS)) {
    directives.set(name, [...sources]);
  }
  directives.get("script-src")!.splice(1, 0, `'nonce-${nonce}'`);
  if (dev) directives.get("script-src")!.push("'unsafe-eval'");

  for (const [name, sources] of Object.entries(options.extend ?? {})) {
    if (!sources) continue;
    checkSources(name, sources);
    const current = directives.get(name) ?? [];
    for (const source of sources) if (!current.includes(source)) current.push(source);
    directives.set(name, current);
  }
  for (const [name, sources] of Object.entries(options.override ?? {})) {
    if (!sources) continue;
    checkSources(name, sources);
    directives.set(name, [...sources]);
  }

  const parts = [...directives].map(([name, sources]) => `${name} ${sources.join(" ")}`);
  if (options.upgradeInsecureRequests) parts.push("upgrade-insecure-requests");
  return parts.join("; ");
}

/**
 * Permissions-Policy features, `[]` meaning nobody may use it and `["self"]`
 * meaning this site may. Sane's screens use none of these; an app that does
 * (a "use my location" button needs `geolocation: ["self"]`) passes its own
 * through `permissions`.
 */
export const SANE_PERMISSIONS_DEFAULTS: Readonly<Record<string, readonly string[]>> =
  Object.freeze({
    accelerometer: [],
    autoplay: [],
    camera: [],
    "display-capture": [],
    fullscreen: ["self"],
    geolocation: [],
    gyroscope: [],
    magnetometer: [],
    microphone: [],
    midi: [],
    payment: [],
    usb: [],
  });

export interface SaneHeaderOptions {
  /** Permissions-Policy features to change or add, e.g. `{ geolocation: ["self"] }`. */
  permissions?: Record<string, readonly string[]>;
  /**
   * Cross-Origin-Embedder-Policy. Default `"credentialless"`: the page may
   * still show cross-origin images (a Gravatar, map tiles) but they load
   * without cookies. `"require-corp"` is stricter and breaks any cross-origin
   * image whose server doesn't send Cross-Origin-Resource-Policy; `false`
   * sends none (needed to embed a cross-origin iframe that doesn't opt in).
   */
  coep?: "credentialless" | "require-corp" | false;
  /** Cross-Origin-Opener-Policy. Default `"same-origin"`; a sign-in popup flow needs `"same-origin-allow-popups"`. */
  coop?: "same-origin" | "same-origin-allow-popups" | "unsafe-none";
  /** Cross-Origin-Resource-Policy. Default `"same-origin"`. */
  corp?: "same-origin" | "same-site" | "cross-origin";
  /** X-Frame-Options. Default `"DENY"`, matching `frame-ancestors 'none'`. */
  frameOptions?: "DENY" | "SAMEORIGIN";
}

function permissionsPolicy(extra: Record<string, readonly string[]> = {}): string {
  const features = { ...SANE_PERMISSIONS_DEFAULTS, ...extra };
  return Object.entries(features)
    .map(([feature, allow]) => {
      checkSources(feature, allow);
      const list = allow.map((origin) => (origin === "self" || origin === "*" ? origin : `"${origin}"`));
      return `${feature}=(${list.join(" ")})`;
    })
    .join(", ");
}

/** The fixed headers, the same on every response (everything but the CSP). */
export function securityHeaders(options: SaneHeaderOptions = {}): { key: string; value: string }[] {
  const headers = [
    { key: "X-Frame-Options", value: options.frameOptions ?? "DENY" },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Permissions-Policy", value: permissionsPolicy(options.permissions) },
    { key: "Cross-Origin-Opener-Policy", value: options.coop ?? "same-origin" },
    { key: "Cross-Origin-Resource-Policy", value: options.corp ?? "same-origin" },
  ];
  const coep = options.coep ?? "credentialless";
  if (coep) headers.push({ key: "Cross-Origin-Embedder-Policy", value: coep });
  return headers;
}

export interface SaneSecurityOptions extends SaneHeaderOptions {
  csp?: SaneCspOptions;
}

export interface SaneSecurity {
  /** This response's nonce. */
  nonce: string;
  /** The Content-Security-Policy header value. */
  contentSecurityPolicy: string;
  /**
   * The incoming request's headers plus `x-nonce` and the policy. Pass them to
   * `NextResponse.next({ request: { headers } })`: Next reads the nonce from
   * the policy and puts it on every script it renders.
   */
  requestHeaders: Headers;
  /** Sets the policy and the fixed headers on a response, and returns it. */
  apply<T extends { headers: Headers }>(response: T): T;
}

/** For middleware.ts: a nonce, its policy, and the headers to set. */
export function saneSecurity(incoming: Headers, options: SaneSecurityOptions = {}): SaneSecurity {
  const nonce = createNonce();
  const contentSecurityPolicy = buildContentSecurityPolicy(nonce, options.csp);
  const requestHeaders = new Headers(incoming);
  requestHeaders.set(NONCE_HEADER, nonce);
  requestHeaders.set("Content-Security-Policy", contentSecurityPolicy);
  const fixed = securityHeaders(options);
  return {
    nonce,
    contentSecurityPolicy,
    requestHeaders,
    apply(response) {
      response.headers.set("Content-Security-Policy", contentSecurityPolicy);
      for (const { key, value } of fixed) response.headers.set(key, value);
      return response;
    },
  };
}

/**
 * Wraps next.config: no `X-Powered-By: Next.js`, and the fixed headers on
 * every route. Keeps any `headers()` the app already has (its entries come
 * after Sane's, so an app's own value for a path wins).
 */
export function withSaneSecurityHeaders(
  options: SaneHeaderOptions = {},
): (nextConfig: NextConfig) => NextConfig {
  const fixed = securityHeaders(options);
  return (nextConfig) => {
    const own = nextConfig.headers;
    return {
      ...nextConfig,
      poweredByHeader: false,
      async headers() {
        return [{ source: "/:path*", headers: fixed }, ...(own ? await own() : [])];
      },
    };
  };
}
