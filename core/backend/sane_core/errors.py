# SPDX-License-Identifier: Apache-2.0
"""Substrate-level error surface — the shared ``{error, message, hint?, trace_id}``
envelope plus the core ``SaneError`` domain-exception hierarchy and its FastAPI
handler wiring (roadmap P3, sibling of #535).

Promoted from two proven designs:

* CareerForge's ``cf/cf/errors.py`` — the toast-able envelope + slug→status map.
  The tenancy keystone (#533) first promoted a firewall-scoped copy into
  ``sane_core.tenancy.errors``; this hoists the envelope up to the substrate so
  core routes — not just the tenancy firewall — share one shape.
  ``sane_core.tenancy.errors`` now re-exports :func:`envelope` /
  :func:`error_response` from here and keeps only its scoped ``SLUG_STATUS``.
* mytheon's ``kernel/api/errors.py`` — ``register_exception_handlers(app)``
  mapping domain exceptions to 404 / 403 / 422.

Wired into ``create_sane_app`` so an unhandled :class:`SaneError` from a core
route becomes a consistent enveloped response carrying a ``trace_id`` instead of
FastAPI's bare ``{"detail": ...}`` or an untyped 500. Purely additive: existing
successful responses and the plugin-route error boundary are untouched.

Translated messages: ``error`` stays a stable machine slug; ``message`` (and
``hint``) are in the request's language (:mod:`sane_core.i18n`). Sane's own
errors carry a string ``key`` (``sane.error.unknown_role``) and ``params``; an
error without a key keeps its own text in English and, in another language,
falls back to the slug's generic message (``sane.error.<slug>``) when there is
one. Every error response says its language in ``Content-Language``.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping

from asgi_correlation_id import correlation_id
from fastapi import FastAPI, Request
from starlette.responses import JSONResponse

__all__ = [
    "SLUG_STATUS",
    "AuthzError",
    "NotFoundError",
    "SaneError",
    "ValidationError",
    "envelope",
    "error_response",
    "localized_message",
    "register_exception_handlers",
]

# Standard slug -> default HTTP status (promoted from CF's map). The tenancy
# firewall's ``persona_*`` slugs resolve here too, so its ``error_response``
# calls keep their statuses after the envelope was hoisted to the substrate.
SLUG_STATUS: dict[str, int] = {
    "auth_required": 401,
    "not_authenticated": 401,
    "persona_required": 403,
    "group_required": 403,
    "group_forbidden": 403,
    "persona_forbidden": 403,
    "persona_inactive": 409,
    "persona_not_found": 404,
    "admin_required": 403,
    "two_step_setup_required": 403,
    "not_allowed": 403,
    "not_found": 404,
    "csrf_failed": 403,
    "validation_error": 422,
    "rate_limited": 429,
    "not_implemented": 501,
    "internal_error": 500,
}


def envelope(error: str, message: str, hint: str | None = None) -> dict:
    """Build the error body with a ``trace_id``.

    Inside a request the ``trace_id`` is the request id (the ``X-Request-ID``
    response header, and the ``request_id`` on that request's log lines), so a
    toast's id finds the logs. Outside one it is a fresh UUID.
    """
    trace_id = correlation_id.get() or str(uuid.uuid4())
    body: dict = {"error": error, "message": message, "trace_id": trace_id}
    if hint is not None:
        body["hint"] = hint
    return body


def localized_message(
    slug: str,
    message: str = "",
    *,
    key: str | None = None,
    params: Mapping[str, object] | None = None,
    locale: str | None = None,
) -> str:
    """The human message for an error, in *locale* (default: the request's).

    With a *key* that has text, that text (overrides first, then the string
    files, English as the fallback). Without one, *message* in English and
    the slug's generic ``sane.error.<slug>`` text in other languages, when
    there is one. Never empty.
    """
    from sane_core.i18n.catalog import has_text, translate  # noqa: PLC0415 — import cycle
    from sane_core.i18n.locale import DEFAULT_LOCALE, current_locale, language_of  # noqa: PLC0415

    locale = locale or current_locale()
    values = dict(params or {})
    if key and has_text(key):
        return translate(key, locale, values)
    generic = f"sane.error.{slug}"
    if (language_of(locale) != DEFAULT_LOCALE or not message) and has_text(generic):
        return translate(generic, locale, values)
    return message or slug.replace("_", " ").capitalize()


def error_response(
    error: str,
    message: str,
    *,
    status: int | None = None,
    hint: str | None = None,
    headers: Mapping[str, str] | None = None,
    key: str | None = None,
    params: Mapping[str, object] | None = None,
    hint_key: str | None = None,
) -> JSONResponse:
    """Build a ``JSONResponse`` carrying the shared error envelope.

    ``status`` defaults from :data:`SLUG_STATUS` (400 for an unknown slug).
    ``headers`` are added to the response (e.g. ``Retry-After`` on a 429).
    ``message`` and ``hint`` are translated as :func:`localized_message`
    says; ``key``/``hint_key`` name their strings and ``params`` fill them.
    """
    from sane_core.i18n.catalog import has_text, translate  # noqa: PLC0415 — import cycle
    from sane_core.i18n.locale import current_locale  # noqa: PLC0415

    locale = current_locale()
    text = localized_message(error, message, key=key, params=params, locale=locale)
    if hint_key and has_text(hint_key):
        hint = translate(hint_key, locale, dict(params or {}))
    all_headers = {"Content-Language": locale, **(headers or {})}
    return JSONResponse(
        status_code=status or SLUG_STATUS.get(error, 400),
        content=envelope(error, text, hint),
        headers=all_headers,
    )


class SaneError(Exception):
    """Base class for core domain errors that map to an HTTP response.

    Subclasses declare an envelope ``slug`` and HTTP ``status``; the message is
    ``str(exc)`` and an optional ``hint`` rides along in the envelope. A bare
    :class:`SaneError` is a generic 500.
    """

    slug: str = "internal_error"
    status: int = 500
    # Extra response headers for this error (e.g. Retry-After); None for most.
    headers: Mapping[str, str] | None = None

    def __init__(
        self,
        message: str = "",
        *,
        hint: str | None = None,
        key: str | None = None,
        params: Mapping[str, object] | None = None,
    ) -> None:
        """*key* names the message's string (``sane.error.unknown_role``) and
        *params* fill its placeholders. With a key and no *message*, the
        English text becomes the message (what ``str(exc)`` and logs show);
        the response is translated either way.
        """
        if key and not message:
            from sane_core.i18n.catalog import translate  # noqa: PLC0415 — import cycle

            message = translate(key, "en", dict(params or {}), default="")
        super().__init__(message)
        self.hint = hint
        self.key = key
        self.params: dict[str, object] = dict(params or {})

    def localized_message(self, locale: str | None = None) -> str:
        """This error's message in *locale* (default: the request's)."""
        return localized_message(
            self.slug, str(self), key=self.key, params=self.params, locale=locale
        )


class NotFoundError(SaneError):
    """The requested resource does not exist (or is outside the caller's scope)."""

    slug = "not_found"
    status = 404


class AuthzError(SaneError):
    """The caller may not perform this specific action."""

    slug = "not_allowed"
    status = 403


class ValidationError(SaneError):
    """A domain-level validation rule was violated — distinct from FastAPI /
    Pydantic's own request-model 422 handling."""

    slug = "validation_error"
    status = 422


def register_exception_handlers(app: FastAPI) -> None:
    """Wire core domain errors onto ``app`` as enveloped JSON responses.

    A raised :class:`SaneError` (or subclass — matched via the exception MRO)
    becomes ``{error, message, hint?, trace_id}`` at its declared status:
    :class:`NotFoundError` → 404, :class:`AuthzError` → 403,
    :class:`ValidationError` → 422, bare :class:`SaneError` → 500. Idempotent
    and additive: successful responses and the plugin-route boundary are
    untouched.
    """

    @app.exception_handler(SaneError)
    async def _sane_error(request: Request, exc: SaneError) -> JSONResponse:
        return error_response(
            exc.slug,
            str(exc),
            status=exc.status,
            hint=exc.hint,
            headers=exc.headers,
            key=exc.key,
            params=exc.params,
        )
