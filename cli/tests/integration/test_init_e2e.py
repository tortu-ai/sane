"""End-to-end init integration tests (T022) — real git/uv/pnpm + smoke boot.

Marked ``integration``: excluded by default (pytest addopts), run with
``pytest -m integration``. Requires git, uv, node, pnpm on PATH and network
access (uv resolves the sane-core pin from GitHub). SC-002: every injected
failure leaves the target directory empty.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

TOOLS = ("git", "uv", "node", "pnpm")
missing_tools = [tool for tool in TOOLS if shutil.which(tool) is None]

requires_tools = pytest.mark.skipif(
    bool(missing_tools), reason=f"missing tools: {', '.join(missing_tools)}"
)


def _sane_cli(*args, cwd, env=None, timeout=900, **kwargs):
    environment = {**os.environ, **(env or {})}
    src = str(Path(__file__).resolve().parents[2])
    environment["PYTHONPATH"] = src + os.pathsep + environment.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "sane_cli.cli", *args],
        cwd=str(cwd),
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
        **kwargs,
    )


def _assert_empty_or_absent(target: Path):
    assert not target.exists() or list(target.iterdir()) == [], (
        f"partial scaffold left behind in {target}"
    )
    assert list(target.parent.glob(f".{target.name}.sane-staging-*")) == []


@requires_tools
def test_full_init_reaches_hello_world(tmp_path):
    """Scenario 1+2: two options -> booting, doctor-ready app (SC-001)."""
    result = _sane_cli(
        "init", "e2eapp", "--prefix", "demo", "--hostname", "demo.example.com", cwd=tmp_path
    )
    assert result.returncode == 0, result.stdout + result.stderr
    target = tmp_path / "e2eapp"
    assert (target / "backend" / "pyproject.toml").is_file()
    assert (target / "frontend" / "node_modules").exists()
    assert (target / "backend" / ".venv").exists()
    log = subprocess.run(["git", "log", "--oneline"], cwd=target, capture_output=True, text=True)
    assert len(log.stdout.strip().splitlines()) == 1  # exactly one starter commit

    doctor = _sane_cli("doctor", cwd=target)
    assert doctor.returncode == 0, doctor.stdout + doctor.stderr  # SC-003


@requires_tools
def test_missing_pnpm_aborts_to_empty_dir(tmp_path):
    """Failure injection: pnpm removed from PATH -> preflight failure, no writes."""
    slim = tmp_path / "slimbin"
    slim.mkdir()
    for tool in ("git", "uv", "node", sys.executable.rsplit("/", 1)[-1]):
        source = shutil.which(tool)
        if source:
            (slim / Path(source).name).symlink_to(source)
    env = {"PATH": f"{slim}:{os.path.dirname(sys.executable)}"}
    result = _sane_cli(
        "init",
        "failapp",
        "--prefix",
        "fail",
        "--hostname",
        "fail.example.com",
        cwd=tmp_path,
        env=env,
    )
    assert result.returncode != 0
    assert "pnpm" in result.stdout + result.stderr
    _assert_empty_or_absent(tmp_path / "failapp")


@requires_tools
def test_network_failure_during_install_aborts_to_empty_dir(tmp_path):
    """Failure injection: proxies point at a dead port -> install phase fails."""
    env = {
        "HTTP_PROXY": "http://127.0.0.1:9",
        "HTTPS_PROXY": "http://127.0.0.1:9",
        "UV_HTTP_TIMEOUT": "5",
    }
    result = _sane_cli(
        "init",
        "netapp",
        "--prefix",
        "net",
        "--hostname",
        "net.example.com",
        cwd=tmp_path,
        env=env,
        timeout=300,
    )
    assert result.returncode != 0
    _assert_empty_or_absent(tmp_path / "netapp")


@requires_tools
def test_readonly_parent_refused(tmp_path):
    parent = tmp_path / "sealed"
    parent.mkdir()
    parent.chmod(0o555)
    try:
        result = _sane_cli(
            "init", "roapp", "--prefix", "ro", "--hostname", "ro.example.com", cwd=parent
        )
        assert result.returncode != 0
        _assert_empty_or_absent(parent / "roapp")
    finally:
        parent.chmod(0o755)


@requires_tools
def test_sigint_mid_install_leaves_empty_dir(tmp_path):
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "sane_cli.cli",
            "init",
            "sigapp",
            "--prefix",
            "sig",
            "--hostname",
            "sig.example.com",
        ],
        cwd=str(tmp_path),
        env={
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    target = tmp_path / "sigapp"
    # Deterministic interrupt point, NOT a wall-clock sleep: with warm uv/pnpm
    # caches the entire init finishes in <20s, so a fixed sleep raced the run
    # and SIGINT'd a *completed* scaffold (2026-07-04). Instead, wait for
    # Stage A promotion (the target dir materializes), which marks the start
    # of the effectful install phases, then interrupt.
    deadline = time.monotonic() + 60
    promoted = False
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        if (target / "backend").exists():
            promoted = True
            break
        time.sleep(0.05)
    if not promoted or process.poll() is not None:
        process.kill()
        process.communicate()
        pytest.fail(
            "init finished (or died) before the interrupt point — "
            "cannot exercise the Ctrl-C abort path"
        )
    time.sleep(0.5)  # let an install phase actually begin
    os.killpg(os.getpgid(process.pid), signal.SIGINT)
    # communicate(), NOT wait(): stdout is a pipe, and wait() without draining
    # deadlocks once the CLI fills the 64KB pipe buffer (subprocess docs warn
    # about exactly this) — the CLI blocks writing its abort message while the
    # test blocks waiting, masking a clean abort as a hang (found 2026-07-04).
    try:
        process.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise
    assert process.returncode != 0
    _assert_empty_or_absent(target)
