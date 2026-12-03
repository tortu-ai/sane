/**
 * Link-target classification shared by Prose (Markdown links), Button, and
 * EmbedRoute (feature 006, research R1 residual / FR-005).
 *
 * The security contract: a plugin-supplied target is an *internal substrate
 * route* only when it is a single-leading-slash path (`/showroom/publish`).
 * Anything with a URL scheme (`https:`, `mailto:`, `javascript:`) or a
 * protocol-relative `//host` form is EXTERNAL — rendered visibly external
 * and never auto-navigated (no client-side push, opens in a new tab only on
 * an explicit click).
 */

/** True when `href` targets somewhere outside the substrate. */
export function isExternalHref(href: string): boolean {
  const trimmed = href.trim();
  if (trimmed.startsWith("//")) return true; // protocol-relative
  return /^[a-z][a-z0-9+.-]*:/i.test(trimmed); // has a URL scheme
}

/** True when `href` is an in-app substrate route safe for client-side nav. */
export function isInternalRoute(href: string): boolean {
  const trimmed = href.trim();
  return trimmed.startsWith("/") && !trimmed.startsWith("//");
}
