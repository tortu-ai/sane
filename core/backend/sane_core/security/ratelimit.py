# SPDX-License-Identifier: Apache-2.0
"""Rate limits: one slowapi limiter for the app, keyed by client IP.

Routes opt in with a dependency, so a route needs no ``request`` parameter:

.. code-block:: python

    from sane_core.security import rate_limit

    @router.post("/login", dependencies=[Depends(rate_limit("login"))])
    async def login(...): ...

    # A limit that isn't a setting: pass it, with a scope name of its own.
    @router.post("/things", dependencies=[Depends(rate_limit("things.create", "20/hour"))])

``rate_limit("login")`` reads ``RATE_LIMIT_LOGIN`` at request time, so the
limit is overridable by env. Going over answers 429 in the shared error
envelope with a ``Retry-After`` header (seconds).

The client is the TCP peer unless that peer is one of ``TRUSTED_PROXIES``; then
the right-most X-Forwarded-For hop that isn't a trusted proxy is the client
(the hops to its left could be forged by the client itself).

Counters live in memory by default (per process). ``RATE_LIMIT_STORAGE_URI``
points them at a shared store, e.g. ``redis://redis:6379``, for several workers.

The limiter is also on ``app.state.limiter``, so slowapi's own
``@limiter.limit(...)`` decorator works too (its route needs a ``request``
parameter); its 429 uses the same envelope.
"""

from __future__ import annotations

import ipaddress
import logging
import math
import time
from collections.abc import Awaitable, Callable
from functools import lru_cache

from fastapi import FastAPI, Request
from limits import RateLimitItem, parse_many
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from starlette.responses import JSONResponse

from sane_core.config import Settings, get_settings
from sane_core.errors import SaneError, error_response

logger = logging.getLogger(__name__)

RATE_LIMITED_MESSAGE = "Too many requests. Try again later."

__all__ = [
    "RATE_LIMITED_MESSAGE",
    "RateLimitedError",
    "client_ip",
    "get_limiter",
    "hit_rate_limit",
    "install_rate_limits",
    "rate_limit",
    "reset_rate_limits",
]


class RateLimitedError(SaneError):
    """The caller went over a rate limit (429 with ``Retry-After``)."""

    slug = "rate_limited"
    status = 429

    def __init__(self, retry_after: int) -> None:
        super().__init__(RATE_LIMITED_MESSAGE, key="sane.error.rate_limited")
        self.retry_after = retry_after
        self.headers = {"Retry-After": str(retry_after)}


# ---------------------------------------------------------------------------
# Client IP
# ---------------------------------------------------------------------------


def _is_trusted(addr: str, networks: list) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(ip in net for net in networks)


def client_ip(request: Request) -> str:
    """Return the client's IP, believing X-Forwarded-For only from trusted proxies."""
    peer = request.client.host if request.client else ""
    networks = get_settings().trusted_proxy_networks
    if not networks or not _is_trusted(peer, networks):
        return peer or "unknown"
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    for hop in reversed(hops):
        if not _is_trusted(hop, networks):
            return hop
    # Every hop is a trusted proxy (or there are none): the left-most is the
    # furthest we can see.
    return hops[0] if hops else peer


# ---------------------------------------------------------------------------
# The limiter
# ---------------------------------------------------------------------------


# One limiter per storage URI (normally exactly one), built on first use.
_limiters: dict[str, Limiter] = {}


def get_limiter() -> Limiter:
    """Return the app's limiter for the configured storage."""
    uri = get_settings().rate_limit_storage_uri
    limiter = _limiters.get(uri)
    if limiter is None:
        # fixed-window works with every storage backend `limits` supports.
        limiter = Limiter(key_func=client_ip, storage_uri=uri, strategy="fixed-window")
        _limiters[uri] = limiter
    return limiter


def reset_rate_limits() -> None:
    """Clear every counter of every limiter built so far; used by tests.

    Reads no settings, so a test fixture can call it before a test sets env.
    """
    for limiter in _limiters.values():
        limiter.reset()


@lru_cache(maxsize=64)
def _parse(limit: str) -> tuple[RateLimitItem, ...]:
    return tuple(parse_many(limit))


def _retry_after(limiter: Limiter, item: RateLimitItem, *identifiers: str) -> int:
    stats = limiter.limiter.get_window_stats(item, *identifiers)
    return max(1, math.ceil(stats.reset_time - time.time()))


def rate_limit(scope: str, limit: str | None = None) -> Callable[[Request], Awaitable[None]]:
    """Return a dependency that limits a route by client IP.

    ``scope`` names the counter; routes that share a scope share counts.
    With ``limit`` left out, the limit is the ``RATE_LIMIT_<SCOPE>`` setting
    (dots become underscores), read on every request.
    """
    setting = _setting_name(scope)
    if limit is None and setting not in Settings.model_fields:
        msg = f"No setting {setting.upper()} for rate limit scope {scope!r}; pass a limit"
        raise ValueError(msg)
    if limit is not None:
        _parse(limit)  # a malformed literal fails at import time, not per request

    async def _dependency(request: Request) -> None:
        hit_rate_limit(scope, client_ip(request), limit)

    return _dependency


def hit_rate_limit(scope: str, key: str, limit: str | None = None) -> None:
    """Count one hit for ``key`` under ``scope``; raise :class:`RateLimitedError` when over.

    For limits keyed by something other than the client IP (a user id, say).
    ``limit`` defaults to the ``RATE_LIMIT_<SCOPE>`` setting, as for
    :func:`rate_limit`. Use a ``key`` that can't clash with an IP address
    (``"user:<id>"``) when the scope is also limited by IP.
    """
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    text = limit if limit is not None else getattr(settings, _setting_name(scope))
    limiter = get_limiter()
    for item in _parse(text):
        if not limiter.limiter.hit(item, scope, key):
            logger.info("ratelimit.exceeded scope=%s limit=%s", scope, item)
            raise RateLimitedError(_retry_after(limiter, item, scope, key))


def _setting_name(scope: str) -> str:
    return "rate_limit_" + scope.replace(".", "_").replace("-", "_")


# ---------------------------------------------------------------------------
# App wiring
# ---------------------------------------------------------------------------


async def _slowapi_exceeded(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Envelope a 429 raised by slowapi's own ``@limiter.limit`` decorator."""
    retry_after = 1
    current = getattr(request.state, "view_rate_limit", None)
    if current is not None:
        retry_after = _retry_after(request.app.state.limiter, current[0], *current[1])
    logger.info("ratelimit.exceeded scope=%s limit=%s", request.url.path, exc.detail)
    return error_response(
        "rate_limited",
        RATE_LIMITED_MESSAGE,
        headers={"Retry-After": str(retry_after)},
        key="sane.error.rate_limited",
    )


def install_rate_limits(app: FastAPI) -> None:
    """Put the limiter on ``app.state`` and envelope slowapi's 429."""
    limiter = get_limiter()
    limiter.enabled = get_settings().rate_limit_enabled
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _slowapi_exceeded)  # type: ignore[arg-type]
