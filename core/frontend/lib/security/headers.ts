// SPDX-License-Identifier: Apache-2.0
/**
 * The console's security headers: Sane's defaults from
 * `@tortu-ai/sane-ui/security`, plus the hosts these screens load from.
 *
 * - The API (`NEXT_PUBLIC_API_URL`): the API client calls it from the browser,
 *   which is another origin whenever the API runs on its own port.
 * - The map's tile server (`NEXT_PUBLIC_MAPS_TILE_URL`, else OpenStreetMap):
 *   MapLibre fetches tiles and draws them as images.
 * - Gravatar, for the account page's picture.
 *
 * Both NEXT_PUBLIC_ values are read at build time, like everywhere else in
 * the screens. An app that loads from other hosts adds them the same way, in
 * its own middleware: `saneSecurity(request.headers, { csp: { extend } })`.
 */
import type { CspSources, SaneSecurityOptions } from "@tortu-ai/sane-ui/security";

import { resolveTileConfig } from "@/lib/maps/style";

const GRAVATAR = "https://www.gravatar.com";

/**
 * The CSP source for a URL or URL template: its scheme and host. A templated
 * first label (`https://{s}.tile.example.com/{z}/{x}/{y}.png`) becomes `*`.
 * Anything that isn't an http(s) URL gives nothing.
 */
export function sourceFor(url: string | undefined): string | null {
  if (!url) return null;
  const match = /^(https?):\/\/([^/?#]+)/i.exec(url.trim());
  if (!match) return null;
  const [, scheme, authority] = match;
  const labels = authority.split(".");
  if (labels[0].includes("{")) labels[0] = "*";
  const host = labels.join(".");
  if (/[{}\s;,'"]/.test(host)) return null;
  return `${scheme.toLowerCase()}://${host.toLowerCase()}`;
}

/** Hosts the console loads from, on top of Sane's defaults. */
export function consoleCspSources(
  env: { apiUrl?: string; tileUrl?: string } = {
    apiUrl: process.env.NEXT_PUBLIC_API_URL,
    tileUrl: resolveTileConfig().tileUrl,
  },
): CspSources {
  const api = sourceFor(env.apiUrl ?? "http://localhost:8000");
  const tiles = sourceFor(env.tileUrl);
  const hosts = (...sources: (string | null)[]) =>
    sources.filter((source): source is string => Boolean(source));
  return {
    "connect-src": hosts(api, tiles),
    "img-src": hosts(api, tiles, GRAVATAR),
  };
}

/** What middleware.ts passes to `saneSecurity`. */
export function consoleSecurityOptions(): SaneSecurityOptions {
  return { csp: { extend: consoleCspSources() } };
}
