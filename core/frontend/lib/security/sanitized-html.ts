/**
 * SanitizedHtml: an HTML string the backend already ran through
 * `sane_core.security.html.sanitize_html` (or the `SafeHtml` field type in
 * `sane_core.render`).
 *
 * It is a branded string, so a plain string can't be passed where it is
 * expected. The brand comes from the API layer: a response type in
 * `lib/api` declares a field as SanitizedHtml when the backend sanitized that
 * field. ESLint refuses a cast to SanitizedHtml anywhere else (see
 * eslint.config.mjs), so the only HTML that reaches `<SafeHtml>` is HTML that
 * came back from the backend sanitized.
 */
declare const sanitizedHtmlBrand: unique symbol;

export type SanitizedHtml = string & { readonly [sanitizedHtmlBrand]: true };
