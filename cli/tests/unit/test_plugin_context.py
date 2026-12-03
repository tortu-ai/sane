"""Unit tests for the plugin-scaffold render context (naming-contract derivations)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sane_cli import __version__
from sane_cli.pin import SANE_CORE_PIN
from sane_cli.scaffold import plugin_context as pctx

FROZEN = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)


def test_derivations_from_a_kebab_id() -> None:
    ctx = pctx.build_plugin_context("my-widget", now=FROZEN)
    assert ctx["plugin_id"] == "my-widget"
    assert ctx["import_pkg"] == "sane_plugin_my_widget"
    assert ctx["dist_name"] == "sane-plugin-my-widget"
    assert ctx["class_name"] == "MyWidgetPlugin"
    assert ctx["adapter_class"] == "MyWidgetAdapter"
    assert ctx["title"] == "My Widget"
    assert ctx["sane_core_version"] == SANE_CORE_PIN
    assert ctx["sane_cli_version"] == __version__
    assert ctx["scaffolded_at"] == "2026-07-03T12:00:00+00:00"


def test_single_word_id() -> None:
    ctx = pctx.build_plugin_context("publish", now=FROZEN)
    assert ctx["import_pkg"] == "sane_plugin_publish"
    assert ctx["class_name"] == "PublishPlugin"
    assert ctx["adapter_class"] == "PublishAdapter"
    assert ctx["title"] == "Publish"


def test_core_cap_is_next_major_post_1_0() -> None:
    # The shipped pin is 1.0.0 → cap at the next major (`<2`).
    ctx = pctx.build_plugin_context("x", now=FROZEN)
    assert ctx["sane_core_cap"] == "2"


@pytest.mark.parametrize(
    "pin,expected", [("1.0.0", "2"), ("1.4.2", "2"), ("0.5.0", "0.6"), ("0.11.3", "0.12")]
)
def test_core_cap_rule(pin: str, expected: str) -> None:
    assert pctx._core_upper_cap(pin) == expected


@pytest.mark.parametrize(
    "bad", ["Bad", "my_widget", "1widget", "-x", "x-", "a--b", "my widget", "", "UPPER", "x_y"]
)
def test_invalid_ids_rejected(bad: str) -> None:
    with pytest.raises(ValueError):
        pctx.validate_plugin_id(bad)


@pytest.mark.parametrize(
    "good", ["publish", "my-widget", "a1", "x-2-y", "showroom", "design-agent"]
)
def test_valid_ids_accepted(good: str) -> None:
    assert pctx.validate_plugin_id(good) == good


def test_naive_timestamp_rejected() -> None:
    with pytest.raises(ValueError):
        pctx.build_plugin_context("x", now=datetime(2026, 7, 3, 12, 0, 0))
