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
* A POST to one of the sign-in callbacks in ``SIGN_IN_CALLBACK_PATHS`` passes
  whatever its origin. A provider that answers with OIDC
  ``response_mode=form_post`` (Sign in with Apple, or Microsoft when asked)
  has the browser POST the code from the provider's own page, so its Origin
  is the provider's and the check would refuse every such sign-in. Those
  routes prove the request themselves: the callback compares the ``state``
  it receives with the sealed, httpOnly state cookie and redeems the code
  with the PKCE verifier sealed beside it, so a forged POST gets nowhere.
  The list is explicit and short on purpose: only POST, only those exact
  paths (``{name}`` matches one path segment), and nothing else a plugin
  serves.

Why this and not a CSRF token: the frontend reaches the API through a
same-origin proxy and server actions, the allowlist already exists for CORS,
and an origin check needs no token plumbing in the frontend or in plugins
(the approach OWASP lists as "verifying origin with standard headers").
It applies to every unsafe request, cookie or not, which also stops
login CSRF (signing a victim in to the attacker's account).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from sane_core.errors import error_response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

CSRF_FAILED_MESSAGE = "This request came from a page that isn't allowed to make it."

# Sign-in callbacks a provider may POST back to (form_post). Keep this list to
# routes that check a sealed state cookie and a PKCE verifier; see the module
# docstring. The account-connect callback is not here: it is a signed-in
# user's GET and stays checked.
SIGN_IN_CALLBACK_PATHS: tuple[str, ...] = ("/api/v1/auth/oauth/{provider}/callback",)

# The only method an exempt path is exempt for: form_post is a POST.
EXEMPT_METHOD = "POST"

_PLACEHOLDER = re.compile(r"\{[^/{}]+\}")


def _path_pattern(template: str) -> re.Pattern[str]:
    """Compile ``/a/{b}/c`` to a regex where ``{b}`` is exactly one segment."""
    parts = _PLACEHOLDER.split(template)
    return re.compile("[^/]+".join(re.escape(p) for p in parts))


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

    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_origins: Iterable[str],
        exempt_paths: Iterable[str] = (),
    ) -> None:
        self.app = app
        self.allowed = frozenset(
            o for o in (_origin_of(a) for a in allowed_origins if a.strip()) if o
        )
        self.exempt = tuple(_path_pattern(p) for p in exempt_paths)

    def is_exempt(self, method: str, path: str) -> bool:
        """True for a POST to one of the exempt paths (exact match)."""
        return method == EXEMPT_METHOD and any(p.fullmatch(path) for p in self.exempt)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in SAFE_METHODS
            or self.is_exempt(scope["method"], scope["path"])
        ):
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
