// SPDX-License-Identifier: Apache-2.0
/**
 * Which languages the screens speak, and how a request's locale is chosen.
 *
 * Mirrors the backend's `sane_core.i18n`: English is the base, Spanish and
 * French ship too. A locale is a BCP-47 tag (`es-MX`); its primary language
 * picks the strings, the whole tag picks how dates and numbers look.
 *
 * Order: the signed-in user's own choice (kept in the `sane_locale` cookie,
 * which the app writes from `/me`), then the browser's Accept-Language, then
 * English. Pure functions, so they run on the server, the edge and in tests.
 */

export const LANGUAGES = ["en", "es", "fr"] as const;
export type Language = (typeof LANGUAGES)[number];

export const DEFAULT_LOCALE = "en";

/** Languages whose strings are still an unchecked machine translation. Keep
 * in step with `_meta.machine_translated` in messages/<language>.json (a
 * test checks); drop a language once a person has reviewed it. */
export const MACHINE_TRANSLATED_LANGUAGES: readonly Language[] = ["es", "fr"];
/** Cookie holding the signed-in user's chosen locale (absent: no choice). */
export const LOCALE_COOKIE = "sane_locale";

const TAG = /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*$/;

function canonicalSubtag(subtag: string, index: number): string {
  if (index === 0) return subtag.toLowerCase();
  if (subtag.length === 4 && /^[A-Za-z]+$/.test(subtag)) {
    return subtag[0].toUpperCase() + subtag.slice(1).toLowerCase();
  }
  if (subtag.length === 2 && /^[A-Za-z]+$/.test(subtag)) return subtag.toUpperCase();
  return subtag.toLowerCase();
}

function isLanguage(value: string): value is Language {
  return (LANGUAGES as readonly string[]).includes(value);
}

/** `tag` in canonical case if its language ships, else `null`. */
export function supportedLocale(tag: string | null | undefined): string | null {
  if (!tag) return null;
  const cleaned = tag.trim().replace(/_/g, "-");
  if (cleaned.length > 35 || !TAG.test(cleaned)) return null;
  const parts = cleaned.split("-").map(canonicalSubtag);
  return isLanguage(parts[0]) ? parts.join("-") : null;
}

/** The language whose strings `locale` uses (English when unsupported). */
export function languageOf(locale: string | null | undefined): Language {
  const canonical = supportedLocale(locale);
  const primary = canonical ? canonical.split("-")[0] : DEFAULT_LOCALE;
  return isLanguage(primary) ? primary : DEFAULT_LOCALE;
}

/** Tags from an Accept-Language header, most wanted first (q=0 and `*` dropped). */
export function parseAcceptLanguage(header: string | null | undefined): string[] {
  if (!header || header.length > 512) return [];
  return header
    .split(",")
    .slice(0, 20)
    .map((entry, position) => {
      const [tag, ...params] = entry.split(";").map((part) => part.trim());
      let quality = 1;
      for (const param of params) {
        const [name, value] = param.split("=").map((part) => part.trim());
        if (name?.toLowerCase() === "q") {
          quality = value !== undefined && /^\d(\.\d+)?$/.test(value) ? Number(value) : NaN;
        }
      }
      return { tag, quality, position };
    })
    .filter(({ tag, quality }) => tag && tag !== "*" && quality > 0 && quality <= 1)
    .sort((a, b) => b.quality - a.quality || a.position - b.position)
    .map(({ tag }) => tag);
}

/** The best shipped locale for an Accept-Language header, or `null`. */
export function negotiateLocale(header: string | null | undefined): string | null {
  const wanted = parseAcceptLanguage(header);
  for (const tag of wanted) {
    const exact = supportedLocale(tag);
    if (exact) return exact;
  }
  for (const tag of wanted) {
    const primary = tag.split(/[-_]/)[0].toLowerCase();
    if (isLanguage(primary)) return primary;
  }
  return null;
}

/** User choice (cookie), then Accept-Language, then English. */
export function resolveLocale({
  cookie,
  acceptLanguage,
}: {
  cookie?: string | null;
  acceptLanguage?: string | null;
}): string {
  return supportedLocale(cookie) ?? negotiateLocale(acceptLanguage) ?? DEFAULT_LOCALE;
}
