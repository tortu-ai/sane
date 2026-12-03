**User HTML:** `sane_core.security.html.sanitize_html` (nh3, strict allowlist:
basic formatting and http/https/mailto links with `rel="noopener noreferrer
nofollow"`, images only on request and only over https) and the `SafeHtml`
component, which renders only a `SanitizedHtml` value the backend sanitized.
See `core/docs/SECURITY.md`, "User HTML".
