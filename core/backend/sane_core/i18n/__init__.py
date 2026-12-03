# SPDX-License-Identifier: Apache-2.0
"""Translations: string files per language, admin overrides, request locale.

* :mod:`~sane_core.i18n.languages`: the languages Sane ships (en, es, fr).
* :mod:`~sane_core.i18n.locale`: which language a request is answered in
  (user preference, then ``Accept-Language``, then English).
* :mod:`~sane_core.i18n.catalog`: the ``.po`` string files (Babel), the
  override layer, and :func:`translate`.
* :mod:`~sane_core.i18n.service` / :mod:`~sane_core.i18n.router`: the
  overrides table and its API (imported on their own; they need the database).

See ``docs/TRANSLATIONS.md``.
"""

from __future__ import annotations

from sane_core.i18n.catalog import (
    CatalogClashError,
    add_catalog,
    has_text,
    is_machine_translated,
    translate,
)
from sane_core.i18n.languages import (
    SUPPORTED_LANGUAGES,
    UnsupportedLanguageError,
    normalize_language_tag,
)
from sane_core.i18n.locale import (
    DEFAULT_LOCALE,
    LocaleMiddleware,
    current_locale,
    language_of,
    resolve_locale,
    use_locale,
)

__all__ = [
    "DEFAULT_LOCALE",
    "SUPPORTED_LANGUAGES",
    "CatalogClashError",
    "LocaleMiddleware",
    "UnsupportedLanguageError",
    "add_catalog",
    "current_locale",
    "has_text",
    "is_machine_translated",
    "language_of",
    "normalize_language_tag",
    "resolve_locale",
    "translate",
    "use_locale",
]
