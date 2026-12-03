# SPDX-License-Identifier: Apache-2.0
"""CSRF protection: an Origin / Referer check on unsafe methods.

Sane signs people in with the ``sane_session`` cookie (SameSite=Lax), so a
page on another site can't make the browser send it on a cross-site POST.
SameSite doesn't cover a sibling subdomain (same site, other origin) or a
browser that ignores it, so this check closes the rest:

* Safe methods (GET, HEAD, OPTIONS, TRACE) pass.
* Otherwise the request's source origin is its ``Origin`` header, or, when a
  browser leaves that out, the origin of its ``Referer``. If that origin isn't
  one of ``ALLOWED_ORIGINS`` (or the backend's own origin), the request is
  refused with 403 ``csrf_failed`` before any route runs. ``Origin: null``
  (sandboxed frames, some redirects) is refused too.
* A request with neither header passes: browsers send ``Origin`` on every
  cross-origin POST, PUT, PATCH and DELETE, so a request without one comes
  from a non-browser client (curl, a server-side fetch), which can't be made
  to carry a victim's cookie.

Why this and not a CSRF token: the frontend reaches the API through a
same-origin proxy and server actions, the allowlist already exists for CORS,
and an origin check needs no token plumbing in the frontend or in plugins
(the approach OWASP lists as "verifying origin with standard headers").
It applies to every unsafe request, cookie or not, which also stops
login CSRF (signing a victim in to the attacker's account).
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from sane_core.errors import error_response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

CSRF_FAILED_MESSAGE = "This request came from a page that isn't allowed to make it."


def _origin_of(url: str) -> str | None:
    """Return ``scheme://host[:port]`` of ``url`` (lowercased), or None."""
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}".lower()


def _source_origin(headers: Headers) -> str | None:
    origin = headers.get("origin")
    if origin is not None:
        origin = origin.strip()
        if origin.lower() == "null":
            return "null"
        return _origin_of(origin) or "null"
    referer = headers.get("referer")
    if referer:
        return _origin_of(referer) or "null"
    return None


class OriginCheckMiddleware:
    """Refuse unsafe requests whose Origin (or Referer) isn't allowed."""

    def __init__(self, app: ASGIApp, *, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed = frozenset(
            o for o in (_origin_of(a) for a in allowed_origins if a.strip()) if o
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in SAFE_METHODS:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        source = _source_origin(headers)
        if source is None or source in self.allowed or source == self._own_origin(scope, headers):
            await self.app(scope, receive, send)
            return
        response = error_response("csrf_failed", CSRF_FAILED_MESSAGE, key="sane.error.csrf_failed")
        await response(scope, receive, send)

    @staticmethod
    def _own_origin(scope: Scope, headers: Headers) -> str | None:
        """The backend's own origin, so its docs page can still POST (dev)."""
        host = headers.get("host")
        if not host:
            return None
        return f"{scope.get('scheme', 'http')}://{host}".lower()
