# SPDX-License-Identifier: Apache-2.0
"""The languages Sane ships, and checking a user's preferred-language tag.

Moved to :mod:`sane_core.i18n.languages`; this name is kept so existing
imports keep working.
"""

from __future__ import annotations

from sane_core.i18n.languages import (
    SUPPORTED_LANGUAGES,
    UnsupportedLanguageError,
    normalize_language_tag,
)

__all__ = ["SUPPORTED_LANGUAGES", "UnsupportedLanguageError", "normalize_language_tag"]
