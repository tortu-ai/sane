# SPDX-License-Identifier: Apache-2.0
"""Logs, request ids and error tracking.

* :func:`configure_logging`: structlog JSON lines in production, readable lines
  in development, with the request id on every line.
* :class:`AccessLogMiddleware`: one ``http.request`` line per request.
* :func:`init_error_tracking`: sentry-sdk to GlitchTip, only when
  ``SENTRY_DSN`` is set.
* :func:`get_logger`: a structlog logger for new code.

Request ids come from asgi-correlation-id's middleware: an incoming
``X-Request-ID`` (a UUID or 32 hex characters) is kept, anything else is
replaced, and the id goes back out on the response and into the error
envelope's ``trace_id``.
"""

from sane_core.observability.access import ACCESS_EVENT, AccessLogMiddleware
from sane_core.observability.errors import init_error_tracking
from sane_core.observability.logs import configure_logging, get_logger

REQUEST_ID_HEADER = "X-Request-ID"

__all__ = [
    "ACCESS_EVENT",
    "REQUEST_ID_HEADER",
    "AccessLogMiddleware",
    "configure_logging",
    "get_logger",
    "init_error_tracking",
]
