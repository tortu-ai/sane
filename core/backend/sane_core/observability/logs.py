# SPDX-License-Identifier: Apache-2.0
"""Structured logs with structlog, carrying the request id on every line.

:func:`configure_logging` puts one handler on the root logger, so both kinds of
logger come out the same way:

* ``structlog.get_logger(__name__)`` (new code): ``log.info("thing.done", id=x)``
* ``logging.getLogger(__name__)`` (existing code): its ``%s`` message becomes
  the ``event`` field.

Production (``LOG_FORMAT=auto`` with ``ENV=production``, or ``LOG_FORMAT=json``)
writes one JSON object per line; development writes readable lines. Every line
gets ``timestamp`` (UTC), ``level``, ``logger`` and, inside a request,
``request_id`` (the X-Request-ID that asgi-correlation-id set).

Keys that look like secrets (password, token, secret, cookie, authorization,
api key, DSN) are replaced with ``[redacted]``, and an ``email`` key is
redacted at INFO and above. That covers structured fields only: messages
themselves must never carry secrets, tokens, passwords or emails at INFO.

uvicorn's own access log is turned off: it prints the full URL, query string
included (an OAuth callback's ``code`` would land there). The access line from
:class:`sane_core.observability.AccessLogMiddleware` replaces it. httpx's
per-request INFO lines (full outbound URLs) are raised to WARNING for the same
reason.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from typing import Any

import structlog
from asgi_correlation_id import correlation_id

from sane_core.config import Settings

REDACTED = "[redacted]"

_SECRET_KEYS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "id_token",
        "authorization",
        "cookie",
        "set_cookie",
        "api_key",
        "apikey",
        "dsn",
        "client_secret",
    }
)
_PII_KEYS = frozenset({"email"})

# Marks the handler this module owns, so reconfiguring replaces only it (and
# never, say, pytest's capture handler).
_HANDLER_FLAG = "_sane_log_handler"


class _StderrHandler(logging.StreamHandler):
    """Write to whatever ``sys.stderr`` is when a line is emitted.

    A plain StreamHandler keeps the stream it was made with; if that is later
    swapped and closed (test capture, a reloader), logging breaks.
    """

    @property  # type: ignore[override]
    def stream(self):
        return sys.stderr

    @stream.setter
    def stream(self, _value) -> None:
        return


def _add_request_id(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    request_id = correlation_id.get()
    if request_id:
        event_dict.setdefault("request_id", request_id)
    return event_dict


def _redact(
    _logger: Any, method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict):
        name = key.lower().replace("-", "_")
        if (
            name in _SECRET_KEYS
            or name.endswith(("_password", "_secret", "_token"))
            or (name in _PII_KEYS and method != "debug")
        ):
            event_dict[key] = REDACTED
    return event_dict


def _shared_processors() -> list:
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _add_request_id,
        _redact,
    ]


def configure_logging(settings: Settings) -> None:
    """Route every log line through structlog. Safe to call more than once."""
    shared = _shared_processors()
    structlog.configure(
        processors=[*shared, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    if settings.log_json:
        render = [structlog.processors.format_exc_info, structlog.processors.JSONRenderer()]
    else:
        render = [structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())]
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *render],
    )
    handler = _StderrHandler()
    handler.setFormatter(formatter)
    setattr(handler, _HANDLER_FLAG, True)

    root = logging.getLogger()
    for old in [h for h in root.handlers if getattr(h, _HANDLER_FLAG, False)]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(settings.log_level)

    # uvicorn's error log flows through the root handler; its access log is
    # replaced by ours (it would print query strings).
    for name in ("uvicorn", "uvicorn.error"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    # httpx logs every outbound request's full URL at INFO; keep only problems.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a structlog logger (``log.info("event.name", key=value)``)."""
    return structlog.stdlib.get_logger(name)
