import type { SanitizedHtml } from "@/lib/security/sanitized-html";

type SafeHtmlTag = "div" | "span" | "section" | "article";

export interface SafeHtmlProps {
  /** HTML the backend sanitized; see lib/security/sanitized-html.ts. */
  html: SanitizedHtml;
  /** Wrapper element. Defaults to `div`. */
  as?: SafeHtmlTag;
  className?: string;
}

/**
 * The one place in the app that renders an HTML string.
 *
 * It only takes a SanitizedHtml, which a component can only get from an API
 * response field the backend sanitized with `sanitize_html`. React escapes
 * everything else, so any other HTML on the page is a lint error (the XSS
 * gate in eslint.config.mjs). How an app accepts user HTML end to end is in
 * core/docs/SECURITY.md ("User HTML").
 */
export function SafeHtml({ html, as: Tag = "div", className }: SafeHtmlProps) {
  // A non-string here means a caller went around the type; render nothing.
  if (typeof html !== "string") return null;
  return (
    // eslint-disable-next-line no-restricted-syntax -- html is SanitizedHtml: the backend ran sanitize_html on it before it reached the client.
    <Tag className={className} dangerouslySetInnerHTML={{ __html: html }} />
  );
}
