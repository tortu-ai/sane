# SPDX-License-Identifier: Apache-2.0
"""Secure defaults: rate limits, the CSRF origin check and the HTML
sanitizer (:mod:`sane_core.security.html`, which also serves post bodies
through :class:`sane_core.render.SafeHtml`).

Security headers live with the render gate (:mod:`sane_core.render`) and the
link checker with the other URL helpers (:mod:`sane_core.net`).
"""

from sane_core.security.csrf import SIGN_IN_CALLBACK_PATHS, OriginCheckMiddleware
from sane_core.security.ratelimit import (
    RateLimitedError,
    client_ip,
    get_limiter,
    install_rate_limits,
    rate_limit,
    reset_rate_limits,
)

__all__ = [
    "SIGN_IN_CALLBACK_PATHS",
    "OriginCheckMiddleware",
    "RateLimitedError",
    "client_ip",
    "get_limiter",
    "install_rate_limits",
    "rate_limit",
    "reset_rate_limits",
]
