"""HTML response producer + Content-Security-Policy middleware.

``render_html`` is the *only* sanctioned way to emit a ``text/html`` response
from sane-core. It refuses anything that is not a :class:`SafeHtml`, so a
caller cannot hand it a raw string — the string must first pass through
``SafeHtml(...)`` (which sanitizes). It also stamps the restrictive CSP.

``SecurityHeadersMiddleware`` guarantees the audit's third requirement (CSP
was absent → present): every response leaves with a restrictive
``Content-Security-Policy`` plus the hardening headers built with ``secure``
(``X-Content-Type-Options``, ``X-Frame-Options``, ``Referrer-Policy`` and
friends, and HSTS in production), unless a handler already set its own
(``render_html`` sets its CSP).

Note on scope: sane-core is a JSON API — the only HTML it serves today is the
FastAPI docs UI (dev/non-prod only). The middleware therefore emits a relaxed,
Swagger-compatible policy on the docs routes and the strict policy everywhere
else. The strict policy is what protects any future first-party HTML endpoint
and is what ``render_html`` applies.
"""

from __future__ import annotations

from fastapi.responses import HTMLResponse
from secure import (
    CrossOriginOpenerPolicy,
    CrossOriginResourcePolicy,
    PermissionsPolicy,
    ReferrerPolicy,
    Secure,
    StrictTransportSecurity,
    XContentTypeOptions,
    XFrameOptions,
    XPermittedCrossDomainPolicies,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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


def _hardening_headers(*, hsts: bool) -> list[tuple[bytes, bytes]]:
    """The non-CSP security headers, built with ``secure``.

    HSTS is sent only when ``hsts`` is set (production, behind TLS): a browser
    that saw it would refuse plain http to that host for a year.

    Cross-Origin-Resource-Policy is ``same-site``, not ``same-origin``: the
    screens may call the API on another port or subdomain of the same site
    (``NEXT_PUBLIC_API_URL``, ``localhost:3000`` and ``:8000`` in development)
    and show an image it serves. Another site can't embed an API response.
    """
    policy = Secure(
        xcto=XContentTypeOptions(),
        xfo=XFrameOptions().deny(),
        referrer=ReferrerPolicy().strict_origin_when_cross_origin(),
        coop=CrossOriginOpenerPolicy().same_origin(),
        corp=CrossOriginResourcePolicy().same_site(),
        permissions=PermissionsPolicy().geolocation().camera().microphone().payment().usb(),
        xpcdp=XPermittedCrossDomainPolicies(),
        hsts=StrictTransportSecurity().max_age(31_536_000) if hsts else None,
    )
    return [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in policy.headers.items()]


class SecurityHeadersMiddleware:
    """Attach CSP + hardening headers to every response that lacks them.

    A pure ASGI middleware (no ``BaseHTTPMiddleware`` buffering). Headers a
    handler already set win: ``render_html`` sets its own CSP, and a plugin
    route may set its own framing policy. The hardening set comes from
    ``secure`` (X-Content-Type-Options, X-Frame-Options DENY, Referrer-Policy,
    Cross-Origin-Opener-Policy, Cross-Origin-Resource-Policy, Permissions-Policy,
    X-Permitted-Cross-Domain-Policies, and HSTS when ``hsts=True``).
    """

    def __init__(self, app: ASGIApp, *, hsts: bool = False) -> None:
        self.app = app
        self._headers = _hardening_headers(hsts=hsts)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        csp = (_DOCS_CSP if _is_docs_path(scope["path"]) else STRICT_CSP).encode("latin-1")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                for name, value in [(b"content-security-policy", csp), *self._headers]:
                    if name not in present:
                        headers.append((name, value))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)
