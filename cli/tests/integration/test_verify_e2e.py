"""Verify-phase integration test (T035): real uv scratch venv, local fixture substrate.

Marked ``integration``: excluded by default; requires uv on PATH. Uses a
file:// install of a fixture "substrate" package instead of GitHub so the
test runs offline (SC-007: cache reuse on the second run).
"""

from __future__ import annotations

import shutil
import sys
import time

import pytest

from sane_cli.scaffold.installer import default_runner
from sane_cli.upgrade import scratch, verify

pytestmark = pytest.mark.integration

requires_uv = pytest.mark.skipif(shutil.which("uv") is None, reason="uv not on PATH")


@pytest.fixture
def fixture_substrate(tmp_path):
    """A minimal installable 'sane-core' stand-in with a passing test suite."""
    package = tmp_path / "substrate"
    (package / "sane_core").mkdir(parents=True)
    (package / "sane_core" / "__init__.py").write_text('__version__ = "0.2.0"\n')
    (package / "sane_core" / "tests").mkdir()
    (package / "sane_core" / "tests" / "__init__.py").write_text("")
    (package / "sane_core" / "tests" / "test_ok.py").write_text(
        "def test_substrate_alive():\n    assert True\n"
    )
    (package / "pyproject.toml").write_text(
        '[project]\nname = "sane-core"\nversion = "0.2.0"\n'
        'dependencies = ["pytest"]\n'
        '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'
        '[tool.hatch.build.targets.wheel]\npackages = ["sane_core"]\n'
    )
    return package


@pytest.fixture
def local_runner(fixture_substrate):
    """Rewrites the GitHub install spec to the local fixture; pins uv's interpreter.

    Keeps the production ``scratch.prepare`` code path intact while making the
    test hermetic (no GitHub fetch, no managed-Python download).
    """

    def runner(args, *, cwd=None, timeout=None):
        args = [
            str(fixture_substrate) if str(arg).startswith("sane-core @ git+") else arg
            for arg in args
        ]
        if list(args[:2]) == ["uv", "venv"]:
            args += ["--python", sys.executable]
        return default_runner(args, cwd=cwd, timeout=timeout)

    return runner


@pytest.fixture
def fixture_app(tmp_path, make_app):
    root = make_app("verifyapp")
    tests_dir = root / "backend" / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_app.py").write_text("def test_app_ok():\n    assert True\n")
    (root / "backend" / "alembic" / "versions").mkdir(parents=True)
    return root


@requires_uv
def test_real_scratch_venv_and_suites(fixture_substrate, fixture_app, local_runner):
    started = time.monotonic()
    env = scratch.prepare("0.2.0", runner=local_runner)
    first_duration = time.monotonic() - started
    assert env.reused is False

    suites, _delta = verify.run_verify_suites(fixture_app, env)
    by_name = {suite.name: suite for suite in suites}
    assert by_name["app"].clean
    assert by_name["substrate"].clean

    # SC-007: repeat verify reuses the cached venv (measurably faster).
    started = time.monotonic()
    env2 = scratch.prepare("0.2.0", runner=local_runner)
    assert env2.reused is True
    assert (time.monotonic() - started) < first_duration


@requires_uv
def test_failing_app_suite_reports_failures(fixture_substrate, fixture_app, local_runner):
    (fixture_app / "backend" / "tests" / "test_bad.py").write_text(
        "def test_broken():\n    assert 1 == 2\n"
    )
    env = scratch.prepare("0.2.0", runner=local_runner, rebuild=True)
    suites, _ = verify.run_verify_suites(fixture_app, env)
    app_suite = next(suite for suite in suites if suite.name == "app")
    assert app_suite.failed >= 1
    assert not app_suite.clean
