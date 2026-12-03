"""String files, the override layer and translate()."""

from __future__ import annotations

from pathlib import Path

import pytest

from sane_core.i18n import catalog
from sane_core.i18n.catalog import (
    CatalogClashError,
    add_catalog,
    file_text,
    has_text,
    is_machine_translated,
    is_valid_key,
    known_keys,
    lookup,
    placeholders,
    translate,
    unsafe_fields,
)
from sane_core.i18n.locale import use_locale


def _po(directory: Path, language: str, domain: str, entries: dict[str, str], *, mt=False) -> None:
    path = directory / language / "LC_MESSAGES" / f"{domain}.po"
    path.parent.mkdir(parents=True, exist_ok=True)
    head = "# MACHINE-TRANSLATED: test\n" if mt else "# test\n"
    body = "".join(f'msgid "{key}"\nmsgstr "{text}"\n\n' for key, text in entries.items())
    path.write_text(
        head + 'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n' + body,
        encoding="utf-8",
    )


def test_sane_strings_in_each_language() -> None:
    assert translate("sane.role.admin", "en") == "Admin"
    assert translate("sane.role.admin", "es-MX") == "Administrador"
    assert translate("sane.role.admin", "fr") == "Administrateur"
    with use_locale("fr"):
        assert translate("sane.role.member") == "Membre"


def test_params_fill_placeholders_and_missing_ones_stay() -> None:
    assert translate("sane.error.unknown_role", "es", {"role": "chef"}) == (
        "El rol 'chef' no está registrado."
    )
    assert translate("sane.error.unknown_role", "en") == "Role '{role}' isn't registered."


def test_unknown_key_falls_back_to_default_then_to_the_key() -> None:
    assert translate("sane.nope", "es", default="Fallback") == "Fallback"
    assert translate("sane.nope", "es") == "sane.nope"
    assert lookup("sane.nope") is None
    assert not has_text("sane.nope")


def test_fill_leaves_unsafe_fields_and_lone_braces_alone() -> None:
    catalog.put_override("en", "sane.role.admin", "{0} {a.b} {role!r}")
    assert translate("sane.role.admin", "en", {"role": "x"}) == "{0} {a.b} {role!r}"
    catalog.put_override("en", "sane.role.admin", "brace } here {role}")
    assert translate("sane.role.admin", "en", {"role": "x"}) == "brace } here {role}"
    catalog.put_override("en", "sane.role.admin", "{{literal}} {role}")
    assert translate("sane.role.admin", "en", {"role": "x"}) == "{literal} x"


def test_overrides_win_and_english_overrides_back_fill() -> None:
    catalog.put_override("es", "sane.role.admin", "Jefe")
    assert translate("sane.role.admin", "es") == "Jefe"
    assert translate("sane.role.admin", "fr") == "Administrateur"
    catalog.drop_override("es", "sane.role.admin")
    catalog.drop_override("de", "sane.role.admin")  # nothing there: fine
    assert translate("sane.role.admin", "es") == "Administrador"
    # A key only English has: an English override beats the English file.
    catalog.set_overrides({"en": {"sane.only.english": "Override"}})
    assert translate("sane.only.english", "fr") == "Override"
    catalog.set_overrides({})
    assert translate("sane.only.english", "fr") == "sane.only.english"


def test_keys_and_placeholders() -> None:
    assert is_valid_key("sane.login.title")
    assert is_valid_key("bugout.role.bugout.responder")
    assert not is_valid_key("sane")
    assert not is_valid_key("Sane.title")
    assert not is_valid_key("sane." + "x" * 200)
    assert placeholders("Hi {name}, {{not}} {count}") == {"name", "count"}
    assert unsafe_fields("{0} {a.b} {ok} {{skip}}") == ["0", "a.b"]
    assert "sane.role.admin" in known_keys()
    assert file_text("sane.role.admin", "es") == "Administrador"
    assert file_text("sane.role.admin", "de") is None


def test_machine_translated_marks() -> None:
    assert is_machine_translated("es")
    assert is_machine_translated("fr")
    assert not is_machine_translated("en")


def test_add_catalog_loads_replaces_and_falls_back_to_english(tmp_path: Path) -> None:
    _po(tmp_path, "en", "bugout", {"bugout.title": "Bugout", "bugout.gone": "Old"})
    _po(tmp_path, "es", "bugout", {"bugout.title": "Huida"}, mt=True)
    assert add_catalog(tmp_path, domain="bugout") == ["en", "es"]
    assert translate("bugout.title", "es") == "Huida"
    assert translate("bugout.gone", "fr") == "Old"  # no French file: English
    assert is_machine_translated("es", domain="bugout")

    # Loading the domain again replaces its strings and its marks.
    _po(tmp_path, "en", "bugout", {"bugout.title": "Bugout"})
    _po(tmp_path, "es", "bugout", {"bugout.title": "Huida"})
    add_catalog(str(tmp_path), domain="bugout")
    assert lookup("bugout.gone") is None
    assert not is_machine_translated("es", domain="bugout")
    assert translate("sane.role.admin", "es") == "Administrador"  # Sane's untouched


def test_add_catalog_refuses_clashes_bad_keys_and_no_english(tmp_path: Path) -> None:
    _po(tmp_path / "a", "en", "rival", {"sane.role.admin": "Boss"})
    with pytest.raises(CatalogClashError, match="reuses keys from 'sane'"):
        add_catalog(tmp_path / "a", domain="rival")
    _po(tmp_path / "b", "en", "bad", {"NotAKey": "x"})
    with pytest.raises(ValueError, match="aren't dotted keys"):
        add_catalog(tmp_path / "b", domain="bad")
    _po(tmp_path / "c", "es", "noenglish", {"noenglish.x": "x"})
    with pytest.raises(ValueError, match="no English file"):
        add_catalog(tmp_path / "c", domain="noenglish")
