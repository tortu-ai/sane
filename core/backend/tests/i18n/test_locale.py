"""Which language a request is answered in."""

from __future__ import annotations

import pytest

from sane_core.i18n.locale import (
    LocaleMiddleware,
    current_locale,
    language_of,
    negotiate,
    parse_accept_language,
    resolve_locale,
    set_current_locale,
    supported_locale,
    use_locale,
)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, []),
        ("", []),
        ("fr-CA, es;q=0.9, en;q=0.8", ["fr-CA", "es", "en"]),
        ("en;q=0.5, es", ["es", "en"]),
        ("de;q=0, *, fr;q=bad, it;q=2, es;level=1", ["es"]),
        ("x" * 600, []),
        (" , ;q=1", []),
    ],
)
def test_parse_accept_language(header: str | None, expected: list[str]) -> None:
    assert parse_accept_language(header) == expected


def test_supported_locale() -> None:
    assert supported_locale(None) is None
    assert supported_locale("") is None
    assert supported_locale("de") is None
    assert supported_locale("es-mx") == "es-MX"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("de, fr-CA;q=0.8", "fr-CA"),
        ("de", None),
        (None, None),
        ("es-419", "es-419"),
        # A region Sane can't parse still names a language it ships.
        ("fr-Toolongsubtag", "fr"),
    ],
)
def test_negotiate(header: str | None, expected: str | None) -> None:
    assert negotiate(header) == expected


def test_resolve_locale_prefers_the_user_then_the_header_then_english() -> None:
    assert resolve_locale("fr", "es") == "fr"
    assert resolve_locale(None, "es-MX, en") == "es-MX"
    assert resolve_locale("de", "it") == "en"


def test_language_of() -> None:
    assert language_of("es-MX") == "es"
    assert language_of("de") == "en"
    assert language_of(None) == "en"


def test_current_locale_follows_the_block_and_ignores_unshipped_languages() -> None:
    assert current_locale() == "en"
    with use_locale("fr-CA") as locale:
        assert locale == "fr-CA"
        set_current_locale("de")  # not shipped: no change
        assert current_locale() == "fr-CA"
        set_current_locale("es")
        assert current_locale() == "es"
    assert current_locale() == "en"
    with use_locale(None):
        assert current_locale() == "en"


async def test_middleware_passes_other_scopes_through() -> None:
    seen: list[str] = []

    async def inner(scope, receive, send) -> None:
        seen.append(scope["type"])

    async def receive() -> dict:
        return {}

    async def send(message: dict) -> None:
        return None

    await LocaleMiddleware(inner)({"type": "lifespan"}, receive, send)
    assert seen == ["lifespan"]
