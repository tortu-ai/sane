"""Golden test for the plugin scaffold: the live render must equal the committed
conformant example fixture, byte-for-byte.

Render with a frozen context and compare paths + contents against
tests/fixtures/plugin_examples/conformant/example-widget. A diff here is a
contract change — regenerate the fixture deliberately (`sane new-plugin
example-widget` with the frozen versions) when the templates change.
"""

from __future__ import annotations

import ast
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from sane_cli.scaffold import plugin_context as pctx
from sane_cli.scaffold.render import render_tree

FROZEN = datetime(2026, 7, 3, 12, 0, 0, tzinfo=timezone.utc)
CONTEXT = pctx.build_plugin_context("example-widget", now=FROZEN)
FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "plugin_examples"
    / "conformant"
    / "example-widget"
)


@pytest.fixture(scope="module")
def rendered(tmp_path_factory) -> Path:
    dest = tmp_path_factory.mktemp("plugin-render") / "example-widget"
    render_tree("plugin", dest, CONTEXT)
    return dest


def _relative_files(root: Path) -> set[str]:
    return {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}


def test_rendered_tree_matches_fixture_paths(rendered) -> None:
    assert _relative_files(rendered) == _relative_files(FIXTURE)


def test_rendered_files_match_fixture_contents(rendered) -> None:
    mismatches = []
    for fixture_file in FIXTURE.rglob("*"):
        if not fixture_file.is_file():
            continue
        relative = fixture_file.relative_to(FIXTURE)
        if (rendered / relative).read_bytes() != fixture_file.read_bytes():
            mismatches.append(str(relative))
    assert mismatches == []


def test_registered_plugin_shape_present(rendered) -> None:
    for required in (
        "pyproject.toml",
        "sane_plugin_example_widget/__init__.py",
        "sane_plugin_example_widget/plugin.py",
        "sane_plugin_example_widget/adapters.py",
        "sane_plugin_example_widget/_internal.py",
        "tests/test_plugin.py",
        "tests/test_conformance.py",
        "CONFORMANCE.md",
        "README.md",
        "CHANGELOG.md",
        ".gitignore",
    ):
        assert (rendered / required).exists(), f"missing {required}"


def test_generated_python_parses(rendered) -> None:
    for path in rendered.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_entry_point_declares_the_registration(rendered) -> None:
    data = tomllib.loads((rendered / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["entry-points"]["sane.plugins"] == {
        "example-widget": "sane_plugin_example_widget.plugin:ExampleWidgetPlugin"
    }
    assert data["project"]["dependencies"] == ["sane-core>=1.0.0,<2"]


def test_public_api_declares_all(rendered) -> None:
    init = (rendered / "sane_plugin_example_widget" / "__init__.py").read_text(encoding="utf-8")
    assert "__all__" in init
    assert "ExampleWidgetPlugin" in init


def test_no_leftover_jinja_markers(rendered) -> None:
    for path in rendered.rglob("*"):
        if path.is_file():
            assert "{{" not in path.read_text(encoding="utf-8", errors="ignore")
