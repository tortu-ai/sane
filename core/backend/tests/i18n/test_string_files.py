"""Sane's own string files stay complete and in step across languages."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from babel.messages.pofile import read_po

import sane_core
from sane_core.access.registry import AccessRegistry
from sane_core.errors import SLUG_STATUS
from sane_core.i18n.catalog import SANE_LOCALES_DIR, placeholders
from sane_core.i18n.languages import SUPPORTED_LANGUAGES
from sane_core.tenancy.groups import GROUP_ERROR_STATUS


def _strings(language: str) -> dict[str, str]:
    with (SANE_LOCALES_DIR / language / "LC_MESSAGES" / "sane.po").open("rb") as handle:
        return {str(m.id): str(m.string) for m in read_po(handle) if m.id}


ENGLISH = _strings("en")


@pytest.mark.parametrize("language", SUPPORTED_LANGUAGES)
def test_every_language_has_every_key_with_the_same_placeholders(language: str) -> None:
    texts = _strings(language)
    assert set(texts) == set(ENGLISH)
    for key, text in texts.items():
        assert text.strip(), f"{language}: {key} is empty"
        assert placeholders(text) == placeholders(ENGLISH[key]), f"{language}: {key}"


def test_every_error_slug_has_a_message() -> None:
    for slug in {*SLUG_STATUS, *GROUP_ERROR_STATUS}:
        assert f"sane.error.{slug}" in ENGLISH, slug


def test_every_sane_role_and_permission_has_a_name() -> None:
    registry = AccessRegistry.with_sane_defaults()
    for spec in (*registry.roles, *registry.permissions):
        assert spec.label_key in ENGLISH, spec.label_key


def test_every_key_the_code_names_exists() -> None:
    source = Path(sane_core.__file__).parent
    named = set()
    for path in source.rglob("*.py"):
        named.update(re.findall(r"""["'](sane\.error\.[a-z0-9_]+)["']""", path.read_text()))
    assert named, "expected Sane's code to name some error strings"
    assert named <= set(ENGLISH), sorted(named - set(ENGLISH))
