# SPDX-License-Identifier: Apache-2.0
"""The languages Sane ships, and checking a user's preferred-language tag.

A preference is a BCP-47 tag (``en``, ``es-MX``, ``fr-CA``). It is accepted
when it is well formed and its primary language is one Sane ships UI strings
for; region and script subtags ride along so an app can pick a regional
variant later. The tag is stored in canonical case (``es-MX``, ``zh-Hant``).
"""

from __future__ import annotations

import re

# The UI languages Sane ships strings for. Add one here when its strings land.
SUPPORTED_LANGUAGES: tuple[str, ...] = ("en", "es", "fr")

# Primary language (2-3 letters), then optional subtags of 1-8 letters/digits.
_TAG = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*$")


class UnsupportedLanguageError(ValueError):
    """The tag is malformed, or names a language Sane doesn't ship."""


def _canonical_subtag(index: int, subtag: str) -> str:
    if index == 0:
        return subtag.lower()
    if len(subtag) == 4 and subtag.isalpha():  # script: Latn, Hant
        return subtag.title()
    if len(subtag) == 2 and subtag.isalpha():  # region: MX, CA
        return subtag.upper()
    return subtag.lower()


def normalize_language_tag(tag: str) -> str:
    """Return *tag* in canonical case, or raise :class:`UnsupportedLanguageError`."""
    cleaned = tag.strip().replace("_", "-")
    if len(cleaned) > 35 or not _TAG.fullmatch(cleaned):
        msg = f"{tag!r} isn't a language tag like 'en' or 'es-MX'."
        raise UnsupportedLanguageError(msg)
    subtags = [_canonical_subtag(i, part) for i, part in enumerate(cleaned.split("-"))]
    if subtags[0] not in SUPPORTED_LANGUAGES:
        shipped = ", ".join(SUPPORTED_LANGUAGES)
        msg = f"Sane doesn't ship {subtags[0]!r}; choose one of: {shipped}."
        raise UnsupportedLanguageError(msg)
    return "-".join(subtags)
