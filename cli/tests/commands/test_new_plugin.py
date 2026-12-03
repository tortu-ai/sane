"""``sane new-plugin`` command tests (render-only, all-or-nothing)."""

from __future__ import annotations

import tomllib

import pytest
import typer
from typer.testing import CliRunner

from sane_cli.commands.new_plugin import new_plugin_command

runner = CliRunner()

# The command mounted on a bare app — exercises the real command behavior
# without the full CLI import chain.
app = typer.Typer()
app.command("new-plugin")(new_plugin_command)


def test_scaffolds_a_plugin_tree(tmp_path) -> None:
    result = runner.invoke(app, ["my-widget", "--dest", str(tmp_path)])
    assert result.exit_code == 0, result.output
    pkg = tmp_path / "my-widget"
    assert (pkg / "pyproject.toml").is_file()
    assert (pkg / "sane_plugin_my_widget" / "__init__.py").is_file()
    assert (pkg / "sane_plugin_my_widget" / "plugin.py").is_file()
    assert (pkg / "sane_plugin_my_widget" / "adapters.py").is_file()
    assert (pkg / "sane_plugin_my_widget" / "_internal.py").is_file()
    assert (pkg / "tests" / "test_conformance.py").is_file()
    assert (pkg / "CONFORMANCE.md").is_file()
    assert (pkg / ".gitignore").is_file()


def test_entry_point_maps_id_to_class(tmp_path) -> None:
    runner.invoke(app, ["my-widget", "--dest", str(tmp_path)])
    data = tomllib.loads((tmp_path / "my-widget" / "pyproject.toml").read_text())
    assert data["project"]["entry-points"]["sane.plugins"] == {
        "my-widget": "sane_plugin_my_widget.plugin:MyWidgetPlugin"
    }


def test_invalid_id_is_a_usage_error(tmp_path) -> None:
    result = runner.invoke(app, ["Bad_Id", "--dest", str(tmp_path)])
    assert result.exit_code == 2
    assert not (tmp_path / "Bad_Id").exists()


def test_refuses_a_nonempty_target(tmp_path) -> None:
    squat = tmp_path / "my-widget"
    squat.mkdir()
    (squat / "keepme").write_text("precious", encoding="utf-8")
    result = runner.invoke(app, ["my-widget", "--dest", str(tmp_path)])
    assert result.exit_code == 1
    # All-or-nothing: the pre-existing content is untouched.
    assert (squat / "keepme").read_text(encoding="utf-8") == "precious"
    assert not (squat / "pyproject.toml").exists()


try:
    from sane_cli.cli import app as _real_app
except Exception:  # pragma: no cover - full CLI deps absent in this env
    _real_app = None


@pytest.mark.skipif(_real_app is None, reason="full CLI not importable in this environment")
def test_new_plugin_registered_in_real_cli() -> None:
    names = {command.name for command in _real_app.registered_commands}
    assert "new-plugin" in names
