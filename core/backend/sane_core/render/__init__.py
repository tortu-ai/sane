"""The sane-core render gate.

A single, structurally-enforced choke point for untrusted markup and CSS on
their way into an HTTP response. Closes the SEC forms-pass findings:

* **F1** (``body_html`` stored-XSS): :class:`SafeHtml` — a str subclass that
  sanitizes on construction with the ``POST_BODY`` profile of
  :mod:`sane_core.security.html`, Sane's one HTML sanitizer. Any response
  field typed ``SafeHtml`` re-sanitizes on every model validation.
* **F3** (theme token injection): :data:`SafeCssTokens` — a validated
  ``dict[str, str]`` that rejects every CSS-injection primitive.
* **CSP absent → present**: :class:`SecurityHeadersMiddleware` +
  :func:`render_html` emit a restrictive Content-Security-Policy.

Import the gate types wherever HTML or theme CSS becomes a response; never
serialize raw ``body_html`` / theme values around them.
"""

from __future__ import annotations

from sane_core.render.css import (
    InvalidCssToken,
    SafeCssTokens,
    validate_css_token,
    validate_css_tokens,
)
from sane_core.render.response import (
    STRICT_CSP,
    SecurityHeadersMiddleware,
    render_html,
)
from sane_core.render.sanitizer import (
    ALLOWED_ATTRIBUTES,
    ALLOWED_TAGS,
    ALLOWED_URL_SCHEMES,
    SafeHtml,
    sanitize_html,
)

__all__ = [
    "ALLOWED_ATTRIBUTES",
    "ALLOWED_TAGS",
    "ALLOWED_URL_SCHEMES",
    "STRICT_CSP",
    "InvalidCssToken",
    "SafeCssTokens",
    "SafeHtml",
    "SecurityHeadersMiddleware",
    "render_html",
    "sanitize_html",
    "validate_css_token",
    "validate_css_tokens",
]
