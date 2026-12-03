"""Cross-command mutation sweep + substrate-independence guard (T036).

FR-003/SC-004: zero commands other than init ever write to the app; the
manifest is byte-identical before/after every doctor and upgrade invocation.
Constitution VI/FR-002: no sane-core import anywhere in sane_cli/.
"""

from __future__ import annotations

import hashlib
import re
import socket
from pathlib import Path

import pytest
from typer.testing import CliRunner

from sane_cli.cli import app
from sane_cli.upgrade.releases import Release, ReleaseDelta

runner = CliRunner()

SRC_ROOT = Path(__file__).resolve().parents[2] / "sane_cli"


def tree_hash(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def app_root(make_app, monkeypatch):
    root = make_app("sweepapp")
    monkeypatch.chdir(root)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *args, **kwargs: [(2, 1, 6, "", ("127.0.0.1", 0))],
    )
    monkeypatch.setattr(
        "sane_cli.upgrade.releases.get_delta",
        lambda pinned, **kw: ReleaseDelta(
            pinned=pinned,
            status="behind",
            latest="0.2.0",
            releases=(Release(version="0.2.0", published_at="2026-08-01"),),
        ),
    )
    return root


def test_doctor_never_mutates_the_app_tree(app_root):
    before = tree_hash(app_root)
    runner.invoke(app, ["doctor"])
    assert tree_hash(app_root) == before


def test_upgrade_check_never_mutates_the_app_tree(app_root):
    before = tree_hash(app_root)
    result = runner.invoke(app, ["upgrade", "--check"])
    assert result.exit_code == 0
    assert tree_hash(app_root) == before


def test_upgrade_verify_touches_only_verify_reports(app_root, monkeypatch, tmp_path):
    from sane_cli.upgrade.report import SuiteResult
    from sane_cli.upgrade.scratch import ScratchEnv

    monkeypatch.setattr(
        "sane_cli.upgrade.scratch.prepare",
        lambda version, rebuild=False, **kw: ScratchEnv(
            tmp_path / "v", tmp_path / "v" / "bin" / "python", reused=True
        ),
    )
    monkeypatch.setattr(
        "sane_cli.upgrade.verify.run_verify_suites",
        lambda root, env, **kw: (
            (SuiteResult(name="substrate", passed=1), SuiteResult(name="app", passed=1)),
            (),
        ),
    )
    before = tree_hash(app_root)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 0
    after = tree_hash(app_root)
    added = set(after) - set(before)
    changed = {path for path in before if after.get(path) != before[path]}
    assert changed == set(), "verify must not modify any pre-existing file"
    assert all(path.startswith(".sane/verify-reports/") for path in added)


IMPORT_RE = re.compile(r"^\s*(?:import sane_core\b|from sane_core\b)", re.MULTILINE)


def test_no_sane_core_import_anywhere_in_the_cli():
    """Constitution VI: the CLI never imports substrate modules (FR-002)."""
    offenders = []
    for path in SRC_ROOT.rglob("*.py"):
        if "templates" in path.parts:
            continue  # scaffolded app code may import whatever it likes
        if IMPORT_RE.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path))
    assert offenders == []
