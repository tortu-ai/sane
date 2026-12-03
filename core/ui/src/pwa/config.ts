/**
 * The build side of Sane's opt-in PWA shell: a next.config wrapper around
 * @serwist/next. Off unless `enabled` is true.
 *
 *   // next.config.ts
 *   import { withSanePwa } from "@tortu-ai/sane-ui/pwa";
 *   export default withSanePwa({ enabled: true })(nextConfig);
 *
 * With it on, `next build` compiles `app/sw.ts` to `public/sw.js` (with the
 * precache list injected) and the pages register it. The caching rules live
 * in `@tortu-ai/sane-ui/pwa/worker`.
 */
import withSerwistInit from "@serwist/next";
import type { NextConfig } from "next";

export interface SanePwaOptions {
  /** Turns the PWA shell on. Default false: the config comes back unchanged. */
  enabled?: boolean;
  /** The service worker source, relative to the app. Default "app/sw.ts". */
  swSrc?: string;
  /** Where the built worker goes. Default "public/sw.js" (served at /sw.js). */
  swDest?: string;
  /**
   * Also run the worker under `next dev`. Default false: a worker in
   * development serves stale code after edits.
   */
  enableInDevelopment?: boolean;
}

/** Wraps a Next.js config so the build emits Sane's service worker. */
export function withSanePwa(options: SanePwaOptions = {}): (nextConfig: NextConfig) => NextConfig {
  const {
    enabled = false,
    swSrc = "app/sw.ts",
    swDest = "public/sw.js",
    enableInDevelopment = false,
  } = options;

  return (nextConfig) => {
    if (!enabled) return nextConfig;
    const withSerwist = withSerwistInit({
      swSrc,
      swDest,
      disable: process.env.NODE_ENV === "development" && !enableInDevelopment,
      // Never cache pages as the user moves between them (see rules.ts).
      cacheOnNavigation: false,
      // Reloading on reconnect would drop unsaved form input.
      reloadOnOnline: false,
      register: true,
    });
    return withSerwist(nextConfig);
  };
}
