"""Scratch-venv management tests, uv subprocess stubbed (T030)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from sane_cli.errors import InfrastructureError
from sane_cli.paths import venvs_dir
from sane_cli.upgrade import scratch


def make_uv_runner(venv_rc: int = 0, install_rc: int = 0):
    """Fake runner: 'uv venv <path>' creates the directory like the real tool."""
    calls: list[list[str]] = []

    def runner(args, *, cwd=None, timeout=None):
        args = list(args)
        calls.append(args)
        if args[:2] == ["uv", "venv"]:
            if venv_rc == 0:
                Path(args[2]).mkdir(parents=True, exist_ok=True)
            return subprocess.CompletedProcess(args, venv_rc, stdout="", stderr="venv boom")
        if args[:3] == ["uv", "pip", "install"]:
            return subprocess.CompletedProcess(args, install_rc, stdout="", stderr="install boom")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    runner.calls = calls  # type: ignore[attr-defined]
    return runner


def test_venv_path_keyed_on_version(isolated_sane_home):
    root = scratch.venv_root("0.2.0")
    assert root == venvs_dir() / "sane-core-0.2.0"
    assert str(isolated_sane_home) in str(root)


def test_prepare_builds_and_stamps(isolated_sane_home):
    runner = make_uv_runner()
    env = scratch.prepare("0.2.0", runner=runner)
    assert env.reused is False
    stamp = scratch.read_stamp(env.root)
    assert stamp["complete"] is True
    assert stamp["sane_core_version"] == "0.2.0"
    assert stamp["schema"] == scratch.STAMP_SCHEMA
    install_call = runner.calls[1]
    assert (
        "sane-core @ git+https://github.com/tortu-community/sane@core/v0.2.0#subdirectory=core/backend"
    ) in install_call[-1]


def test_prepare_reuses_valid_stamp(isolated_sane_home):
    runner = make_uv_runner()
    scratch.prepare("0.2.0", runner=runner)
    first_calls = len(runner.calls)
    env = scratch.prepare("0.2.0", runner=runner)
    assert env.reused is True
    assert len(runner.calls) == first_calls  # no new subprocess work


def test_incomplete_stamp_marks_corrupt_and_rebuilds(isolated_sane_home):
    root = scratch.venv_root("0.2.0")
    root.mkdir(parents=True)
    (root / scratch.STAMP_NAME).write_text(
        json.dumps(
            {"schema": scratch.STAMP_SCHEMA, "sane_core_version": "0.2.0", "complete": False}
        )
    )
    assert not scratch.is_valid(root, "0.2.0")
    runner = make_uv_runner()
    env = scratch.prepare("0.2.0", runner=runner)
    assert env.reused is False
    assert scratch.read_stamp(root)["complete"] is True


def test_missing_stamp_marks_corrupt(isolated_sane_home):
    root = scratch.venv_root("0.2.0")
    root.mkdir(parents=True)
    assert not scratch.is_valid(root, "0.2.0")


def test_corrupt_stamp_json_marks_corrupt(isolated_sane_home):
    root = scratch.venv_root("0.2.0")
    root.mkdir(parents=True)
    (root / scratch.STAMP_NAME).write_text("{nope")
    assert not scratch.is_valid(root, "0.2.0")


def test_version_mismatch_marks_corrupt(isolated_sane_home):
    root = scratch.venv_root("0.2.0")
    root.mkdir(parents=True)
    (root / scratch.STAMP_NAME).write_text(
        json.dumps({"schema": scratch.STAMP_SCHEMA, "sane_core_version": "0.1.0", "complete": True})
    )
    assert not scratch.is_valid(root, "0.2.0")


def test_rebuild_forces_fresh_build(isolated_sane_home):
    runner = make_uv_runner()
    scratch.prepare("0.2.0", runner=runner)
    marker = scratch.venv_root("0.2.0") / "old-marker"
    marker.write_text("stale")
    env = scratch.prepare("0.2.0", runner=runner, rebuild=True)
    assert env.reused is False
    assert not marker.exists()


def test_uv_venv_failure_is_infrastructure_error(isolated_sane_home):
    with pytest.raises(InfrastructureError):
        scratch.prepare("0.2.0", runner=make_uv_runner(venv_rc=1))


def test_install_failure_is_infrastructure_error_and_stamp_incomplete(isolated_sane_home):
    with pytest.raises(InfrastructureError):
        scratch.prepare("0.2.0", runner=make_uv_runner(install_rc=1))
    root = scratch.venv_root("0.2.0")
    stamp = scratch.read_stamp(root)
    assert stamp is not None and stamp["complete"] is False
    assert not scratch.is_valid(root, "0.2.0")
