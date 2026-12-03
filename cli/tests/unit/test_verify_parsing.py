"""Verify-phase helpers: pytest-output parsing, suite exec, migration delta."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from sane_cli.errors import InfrastructureError
from sane_cli.upgrade import verify


def test_parse_pytest_output_counts_and_failures():
    output = (
        "FAILED tests/test_x.py::test_a - AssertionError: nope\n"
        "FAILED tests/test_y.py::test_b\n"
        "= 3 failed, 40 passed, 2 skipped, 1 error in 4.21s =\n"
    )
    passed, failed, errors, skipped, failures = verify.parse_pytest_output(output)
    assert (passed, failed, errors, skipped) == (40, 3, 1, 2)
    assert failures[0].node_id == "tests/test_x.py::test_a"
    assert "AssertionError" in failures[0].message
    assert failures[1].message == ""


def test_parse_pytest_output_all_passed():
    passed, failed, errors, skipped, failures = verify.parse_pytest_output(
        "....\n42 passed in 1.00s\n"
    )
    assert (passed, failed, errors, skipped) == (42, 0, 0, 0)
    assert failures == []


def _runner_with(returncode: int, stdout: str = ""):
    def runner(args, *, cwd=None, timeout=None):
        return subprocess.CompletedProcess(list(args), returncode, stdout=stdout, stderr="")

    return runner


def test_run_suite_parses_results(tmp_path):
    result = verify.run_suite(
        "app",
        Path("/fake/python"),
        tmp_path,
        runner=_runner_with(1, "FAILED t.py::x - boom\n1 failed, 2 passed in 0.1s\n"),
    )
    assert result.name == "app"
    assert result.passed == 2 and result.failed == 1
    assert not result.clean


def test_run_suite_infrastructure_failure_on_bad_returncode(tmp_path):
    with pytest.raises(InfrastructureError):
        verify.run_suite("app", Path("/fake/python"), tmp_path, runner=_runner_with(4))


def _write_migration(directory: Path, name: str, revision: str, down: str | None):
    down_repr = f"'{down}'" if down else "None"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.py").write_text(
        f'"""{name.replace("_", " ")}\n\n"""\n'
        f"revision: str = '{revision}'\n"
        f"down_revision: str | None = {down_repr}\n",
        encoding="utf-8",
    )


def test_collect_migration_delta(tmp_path):
    app_versions = tmp_path / "app" / "versions"
    candidate_versions = tmp_path / "cand" / "versions"
    _write_migration(app_versions, "001_initial_auth_schema", "aaa1", None)
    _write_migration(candidate_versions, "001_initial_auth_schema", "aaa1", None)
    _write_migration(candidate_versions, "002_add_themes_table", "bbb2", "aaa1")
    _write_migration(candidate_versions, "003_add_widgets", "ccc3", "zzz9")  # unknown parent

    deltas = verify.collect_migration_delta(candidate_versions, app_versions)
    by_rev = {delta.revision: delta for delta in deltas}
    assert set(by_rev) == {"bbb2", "ccc3"}
    assert by_rev["bbb2"].applies_cleanly is True
    assert by_rev["bbb2"].bucket == "foundational"  # "themes" hint
    assert by_rev["ccc3"].applies_cleanly is False
    assert by_rev["ccc3"].bucket == "evolving"


def test_collect_migration_delta_none_candidate():
    assert verify.collect_migration_delta(None, Path("/nowhere")) == ()


# --- substrate_tests_path -------------------------------------------------------


def _scratch(tmp_path):
    from sane_cli.upgrade.scratch import ScratchEnv

    return ScratchEnv(
        root=tmp_path / "venv", python=tmp_path / "venv" / "bin" / "python", reused=True
    )


def test_substrate_tests_path_found(tmp_path):
    package = tmp_path / "site" / "sane_core"
    (package / "tests").mkdir(parents=True)

    def runner(args, *, cwd=None, timeout=None):
        return subprocess.CompletedProcess(list(args), 0, stdout=f"{package}\n", stderr="")

    assert verify.substrate_tests_path(_scratch(tmp_path), runner=runner) == package / "tests"


def test_substrate_tests_path_sibling_dir(tmp_path):
    package = tmp_path / "site" / "sane_core"
    package.mkdir(parents=True)
    (package.parent / "tests").mkdir()

    def runner(args, *, cwd=None, timeout=None):
        return subprocess.CompletedProcess(list(args), 0, stdout=str(package), stderr="")

    found = verify.substrate_tests_path(_scratch(tmp_path), runner=runner)
    assert found == package.parent / "tests"


def test_substrate_tests_path_probe_failure(tmp_path):
    assert verify.substrate_tests_path(_scratch(tmp_path), runner=_runner_with(1)) is None


def test_substrate_tests_path_no_tests_dir(tmp_path):
    package = tmp_path / "site" / "sane_core"
    package.mkdir(parents=True)

    def runner(args, *, cwd=None, timeout=None):
        return subprocess.CompletedProcess(list(args), 0, stdout=str(package), stderr="")

    assert verify.substrate_tests_path(_scratch(tmp_path), runner=runner) is None


# --- run_verify_suites -----------------------------------------------------------


def _make_app_backend(tmp_path) -> Path:
    root = tmp_path / "theapp"
    tests = root / "backend" / "tests"
    tests.mkdir(parents=True)
    (tests / "test_ok.py").write_text("def test_ok():\n    assert True\n")
    versions = root / "backend" / "alembic" / "versions"
    _write_migration(versions, "001_initial_auth_schema", "aaa1", None)
    return root


def _suite_runner(tmp_path, substrate_dir: Path | None):
    def runner(args, *, cwd=None, timeout=None):
        args = list(args)
        if args[1:2] == ["-c"]:  # substrate probe
            if substrate_dir is None:
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="no module")
            return subprocess.CompletedProcess(args, 0, stdout=str(substrate_dir), stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="2 passed in 0.01s\n", stderr="")

    return runner


def test_run_verify_suites_with_substrate(tmp_path):
    app_root = _make_app_backend(tmp_path)
    substrate = tmp_path / "site" / "sane_core"
    (substrate / "tests").mkdir(parents=True)
    versions = substrate / "alembic" / "versions"
    _write_migration(versions, "001_initial_auth_schema", "aaa1", None)
    _write_migration(versions, "002_add_themes_table", "bbb2", "aaa1")

    suites, delta = verify.run_verify_suites(
        app_root, _scratch(tmp_path), runner=_suite_runner(tmp_path, substrate)
    )
    assert [suite.name for suite in suites] == ["substrate", "app"]
    assert all(suite.passed == 2 for suite in suites)
    assert [d.revision for d in delta] == ["bbb2"]


def test_run_verify_suites_finds_migrations_in_a_checkout(tmp_path):
    """A sane-core checkout: tests beside the package, migrations inside it."""
    app_root = _make_app_backend(tmp_path)
    backend = tmp_path / "checkout" / "backend"
    (backend / "tests").mkdir(parents=True)
    versions = backend / "sane_core" / "alembic" / "versions"
    _write_migration(versions, "001_initial_auth_schema", "aaa1", None)
    _write_migration(versions, "002_add_themes_table", "bbb2", "aaa1")

    _suites, delta = verify.run_verify_suites(
        app_root, _scratch(tmp_path), runner=_suite_runner(tmp_path, backend / "sane_core")
    )
    assert [d.revision for d in delta] == ["bbb2"]


def test_run_verify_suites_without_substrate_suite(tmp_path):
    app_root = _make_app_backend(tmp_path)
    suites, delta = verify.run_verify_suites(
        app_root, _scratch(tmp_path), runner=_suite_runner(tmp_path, None)
    )
    substrate = suites[0]
    assert substrate.passed == 0 and substrate.clean  # candidate ships no suite
    assert delta == ()


def test_run_verify_suites_app_without_tests_is_infrastructure_failure(tmp_path):
    root = tmp_path / "bare"
    (root / "backend").mkdir(parents=True)
    with pytest.raises(InfrastructureError):
        verify.run_verify_suites(root, _scratch(tmp_path), runner=_suite_runner(tmp_path, None))
