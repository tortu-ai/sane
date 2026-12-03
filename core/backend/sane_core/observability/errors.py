# SPDX-License-Identifier: Apache-2.0
"""Error tracking: sentry-sdk sending to GlitchTip (or Sentry).

Off unless ``SENTRY_DSN`` is set; then :func:`init_error_tracking` initialises
sentry-sdk once per process. GlitchTip speaks the Sentry protocol, so its DSN
goes in the same variable.

Privacy settings: ``send_default_pii`` is off (no IP, user, cookies or auth
headers), local variables are not sent (a frame could hold a password or
token), request bodies are never sent, and :func:`scrub_event` drops the
query string and cookies from any request data that is left. The request id
rides along as the ``transaction_id`` tag (asgi-correlation-id sets it), so an
error in GlitchTip leads to its log lines.
"""

from __future__ import annotations

from typing import Any

import sentry_sdk

from sane_core import __version__
from sane_core.config import Settings

_initialised_dsn: str | None = None


def scrub_event(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    """Drop request parts that can hold secrets before an event leaves."""
    request = event.get("request")
    if isinstance(request, dict):
        for key in ("query_string", "cookies", "data"):
            request.pop(key, None)
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = url.split("?", 1)[0]
    return event


def init_error_tracking(settings: Settings) -> bool:
    """Initialise sentry-sdk when ``SENTRY_DSN`` is set. Returns whether it is on."""
    global _initialised_dsn  # noqa: PLW0603 — one SDK client per process
    if not settings.sentry_dsn:
        return False
    if _initialised_dsn == settings.sentry_dsn:
        return True
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.sentry_environment or settings.env,
        release=f"sane-core@{__version__}",
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=settings.sentry_traces_sample_rate,
        before_send=scrub_event,
    )
    _initialised_dsn = settings.sentry_dsn
    return True
