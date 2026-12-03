"""HTML response producer + Content-Security-Policy middleware.

``render_html`` is the *only* sanctioned way to emit a ``text/html`` response
from sane-core. It refuses anything that is not a :class:`SafeHtml`, so a
caller cannot hand it a raw string — the string must first pass through
``SafeHtml(...)`` (which sanitizes). It also stamps the restrictive CSP.

``SecurityHeadersMiddleware`` guarantees the audit's third requirement (CSP
was absent → present): every response leaves with a restrictive
``Content-Security-Policy`` plus ``X-Content-Type-Options`` / ``X-Frame-Options``,
unless a handler already set its own (``render_html`` does).

Note on scope: sane-core is a JSON API — the only HTML it serves today is the
FastAPI docs UI (dev/non-prod only). The middleware therefore emits a relaxed,
Swagger-compatible policy on the docs routes and the strict policy everywhere
else. The strict policy is what protects any future first-party HTML endpoint
and is what ``render_html`` applies.
"""

from __future__ import annotations

from fastapi.responses import HTMLResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from sane_core.render.sanitizer import SafeHtml

# Restrictive default. No scripts at all (sanitized HTML never contains any),
# no plugins, no framing, forms only back to same-origin. Inline styles are
# allowed because theme tokens render as inline CSS custom properties (already
# gated by SafeCssTokens).
STRICT_CSP = (
    "default-src 'none'; "
    "script-src 'none'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)

# Relaxed policy for the FastAPI docs UI (Swagger/ReDoc pull JS+CSS from
# jsdelivr and use inline bootstrap). Only served in non-prod.
_DOCS_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://fastapi.tiangolo.com; "
    "worker-src 'self' blob:; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)

_DOCS_PATHS = frozenset({"/docs", "/redoc", "/docs/oauth2-redirect"})


def _is_docs_path(path: str) -> bool:
    return path in _DOCS_PATHS or path.startswith("/openapi")


def render_html(content: SafeHtml, *, status_code: int = 200) -> HTMLResponse:
    """Build the sole sanctioned ``text/html`` response.

    Requires a :class:`SafeHtml` — passing a raw ``str`` is a ``TypeError``.
    That is the choke point: to emit HTML you must first construct
    ``SafeHtml(...)``, which sanitizes. Sets the strict CSP explicitly so the
    header is present even if the middleware is somehow absent.
    """
    if not isinstance(content, SafeHtml):
        raise TypeError(
            "render_html requires a SafeHtml value (got "
            f"{type(content).__name__}). Wrap content in SafeHtml(...) so it is "
            "sanitized before it becomes a response."
        )
    response = HTMLResponse(content=str(content), status_code=status_code)
    response.headers["Content-Security-Policy"] = STRICT_CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach CSP + hardening headers to every response that lacks them."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        if "content-security-policy" not in response.headers:
            response.headers["Content-Security-Policy"] = (
                _DOCS_CSP if _is_docs_path(request.url.path) else STRICT_CSP
            )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response
