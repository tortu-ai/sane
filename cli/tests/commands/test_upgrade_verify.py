"""CLI tests for the verify phase (T034) — scratch/suites stubbed."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from sane_cli.cli import app
from sane_cli.errors import InfrastructureError
from sane_cli.upgrade.releases import ReleaseDelta
from sane_cli.upgrade.report import SuiteResult, TestFailure
from sane_cli.upgrade.scratch import ScratchEnv
from tests.conftest import combined_output

runner = CliRunner()

BEHIND = ReleaseDelta(pinned="0.1.0", status="behind", latest="0.2.0")


def _bytes(root):
    return (root / "backend" / "pyproject.toml").read_bytes()


@pytest.fixture
def stubbed_verify(monkeypatch, tmp_path):
    monkeypatch.setattr("sane_cli.upgrade.releases.get_delta", lambda pinned, **kw: BEHIND)
    monkeypatch.setattr(
        "sane_cli.upgrade.scratch.prepare",
        lambda version, rebuild=False, **kw: ScratchEnv(
            root=tmp_path / "venv", python=tmp_path / "venv" / "bin" / "python", reused=False
        ),
    )

    def set_suites(*suites):
        monkeypatch.setattr(
            "sane_cli.upgrade.verify.run_verify_suites",
            lambda app_root, env, **kw: (tuple(suites), ()),
        )

    return set_suites


def _reports(root: Path) -> list[Path]:
    directory = root / ".sane" / "verify-reports"
    return sorted(directory.glob("*.md")) if directory.is_dir() else []


def test_clean_verify_exits_zero_and_writes_report(make_app, monkeypatch, stubbed_verify):
    root = make_app("cleanapp")
    monkeypatch.chdir(root)
    stubbed_verify(SuiteResult(name="substrate", passed=10), SuiteResult(name="app", passed=5))
    before = _bytes(root)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 0, combined_output(result)
    reports = _reports(root)
    assert len(reports) == 1
    text = reports[0].read_text()
    assert "result: clean" in text
    assert "recommendation: adopt" in text
    assert _bytes(root) == before  # pin never touched (SC-004)
    assert "never changes the pin" in result.output


def test_failing_verify_exits_three_and_writes_report(make_app, monkeypatch, stubbed_verify):
    root = make_app("failapp")
    monkeypatch.chdir(root)
    stubbed_verify(
        SuiteResult(name="substrate", passed=10),
        SuiteResult(
            name="app",
            passed=4,
            failed=1,
            failures=(TestFailure("tests/test_z.py::test_q", "boom"),),
        ),
    )
    before = _bytes(root)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 3, combined_output(result)
    reports = _reports(root)
    assert len(reports) == 1
    assert "result: failures" in reports[0].read_text()
    assert _bytes(root) == before


def test_infrastructure_failure_exits_one_and_writes_no_report(make_app, monkeypatch):
    root = make_app("infra")
    monkeypatch.chdir(root)
    monkeypatch.setattr("sane_cli.upgrade.releases.get_delta", lambda pinned, **kw: BEHIND)
    monkeypatch.setattr(
        "sane_cli.upgrade.scratch.prepare",
        lambda version, rebuild=False, **kw: (_ for _ in ()).throw(
            InfrastructureError("venv unbuildable")
        ),
    )
    before = _bytes(root)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 1, combined_output(result)
    assert _reports(root) == []  # a report never lies about tests it didn't run
    assert _bytes(root) == before


def test_candidate_unresolvable_is_infrastructure_failure(make_app, monkeypatch):
    root = make_app("nofeed")
    monkeypatch.chdir(root)
    monkeypatch.setattr(
        "sane_cli.upgrade.releases.get_delta",
        lambda pinned, **kw: ReleaseDelta(pinned="0.1.0", status="unknown", reason="offline"),
    )
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 1
    assert _reports(root) == []


def test_already_current_nothing_to_verify(make_app, monkeypatch):
    root = make_app("nothing")
    monkeypatch.chdir(root)
    monkeypatch.setattr(
        "sane_cli.upgrade.releases.get_delta",
        lambda pinned, **kw: ReleaseDelta(pinned="0.1.0", status="current", latest="0.1.0"),
    )
    before = _bytes(root)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 0
    assert "nothing to verify" in result.output
    assert _reports(root) == []
    assert _bytes(root) == before


def test_rebuild_flag_reaches_scratch(make_app, monkeypatch, tmp_path):
    root = make_app("rebuildapp")
    monkeypatch.chdir(root)
    monkeypatch.setattr("sane_cli.upgrade.releases.get_delta", lambda pinned, **kw: BEHIND)
    seen = {}

    def fake_prepare(version, rebuild=False, **kw):
        seen["rebuild"] = rebuild
        return ScratchEnv(tmp_path / "v", tmp_path / "v" / "bin" / "python", reused=False)

    monkeypatch.setattr("sane_cli.upgrade.scratch.prepare", fake_prepare)
    monkeypatch.setattr(
        "sane_cli.upgrade.verify.run_verify_suites",
        lambda app_root, env, **kw: (
            (SuiteResult(name="substrate", passed=1), SuiteResult(name="app", passed=1)),
            (),
        ),
    )
    result = runner.invoke(app, ["upgrade", "--rebuild"])
    assert result.exit_code == 0, combined_output(result)
    assert seen["rebuild"] is True


def test_verify_outside_app_exits_one(tmp_path, monkeypatch):
    lonely = tmp_path / "nowhere"
    lonely.mkdir()
    monkeypatch.chdir(lonely)
    result = runner.invoke(app, ["upgrade"])
    assert result.exit_code == 1
