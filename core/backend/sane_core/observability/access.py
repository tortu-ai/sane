# SPDX-License-Identifier: Apache-2.0
"""One access-log line per HTTP request.

Logged as event ``http.request`` on the ``sane.access`` logger with
``method``, ``route`` (the route template, e.g. ``/api/v1/content/{post_id}``,
or ``<unmatched>`` when no route ran: a 404, or a request the CSRF check or
the tenancy firewall refused first), ``status`` and
``duration_ms``, plus the ``request_id`` every line carries. Never the raw
path, query string, headers, cookies or client address: ids and tokens in
paths stay out because the template is logged, not the path.

Helm counts an app's traffic from these lines (one per request, grouped by
``route`` and ``status``).
"""

from __future__ import annotations

import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from sane_core.observability.logs import get_logger

ACCESS_EVENT = "http.request"
UNMATCHED_ROUTE = "<unmatched>"

_log = get_logger("sane.access")


def route_template(scope: Scope) -> str:
    """Return the full route template of the request, e.g. ``/api/v1/things/{id}``.

    The router writes the matched route into the request's scope. That route's
    own template may be relative to the router it was included in (FastAPI
    keeps included routers nested), so the part of the real path in front of
    it is kept as the prefix. A path parameter that belongs to the prefix is
    put back as ``{name}`` too, so no id from the path is logged.
    """
    route = scope.get("route")
    template = getattr(route, "path_format", getattr(route, "path", None))
    if template is None:
        return UNMATCHED_ROUTE
    path: str = scope.get("path", "")
    params: dict = scope.get("path_params") or {}
    rendered = template
    for name, value in params.items():
        rendered = rendered.replace("{" + name + "}", str(value))
    if not rendered:
        prefix = path
    elif path.endswith(rendered):
        prefix = path[: len(path) - len(rendered)]
    else:
        return template
    leftover = {str(v): k for k, v in params.items() if "{" + k + "}" not in template}
    prefix = "/".join(
        "{" + leftover[seg] + "}" if seg in leftover else seg for seg in prefix.split("/")
    )
    return prefix + template


class AccessLogMiddleware:
    """Log method, route template, status and duration for every request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status = 500  # what the client gets if the app raises before answering

        async def send_and_record(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_record)
        finally:
            _log.info(
                ACCESS_EVENT,
                method=scope["method"],
                route=route_template(scope),
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 1),
            )
