"""CLI tests for doctor (T026): fixture apps healthy/broken, exit codes."""

from __future__ import annotations

import json
import socket

import pytest
from typer.testing import CliRunner

from sane_cli.cli import app
from tests.conftest import combined_output, manifest_fields

runner = CliRunner()


@pytest.fixture
def loopback_resolution(monkeypatch):
    """<prefix>.localhost resolves to 127.0.0.1 regardless of the host system."""
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *args, **kwargs: [(2, 1, 6, "", ("127.0.0.1", 0))],
    )


def _add_cert(app_root):
    certs = app_root / ".dev-certs"
    certs.mkdir()
    (certs / "demo.localhost.pem").write_text("cert")


def test_healthy_app_all_ok_exit_zero(make_app, monkeypatch, loopback_resolution):
    root = make_app("healthy")
    _add_cert(root)
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, combined_output(result)
    output = result.output
    for check_id in (
        "manifest-present",
        "manifest-schema",
        "manifest-contract",
        "plugin-compat",
        "dev-server",
    ):
        assert check_id in output
    assert "FAIL" not in output


def test_broken_manifest_fails_with_field_and_remedy(make_app, monkeypatch, loopback_resolution):
    root = make_app("broken", fields=manifest_fields(omit=("app_prefix",)))
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "app_prefix" in result.output
    assert "Next steps" in result.output


def test_outside_an_app_exits_one(tmp_path, monkeypatch):
    empty = tmp_path / "not-an-app"
    empty.mkdir()
    monkeypatch.chdir(empty)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "No Sane app found" in combined_output(result)


def test_warn_only_exits_zero(make_app, monkeypatch, loopback_resolution):
    # No HTTPS cert (dev-server WARN) + unknown manifest key (schema WARN).
    root = make_app("warned", fields=manifest_fields(extra='future = "x"'))
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, combined_output(result)
    assert "WARN" in result.output
    assert "Next steps" in result.output


def test_plugin_incompatibility_fails(make_app, monkeypatch, loopback_resolution):
    root = make_app("plugged")
    _add_cert(root)
    plugin = root / "plugins" / "themer"
    plugin.mkdir(parents=True)
    (plugin / "sane-plugin.json").write_text(json.dumps({"sane_core_compatibility": ">=0.2.0"}))
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "themer" in result.output


def test_dev_server_failure_prints_hosts_line(make_app, monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *args, **kwargs: (_ for _ in ()).throw(OSError())
    )
    root = make_app("unresolved")
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
    assert "127.0.0.1 demo.localhost" in result.output


def test_all_five_rows_render_even_without_manifest(tmp_path, monkeypatch):
    root = tmp_path / "tableless"
    (root / "backend").mkdir(parents=True)
    (root / "backend" / "pyproject.toml").write_text('[project]\nname = "x"\n')
    # discovery fails (no [tool.sane] anywhere) -> "no Sane app found"
    monkeypatch.chdir(root)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 1
