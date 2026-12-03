"""Smoke tests for the root CLI surface (T002)."""

from typer.testing import CliRunner

from sane_cli import __version__
from sane_cli.cli import app

runner = CliRunner()


def test_version_flag_prints_version_and_exits_zero():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert f"sane-cli {__version__}" in result.output


def test_unknown_command_is_a_usage_error():
    result = runner.invoke(app, ["frobnicate"])
    assert result.exit_code == 2


def test_reserved_v020_commands_do_not_exist():
    for reserved in ("dev-server", "sync-migrations"):
        result = runner.invoke(app, [reserved])
        assert result.exit_code == 2


def test_help_lists_the_three_commands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("init", "upgrade", "doctor"):
        assert command in result.output
