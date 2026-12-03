"""Input validation + render context tests (T008)."""

from datetime import datetime, timezone

import pytest

from sane_cli import __version__
from sane_cli.pin import SANE_CORE_PIN
from sane_cli.scaffold import context as c

FROZEN = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("value", ["demo", "cf", "myt", "app2go", "a" * 20])
def test_prefix_accepted(value):
    assert c.validate_prefix(value) == value


@pytest.mark.parametrize(
    "value",
    ["", "a", "Demo", "DEMO", "9lives", "has space", "has-dash", "has_underscore", "a" * 21],
)
def test_prefix_rejected_with_rule(value):
    with pytest.raises(ValueError) as excinfo:
        c.validate_prefix(value)
    assert "lowercase" in str(excinfo.value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("demo.example.com", "demo.example.com"),
        ("Demo.Example.COM", "demo.example.com"),  # normalized to lowercase
        (" a.co ", "a.co"),
    ],
)
def test_hostname_accepted_and_normalized(value, expected):
    assert c.validate_hostname(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "localhost",
        "http://demo.example.com",
        "demo.example.com:443",
        "demo.example.com/x",
        "-x.com",
    ],
)
def test_hostname_rejected_with_rule(value):
    with pytest.raises(ValueError) as excinfo:
        c.validate_hostname(value)
    assert "hostname" in str(excinfo.value)


def test_context_derived_values():
    ctx = c.build_context("demoapp", "demo", "demo.example.com", now=FROZEN)
    assert ctx["app_name"] == "demoapp"
    assert ctx["app_prefix"] == "demo"
    assert ctx["env_prefix"] == "DEMO"
    assert ctx["dev_hostname"] == "demo.localhost"
    assert ctx["production_hostname"] == "demo.example.com"
    assert ctx["sane_core_version"] == SANE_CORE_PIN
    assert ctx["sane_cli_version"] == __version__
    assert ctx["scaffolded_at"] == "2026-07-03T12:00:00+00:00"


def test_context_scaffolded_at_is_iso8601_with_offset():
    ctx = c.build_context("demoapp", "demo", "demo.example.com")
    parsed = datetime.fromisoformat(ctx["scaffolded_at"])
    assert parsed.tzinfo is not None


def test_context_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        c.build_context("demoapp", "demo", "demo.example.com", now=datetime(2026, 1, 1))


def test_context_validates_inputs():
    with pytest.raises(ValueError):
        c.build_context("demoapp", "BAD", "demo.example.com", now=FROZEN)
    with pytest.raises(ValueError):
        c.build_context("demoapp", "demo", "localhost", now=FROZEN)
    with pytest.raises(ValueError):
        c.build_context("../../evil", "demo", "demo.example.com", now=FROZEN)


@pytest.mark.parametrize("value", ["demoapp", "Demo App", "demo-app_2", "v1.2", "a"])
def test_app_name_accepted(value):
    assert c.validate_app_name(f"  {value} ") == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "../../evil",
        "/tmp/evil",
        "a/b",
        "a..b",
        ".hidden",
        "-flag",
        'say"hi',
        "it's",
        "$(touch pwned)",
        "`id`",
        "a\nb",
        "{{ 7*7 }}",
        "x" * 65,
    ],
)
def test_app_name_rejected_with_rule(value):
    """H5: the name lands in a path and in shell/Python/TS/TOML/YAML files."""
    with pytest.raises(ValueError, match="Rule:"):
        c.validate_app_name(value)
