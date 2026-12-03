"""Durability notice on the boot closing-step (folded in from sane-boot)."""

from __future__ import annotations

from sane_cli.boot import closing, persistence
from sane_cli.boot.lease import FileLeaseManager
from sane_cli.boot.registry import RepoEntry, TomlRegistryClient


def test_check_persistence_unverified_without_an_app(tmp_path):
    status = persistence.check_persistence(tmp_path)
    assert status.durable is True
    assert "unverified" in status.detail


def test_check_persistence_warns_without_descriptor(make_app):
    root = make_app("nodurable")
    status = persistence.check_persistence(root)
    assert status.durable is False
    assert status.detail


def test_closing_carries_the_durability_notice(tmp_path):
    registry = TomlRegistryClient(toml_path=tmp_path / "repos.toml")
    registry.register(RepoEntry(name="demo", path=str(tmp_path), owner_agent="op"))
    lease = FileLeaseManager(base_dir=tmp_path / "leases")
    lease.acquire("demo", holder="op")
    report = closing.run_closing(
        tmp_path,
        "demo",
        holder="op",
        registry=registry,
        lease=lease,
        verify_fn=lambda _target: None,
        conform_confirm_fn=lambda _target: True,
        persistence_fn=lambda _target: persistence.PersistenceStatus(False, "ephemeral"),
    )
    assert report.persistence_durable is False
    assert report.persistence_detail == "ephemeral"
