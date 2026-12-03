"""Preferred-language tags: well formed, and a language Sane ships."""

from __future__ import annotations

import pytest

from sane_core.users import SUPPORTED_LANGUAGES, UnsupportedLanguageError, normalize_language_tag

pytestmark = pytest.mark.asvs("V2.2.1")


def test_sane_ships_english_spanish_and_french() -> None:
    assert SUPPORTED_LANGUAGES == ("en", "es", "fr")


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("en", "en"),
        ("EN", "en"),
        (" es-mx ", "es-MX"),
        ("fr_ca", "fr-CA"),
        ("es-419", "es-419"),
        ("fr-latn-FR", "fr-Latn-FR"),
        ("en-GB-oxendict", "en-GB-oxendict"),
    ],
)
def test_good_tags_come_back_in_canonical_case(tag: str, expected: str) -> None:
    assert normalize_language_tag(tag) == expected


@pytest.mark.parametrize("tag", ["", "e", "english", "en--US", "en-", "-en", "en US", "x" * 40])
def test_malformed_tags_are_refused(tag: str) -> None:
    with pytest.raises(UnsupportedLanguageError, match="isn't a language tag"):
        normalize_language_tag(tag)


@pytest.mark.parametrize("tag", ["de", "de-DE", "pt-BR", "zh-Hant"])
def test_languages_sane_does_not_ship_are_refused(tag: str) -> None:
    with pytest.raises(UnsupportedLanguageError, match="doesn't ship"):
        normalize_language_tag(tag)
