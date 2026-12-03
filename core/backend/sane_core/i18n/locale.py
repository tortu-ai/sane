# SPDX-License-Identifier: Apache-2.0
"""Which language a request is answered in.

The order is: the signed-in user's preferred language, then the request's
``Accept-Language`` header, then English. :class:`LocaleMiddleware` sets the
request's language from the header; :func:`sane_core.auth.deps.get_current_user`
switches it to the user's preference once it knows who is asking. Code reads
the result with :func:`current_locale`.

A locale here is a BCP-47 tag (``es-MX``). Its primary language picks the
strings; the full tag is kept for formatting dates and numbers.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from babel.core import negotiate_locale
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from sane_core.i18n.languages import (
    SUPPORTED_LANGUAGES,
    UnsupportedLanguageError,
    normalize_language_tag,
)

DEFAULT_LOCALE = "en"

# Ignore absurd headers rather than parse them.
_MAX_HEADER = 512
_MAX_ENTRIES = 20

_locale_var: ContextVar[str | None] = ContextVar("sane_locale", default=None)


def _quality(params: list[str]) -> float | None:
    for param in params:
        name, _, value = param.partition("=")
        if name.strip().lower() == "q":
            try:
                quality = float(value.strip())
            except ValueError:
                return None
            return quality if 0.0 <= quality <= 1.0 else None
    return 1.0


def parse_accept_language(header: str | None) -> list[str]:
    """The tags in an ``Accept-Language`` header, most wanted first.

    Entries with ``q=0``, a bad ``q`` or the ``*`` wildcard are dropped.
    """
    if not header or len(header) > _MAX_HEADER:
        return []
    weighted: list[tuple[float, int, str]] = []
    for position, entry in enumerate(header.split(",")[:_MAX_ENTRIES]):
        tag, *params = (part.strip() for part in entry.split(";"))
        quality = _quality(params)
        if not tag or tag == "*" or not quality:
            continue
        weighted.append((-quality, position, tag))
    return [tag for _, _, tag in sorted(weighted)]


def supported_locale(tag: str | None) -> str | None:
    """*tag* in canonical case if Sane ships its language, else ``None``."""
    if not tag:
        return None
    try:
        return normalize_language_tag(tag)
    except UnsupportedLanguageError:
        return None


def negotiate(accept_language: str | None) -> str | None:
    """The best locale Sane can serve for an ``Accept-Language`` header.

    Keeps the region when the first acceptable tag has one (``es-MX``), so
    dates and numbers can follow it; ``None`` when nothing matches.
    """
    wanted = parse_accept_language(accept_language)
    for tag in wanted:
        exact = supported_locale(tag)
        if exact is not None:
            return exact
    # A tag Sane can't take as given (a malformed region, say) may still
    # name a shipped language; let Babel match on the primary language.
    primaries = [tag.split("-")[0].split("_")[0].lower() for tag in wanted]
    return negotiate_locale(primaries, list(SUPPORTED_LANGUAGES))


def resolve_locale(preferred: str | None, accept_language: str | None) -> str:
    """User preference, then ``Accept-Language``, then English."""
    return supported_locale(preferred) or negotiate(accept_language) or DEFAULT_LOCALE


def language_of(locale: str | None) -> str:
    """The primary language of *locale* if Sane ships it, else English."""
    canonical = supported_locale(locale)
    return canonical.split("-")[0] if canonical else DEFAULT_LOCALE


def current_locale() -> str:
    """The locale the current request is answered in (English outside one)."""
    return _locale_var.get() or DEFAULT_LOCALE


def set_current_locale(locale: str | None) -> None:
    """Answer the rest of the current request in *locale*, if Sane ships it."""
    canonical = supported_locale(locale)
    if canonical is not None:
        _locale_var.set(canonical)


@contextmanager
def use_locale(locale: str | None) -> Iterator[str]:
    """Run a block in *locale* (unsupported or ``None`` means English)."""
    token = _locale_var.set(supported_locale(locale) or DEFAULT_LOCALE)
    try:
        yield current_locale()
    finally:
        _locale_var.reset(token)


class LocaleMiddleware:
    """Set the request's locale from ``Accept-Language`` (pure ASGI)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        locale = negotiate(Headers(scope=scope).get("accept-language"))
        with use_locale(locale):
            await self.app(scope, receive, send)
