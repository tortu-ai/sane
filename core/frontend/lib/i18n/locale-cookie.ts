// SPDX-License-Identifier: Apache-2.0
/**
 * Keeping the `sane_locale` cookie in step with the signed-in user's own
 * language choice, so server renders use it (see i18n/config.ts). Browser
 * only. After a change, call `router.refresh()` to re-render in the new
 * language.
 */

import { LOCALE_COOKIE, supportedLocale } from "@/i18n/config";

const ONE_YEAR = 60 * 60 * 24 * 365;

/** The cookie's value, or `null` (also outside a browser). */
export function readLocaleCookie(source?: string): string | null {
  const jar = source ?? (typeof document === "undefined" ? "" : document.cookie);
  for (const part of jar.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === LOCALE_COOKIE) return supportedLocale(decodeURIComponent(rest.join("=")));
  }
  return null;
}

/**
 * Make the cookie say the user's `preferred` locale (`null`: no choice, so
 * the browser's language applies). Returns true when it changed.
 */
export function syncLocaleCookie(preferred: string | null | undefined): boolean {
  if (typeof document === "undefined") return false;
  const wanted = supportedLocale(preferred);
  if (wanted === readLocaleCookie()) return false;
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = wanted
    ? `${LOCALE_COOKIE}=${encodeURIComponent(wanted)}; Path=/; Max-Age=${ONE_YEAR}; SameSite=Lax${secure}`
    : `${LOCALE_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax${secure}`;
  return true;
}
