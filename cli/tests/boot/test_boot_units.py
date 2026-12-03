"""Unit coverage for the sane boot seams: request defaults, lease, registry, CLI."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from sane_cli.boot.lease import FileLeaseManager
from sane_cli.boot.registry import RepoEntry, TomlRegistryClient
from sane_cli.boot.request import BootRequest, derive_tier, slugify
from sane_cli.cli import app
from sane_cli.errors import LeaseHeldError
from tests.conftest import combined_output

runner = CliRunner()


@pytest.mark.parametrize(
    "placement,tier",
    [
        ("tortu-apps", "app"),
        ("tortu-tools", "tool"),
        ("tortu-platform", "platform"),
        ("acme-client", "client"),
        ("whatever", "app"),
    ],
)
def test_tier_derived_from_placement(placement, tier):
    assert derive_tier(placement) == tier


def test_request_defaults_repo_name_and_tier():
    req = BootRequest(
        app_name="Monkey Shines", app_path="x", prefix="ms", hostname="ms.example.com"
    )
    assert req.repo_name == "monkey-shines"
    assert req.tier == "app"
    assert req.push == "hitl"
    assert slugify("Café  Bot!!") == "caf-bot"


def test_lease_roundtrip_and_conflict(tmp_path):
    mgr = FileLeaseManager(base_dir=tmp_path)
    path = mgr.acquire("repoA", holder="fable")
    assert path.exists() and mgr.is_held("repoA")
    # same holder re-acquire is idempotent
    mgr.acquire("repoA", holder="fable")
    # foreign holder refused
    with pytest.raises(LeaseHeldError):
        mgr.acquire("repoA", holder="opus")
    # release is idempotent
    assert mgr.release("repoA", holder="fable") is True
    assert mgr.release("repoA", holder="fable") is False


def test_registry_append_is_idempotent(tmp_path):
    toml_path = tmp_path / "repos.toml"
    client = TomlRegistryClient(toml_path=toml_path)
    entry = RepoEntry(name="cf", path="/x/cf", owner_agent="fable", tier="app", push="hitl")
    client.register(entry)
    client.register(entry)  # second call must not duplicate
    assert client.is_registered("cf")
    assert toml_path.read_text().count("[repos.cf]") == 1
    assert 'owner_agent = "fable"' in toml_path.read_text()


def test_boot_subcommand_is_mounted():
    result = runner.invoke(app, ["boot", "--help"])
    assert result.exit_code == 0
    out = combined_output(result)
    assert "--migrate-from" in out
    assert "--placement" in out


def test_boot_non_tty_requires_core_options(monkeypatch):
    monkeypatch.setenv("SANE_CLI_ASSUME_TTY", "0")
    result = runner.invoke(app, ["boot", "somepath", "--prefix", "ms"])
    assert result.exit_code == 2
    assert "--name" in combined_output(result) or "--hostname" in combined_output(result)


def test_boot_rejects_injection_in_name(monkeypatch):
    """H5: --name is pasted into the migrated main.py (_ADOPT_MAIN) and more."""
    monkeypatch.setenv("SANE_CLI_ASSUME_TTY", "0")
    result = runner.invoke(
        app,
        ["boot", "somepath", "--name", 'x"""; import os', "--prefix", "ms"]
        + ["--hostname", "ms.example.com"],
    )
    assert result.exit_code == 2
    assert "Invalid app name" in combined_output(result)
