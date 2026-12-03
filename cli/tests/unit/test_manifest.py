"""Manifest module tests — this path carries the 100% coverage floor (T006)."""

from __future__ import annotations

import pytest

from sane_cli import manifest as m
from tests.conftest import MANIFEST_TEMPLATE, manifest_fields

GOOD = m.Manifest(
    sane_core_version="0.1.0",
    app_prefix="demo",
    production_hostname="demo.example.com",
    sane_cli_version="0.1.0",
    scaffolded_at="2026-07-03T12:00:00+00:00",
)


# --- validators -------------------------------------------------------------


@pytest.mark.parametrize("value", ["demo", "cf", "myapp2", "a" * 20, "x1"])
def test_valid_prefixes(value):
    assert m.is_valid_prefix(value)


@pytest.mark.parametrize(
    "value", ["", "a", "Demo", "9abc", "has space", "has-dash", "a" * 21, 42, None]
)
def test_invalid_prefixes(value):
    assert not m.is_valid_prefix(value)


@pytest.mark.parametrize(
    "value", ["demo.example.com", "a.co", "x-1.y-2.z", "app.localhost", "a" * 63 + ".com"]
)
def test_valid_hostnames(value):
    assert m.is_valid_hostname(value)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "localhost",  # one label
        "http://demo.example.com",
        "demo.example.com:8080",
        "demo.example.com/path",
        "-bad.example.com",
        "bad-.example.com",
        "a" * 64 + ".com",  # label too long
        "x." + "y" * 260 + ".com",  # total too long
        "under_score.com",
        123,
    ],
)
def test_invalid_hostnames(value):
    assert not m.is_valid_hostname(value)


# --- write → read round-trip ------------------------------------------------


def test_write_read_round_trip(tmp_path):
    path = tmp_path / "pyproject.toml"
    m.write(path, GOOD)
    loaded, errors, unknown = m.load(path)
    assert errors == []
    assert unknown == []
    assert loaded == GOOD
    assert loaded.to_dict() == {
        "sane_core_version": "0.1.0",
        "app_prefix": "demo",
        "production_hostname": "demo.example.com",
        "sane_cli_version": "0.1.0",
        "scaffolded_at": "2026-07-03T12:00:00+00:00",
    }


def test_write_preserves_unrelated_content_and_comments(tmp_path):
    path = tmp_path / "pyproject.toml"
    original = MANIFEST_TEMPLATE.format(prefix="demo", fields=manifest_fields(prefix="old"))
    path.write_text(original, encoding="utf-8")
    m.write(path, GOOD)
    text = path.read_text(encoding="utf-8")
    assert "# hand-written comment that must survive round-trips" in text
    assert "[tool.other]" in text and 'keep = "me"' in text
    assert 'name = "demo-backend"' in text
    loaded, errors, _ = m.load(path)
    assert errors == []
    assert loaded.app_prefix == "demo"


def test_write_keeps_sub_tables_and_other_keys_under_tool_sane(tmp_path):
    """H4: a rewrite (e.g. set-hostname) updates [tool.sane] in place; it must not
    wipe [tool.sane.persistence], [tool.sane.plugins] or any other key there."""
    path = tmp_path / "pyproject.toml"
    path.write_text(
        '[project]\nname = "demo-backend"\n\n'
        "[tool.sane]\n"
        'sane_core_version = "0.1.0"\n'
        'app_prefix = "demo"\n'
        'production_hostname = "old.example.com"\n'
        'sane_base_version = "0.1.0"\n'
        'scaffolded_at = "2026-07-03T12:00:00+00:00"\n'
        'custom = "kept"  # a comment that survives\n\n'
        "[tool.sane.persistence]\n"
        'mode = "durable-volume"\n'
        'mount = "/data"\n'
        'url_env = "DEMO_DATABASE_URL"\n\n'
        "[tool.sane.plugins]\n"
        'widget = "1.2.3"\n',
        encoding="utf-8",
    )
    m.write(path, GOOD)
    text = path.read_text(encoding="utf-8")
    loaded, errors, _ = m.load(path)
    assert errors == []
    assert loaded == GOOD
    assert "sane_base_version" not in text  # the legacy name is replaced
    assert 'custom = "kept"  # a comment that survives' in text
    descriptor = m.read_persistence(path)
    assert descriptor is not None
    assert (descriptor.mode, descriptor.mount, descriptor.url_env) == (
        "durable-volume",
        "/data",
        "DEMO_DATABASE_URL",
    )
    import tomllib

    data = tomllib.loads(text)
    assert data["tool"]["sane"]["plugins"] == {"widget": "1.2.3"}
    assert data["tool"]["sane"]["production_hostname"] == "demo.example.com"


def test_write_creates_parent_directories(tmp_path):
    path = tmp_path / "deep" / "backend" / "pyproject.toml"
    m.write(path, GOOD)
    assert m.table_exists(path)


def test_write_replaces_non_table_tool_value(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('tool = "oops"\n', encoding="utf-8")
    m.write(path, GOOD)
    loaded, errors, _ = m.load(path)
    assert errors == []
    assert loaded == GOOD


# --- discovery ---------------------------------------------------------------


def test_discover_from_app_root(make_app):
    root = make_app("myapp")
    found = m.discover(root)
    assert found is not None
    assert found.app_root == root.resolve()
    assert found.pyproject_path == (root / "backend" / "pyproject.toml").resolve()


def test_discover_from_inside_backend(make_app):
    root = make_app("myapp")
    found = m.discover(root / "backend")
    assert found is not None
    assert found.app_root == root.resolve()


def test_discover_from_nested_subdirectory(make_app):
    root = make_app("myapp")
    nested = root / "frontend" / "app" / "deep"
    nested.mkdir(parents=True)
    found = m.discover(nested)
    assert found is not None
    assert found.app_root == root.resolve()


def test_discover_root_level_pyproject(tmp_path):
    root = tmp_path / "flat"
    root.mkdir()
    m.write(root / "pyproject.toml", GOOD)
    found = m.discover(root)
    assert found is not None
    assert found.app_root == root.resolve()
    assert found.pyproject_path == (root / "pyproject.toml").resolve()


def test_discover_not_found(tmp_path):
    lonely = tmp_path / "nothing" / "here"
    lonely.mkdir(parents=True)
    assert m.discover(lonely) is None


def test_discover_ignores_pyproject_without_sane_table(tmp_path):
    root = tmp_path / "plainpy"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    assert m.discover(root) is None


# --- validation --------------------------------------------------------------


def base_data() -> dict:
    return dict(GOOD.to_dict())


@pytest.mark.parametrize("key", list(m.MANIFEST_KEYS))
def test_validate_missing_key(key):
    data = base_data()
    del data[key]
    errors = m.validate(data)
    assert [e.field for e in errors] == [key]
    assert "missing" in errors[0].problem


@pytest.mark.parametrize("key", list(m.MANIFEST_KEYS))
def test_validate_wrong_type(key):
    data = base_data()
    data[key] = 42
    errors = m.validate(data)
    assert [e.field for e in errors] == [key]
    assert "string" in errors[0].problem


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("sane_core_version", "not-semver"),
        ("sane_core_version", "1.2"),
        ("sane_cli_version", "v1.2.3"),
        ("app_prefix", "Bad Prefix"),
        ("production_hostname", "localhost"),
        ("scaffolded_at", "yesterday"),
        ("scaffolded_at", "2026-07-03T12:00:00"),  # no offset
    ],
)
def test_validate_bad_values(key, value):
    data = base_data()
    data[key] = value
    errors = m.validate(data)
    assert [e.field for e in errors] == [key]
    assert str(errors[0])  # __str__ renders field + problem + remedy


def test_validate_multiple_errors_all_reported():
    data = base_data()
    del data["app_prefix"]
    data["sane_core_version"] = 1
    errors = m.validate(data)
    assert {e.field for e in errors} == {"app_prefix", "sane_core_version"}


def test_unknown_keys_detected():
    data = base_data()
    data["future_field"] = "x"
    data["plugins"] = {"a": 1}
    assert sorted(m.unknown_keys(data)) == ["future_field", "plugins"]


# --- load --------------------------------------------------------------------


def test_load_missing_file(tmp_path):
    loaded, errors, unknown = m.load(tmp_path / "absent.toml")
    assert loaded is None
    assert len(errors) == 1
    assert errors[0].field == "[tool.sane]"
    assert "cannot read" in errors[0].problem
    assert unknown == []


def test_load_unreadable_path_is_an_oserror(tmp_path):
    directory = tmp_path / "iamadir"
    directory.mkdir()
    loaded, errors, _ = m.load(directory)
    assert loaded is None
    assert "cannot read" in errors[0].problem


def test_load_unparseable_toml(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text("this is not = = toml [", encoding="utf-8")
    loaded, errors, _ = m.load(path)
    assert loaded is None
    assert "not parseable TOML" in errors[0].problem


def test_load_no_tool_table(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[project]\nname = "x"\n', encoding="utf-8")
    loaded, errors, _ = m.load(path)
    assert loaded is None
    assert "no [tool.sane] table" in errors[0].problem


def test_load_tool_not_a_table(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text("tool = 3\n", encoding="utf-8")
    loaded, errors, _ = m.load(path)
    assert loaded is None
    assert "no [tool.sane] table" in errors[0].problem


def test_load_sane_not_a_table(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[tool]\nsane = "oops"\n', encoding="utf-8")
    loaded, errors, _ = m.load(path)
    assert loaded is None
    assert "no [tool.sane] table" in errors[0].problem


def test_load_reports_field_errors_and_unknown_keys(make_app):
    root = make_app(
        "broken",
        fields=manifest_fields(pin="nope", extra='mystery = "??"'),
    )
    loaded, errors, unknown = m.load(root / "backend" / "pyproject.toml")
    assert loaded is None
    assert [e.field for e in errors] == ["sane_core_version"]
    assert unknown == ["mystery"]


def test_load_valid_with_unknown_keys(make_app):
    root = make_app("extra", fields=manifest_fields(extra='future = "yes"'))
    loaded, errors, unknown = m.load(root / "backend" / "pyproject.toml")
    assert errors == []
    assert loaded is not None
    assert unknown == ["future"]


def test_table_exists_true_false(make_app, tmp_path):
    root = make_app("exists")
    assert m.table_exists(root / "backend" / "pyproject.toml")
    assert not m.table_exists(tmp_path / "nope.toml")


def test_table_exists_false_when_tool_or_sane_not_tables(tmp_path):
    not_a_tool = tmp_path / "a.toml"
    not_a_tool.write_text("tool = 3\n", encoding="utf-8")
    assert not m.table_exists(not_a_tool)
    not_a_sane = tmp_path / "b.toml"
    not_a_sane.write_text('[tool]\nsane = "x"\n', encoding="utf-8")
    assert not m.table_exists(not_a_sane)
    no_sane = tmp_path / "c.toml"
    no_sane.write_text("[tool.other]\nx = 1\n", encoding="utf-8")
    assert not m.table_exists(no_sane)


def test_read_sane_table_handles_binary_garbage(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_bytes(b"\xff\xfe\x00garbage")
    assert m._read_sane_table(path) is None
    loaded, errors, _ = m.load(path)
    assert loaded is None
    assert errors


def test_manifest_is_frozen():
    with pytest.raises(AttributeError):
        GOOD.app_prefix = "other"  # type: ignore[misc]


# --- [tool.sane.persistence] descriptor -------------------------------------

_PERSISTENCE_BLOCK = (
    '[tool.sane.persistence]\nmode = "durable-volume"\n'
    'mount = "/data"\nurl_env = "DEMO_DATABASE_URL"\n'
)


def _write_with_persistence(tmp_path, block: str = _PERSISTENCE_BLOCK):
    path = tmp_path / "backend" / "pyproject.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        MANIFEST_TEMPLATE.format(prefix="demo", fields=manifest_fields()) + block,
        encoding="utf-8",
    )
    return path


def test_read_persistence_returns_descriptor(tmp_path):
    path = _write_with_persistence(tmp_path)
    desc = m.read_persistence(path)
    assert desc is not None
    assert desc.mode == "durable-volume"
    assert desc.mount == "/data"
    assert desc.url_env == "DEMO_DATABASE_URL"


def test_read_persistence_none_when_absent(tmp_path):
    path = tmp_path / "pyproject.toml"
    m.write(path, GOOD)  # five-field manifest, no persistence sub-table
    assert m.read_persistence(path) is None


def test_read_persistence_none_when_no_sane_table(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text('[project]\nname = "x"\n', encoding="utf-8")
    assert m.read_persistence(path) is None


def test_read_persistence_tolerates_missing_fields(tmp_path):
    path = _write_with_persistence(tmp_path, '[tool.sane.persistence]\nmode = "ephemeral"\n')
    desc = m.read_persistence(path)
    assert desc is not None
    assert desc.mode == "ephemeral"
    assert desc.mount is None
    assert desc.url_env is None


def test_persistence_subtable_is_not_an_unknown_key(tmp_path):
    """The persistence sub-table must NOT self-flag the manifest-schema WARN."""
    path = _write_with_persistence(tmp_path)
    loaded, errors, unknown = m.load(path)
    assert errors == []
    assert loaded is not None
    assert unknown == []  # persistence is recognized, not unknown


def test_unknown_keys_excludes_persistence_but_flags_others():
    data = base_data()
    data["persistence"] = {"mode": "durable-volume"}
    data["future_field"] = "x"
    assert m.unknown_keys(data) == ["future_field"]


# --- legacy key names (sane-base -> sane-cli rename) -----------------------


def test_load_accepts_legacy_sane_base_version(make_app):
    root = make_app(
        "legacy",
        fields=manifest_fields(omit=("sane_cli_version",), extra='sane_base_version = "0.1.0"'),
    )
    loaded, errors, unknown = m.load(root / "backend" / "pyproject.toml")
    assert errors == []
    assert unknown == []
    assert loaded is not None
    assert loaded.sane_cli_version == "0.1.0"


def test_current_key_wins_over_legacy_key():
    data = {"sane_cli_version": "2.0.0", "sane_base_version": "0.1.0"}
    assert m.normalize_legacy_keys(data) == {"sane_cli_version": "2.0.0"}


def test_validate_checks_legacy_value():
    data = {**GOOD.to_dict(), "sane_base_version": "nope"}
    del data["sane_cli_version"]
    assert [e.field for e in m.validate(data)] == ["sane_cli_version"]


def test_legacy_key_is_not_unknown():
    assert m.unknown_keys({"sane_base_version": "0.1.0", "other": 1}) == ["other"]
