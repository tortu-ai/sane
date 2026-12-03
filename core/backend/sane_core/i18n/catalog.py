# SPDX-License-Identifier: Apache-2.0
"""String files, the override layer, and looking a string up.

Sane and each app keep their words in gettext ``.po`` files, one per
language, laid out the way Babel expects::

    locales/<language>/LC_MESSAGES/<domain>.po

The ``msgid`` is a stable dotted key (``sane.error.not_found``), never the
English sentence, so a wording change never breaks a lookup and the same key
works in the screens' message files and in the overrides table. Keys start
with their owner (``sane.``, ``bugout.``), like permission keys, so two
catalogs never claim the same key.

English is the base: every key has English text, and a language missing a key
falls back to English. Overrides an admin saves in the database
(:mod:`sane_core.i18n.service`) sit on top of the files and win over them.

A language whose file is a machine translation says so in the file's header
comment (a line starting ``MACHINE-TRANSLATED``) until a person has checked it.
"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from babel.messages.pofile import read_po

from sane_core.i18n.languages import SUPPORTED_LANGUAGES
from sane_core.i18n.locale import DEFAULT_LOCALE, current_locale, language_of

logger = logging.getLogger(__name__)

SANE_DOMAIN = "sane"
SANE_LOCALES_DIR = Path(__file__).parent / "locales"
MACHINE_TRANSLATED_MARK = "MACHINE-TRANSLATED"

# A key: an owner, a dot, then dot-separated parts.
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[A-Za-z0-9_-]+)+$")
KEY_MAX = 200
# A placeholder Sane fills in: "{role}". Nothing fancier, so text can't reach
# into the values it is given.
_PLACEHOLDER = re.compile(r"(?<!\{)\{([A-Za-z_][A-Za-z0-9_]*)\}(?!\})")
_ANY_FIELD = re.compile(r"(?<!\{)\{(?!\{)([^{}]*)\}")


class CatalogClashError(ValueError):
    """A catalog uses a key another catalog already defines."""


@dataclass
class _Catalogs:
    # language -> key -> text, from the files
    files: dict[str, dict[str, str]] = field(default_factory=dict)
    # key -> the domain whose catalog defined it
    owners: dict[str, str] = field(default_factory=dict)
    # (domain, language) pairs still waiting for a human check
    machine_translated: set[tuple[str, str]] = field(default_factory=set)
    # language -> key -> text, from the overrides table
    overrides: dict[str, dict[str, str]] = field(default_factory=dict)
    sane_loaded: bool = False


_state = _Catalogs()
_lock = threading.Lock()


def _read(path: Path) -> tuple[dict[str, str], bool]:
    with path.open("rb") as handle:
        catalog = read_po(handle)
    texts = {str(message.id): str(message.string) for message in catalog if message.id}
    marked = MACHINE_TRANSLATED_MARK in (catalog.header_comment or "")
    return texts, marked


def add_catalog(directory: Path | str, *, domain: str) -> list[str]:
    """Load ``<directory>/<language>/LC_MESSAGES/<domain>.po`` for each language.

    An app calls this once at startup with its own ``locales`` folder and its
    id as *domain*. Loading the same domain again replaces its strings.
    Returns the languages found. Raises :class:`CatalogClashError` when a key
    belongs to another domain, and ``ValueError`` for a malformed key or a
    domain with no English file.
    """
    base = Path(directory)
    found: dict[str, tuple[dict[str, str], bool]] = {}
    for language in SUPPORTED_LANGUAGES:
        path = base / language / "LC_MESSAGES" / f"{domain}.po"
        if path.is_file():
            found[language] = _read(path)
    if DEFAULT_LOCALE not in found:
        msg = f"Catalog {domain!r} has no English file under {base}."
        raise ValueError(msg)
    keys = set().union(*(texts for texts, _ in found.values()))
    bad = sorted(key for key in keys if not is_valid_key(key))
    if bad:
        msg = f"Catalog {domain!r} has keys that aren't dotted keys: {', '.join(bad[:5])}."
        raise ValueError(msg)
    with _lock:
        _ensure_sane_loaded()
        taken = sorted(k for k in keys if _state.owners.get(k, domain) != domain)
        if taken:
            owner = _state.owners[taken[0]]
            msg = f"Catalog {domain!r} reuses keys from {owner!r}: {', '.join(taken[:5])}."
            raise CatalogClashError(msg)
        _install(domain, found)
    return sorted(found)


def _install(domain: str, found: dict[str, tuple[dict[str, str], bool]]) -> None:
    old = {key for key, owner in _state.owners.items() if owner == domain}
    for texts in _state.files.values():
        for key in old:
            texts.pop(key, None)
    _state.machine_translated = {p for p in _state.machine_translated if p[0] != domain}
    for language, (texts, marked) in found.items():
        _state.files.setdefault(language, {}).update(texts)
        if marked:
            _state.machine_translated.add((domain, language))
    for key in found[DEFAULT_LOCALE][0]:
        _state.owners[key] = domain


def _ensure_sane_loaded() -> None:
    if not _state.sane_loaded:
        _state.sane_loaded = True
        found = {}
        for path in sorted(SANE_LOCALES_DIR.glob(f"*/LC_MESSAGES/{SANE_DOMAIN}.po")):
            found[path.parent.parent.name] = _read(path)
        _install(SANE_DOMAIN, found)


def _files() -> dict[str, dict[str, str]]:
    if not _state.sane_loaded:
        with _lock:
            _ensure_sane_loaded()
    return _state.files


def reset_catalogs() -> None:
    """Forget every loaded catalog and override (tests)."""
    with _lock:
        _state.files.clear()
        _state.owners.clear()
        _state.machine_translated.clear()
        _state.overrides.clear()
        _state.sane_loaded = False


# -- keys and placeholders -------------------------------------------------------


def is_valid_key(key: str) -> bool:
    """Whether *key* is a dotted key Sane accepts (``sane.error.not_found``)."""
    return len(key) <= KEY_MAX and KEY_PATTERN.fullmatch(key) is not None


def placeholders(text: str) -> set[str]:
    """The ``{name}`` placeholders in *text*."""
    return set(_PLACEHOLDER.findall(text))


def unsafe_fields(text: str) -> list[str]:
    """Fields in *text* that aren't a plain ``{name}`` (``{0}``, ``{a.b}``, ``{x!r}``)."""
    return [f for f in _ANY_FIELD.findall(text) if not re.fullmatch(r"[A-Za-z_]\w*", f)]


class _KeepMissing(dict):
    def __missing__(self, name: str) -> str:
        return "{" + name + "}"


def _fill(text: str, params: dict[str, object] | None) -> str:
    """Put *params* into *text*; a missing one stays as ``{name}``.

    Values are turned into plain strings first, and only plain ``{name}``
    fields are filled, so a stored text can't reach attributes of a value.
    """
    if unsafe_fields(text):
        return text
    values = _KeepMissing({name: str(value) for name, value in (params or {}).items()})
    try:
        return text.format_map(values)
    except ValueError:  # a lone brace: show the text as it is
        return text


# -- lookups -------------------------------------------------------------------


def known_keys() -> frozenset[str]:
    """Every key with English text in a loaded catalog."""
    return frozenset(_files().get(DEFAULT_LOCALE, {}))


def file_text(key: str, language: str) -> str | None:
    """The text a file gives *key* in *language*, ignoring overrides."""
    return _files().get(language, {}).get(key)


def lookup(key: str, locale: str | None = None) -> str | None:
    """The raw text for *key*: override, file, English override, English file."""
    language = language_of(locale or current_locale())
    files = _files()
    for lang in dict.fromkeys((language, DEFAULT_LOCALE)):
        for layer in (_state.overrides, files):
            text = layer.get(lang, {}).get(key)
            if text is not None:
                return text
    return None


def has_text(key: str) -> bool:
    """Whether *key* has text in some layer (it can be translated)."""
    return lookup(key, DEFAULT_LOCALE) is not None


def translate(
    key: str,
    locale: str | None = None,
    params: dict[str, object] | None = None,
    *,
    default: str | None = None,
) -> str:
    """*key*'s text in *locale* (default: the request's), with *params* filled in.

    Falls back to English, then to *default*, then to the key itself.
    """
    text = lookup(key, locale)
    if text is None:
        text = key if default is None else default
    return _fill(text, params)


def is_machine_translated(language: str, *, domain: str = SANE_DOMAIN) -> bool:
    """Whether *domain*'s *language* file is still an unchecked machine translation."""
    _files()
    return (domain, language) in _state.machine_translated


# -- the override layer --------------------------------------------------------


def set_overrides(overrides: dict[str, dict[str, str]]) -> None:
    """Replace every override with *overrides* (``language -> key -> text``)."""
    with _lock:
        _state.overrides = {lang: dict(texts) for lang, texts in overrides.items()}


def put_override(language: str, key: str, text: str) -> None:
    with _lock:
        _state.overrides.setdefault(language, {})[key] = text


def drop_override(language: str, key: str) -> None:
    with _lock:
        _state.overrides.get(language, {}).pop(key, None)
