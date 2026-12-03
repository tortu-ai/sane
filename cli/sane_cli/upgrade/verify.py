"""Verify-phase orchestration: suites in the scratch env + migration delta.

Runs the substrate suite (from the installed candidate) and the app's own
suite with the scratch interpreter in a temp workspace; the app's venv and
lockfiles are never touched. Suite results are parsed from pytest's summary
output. If a suite *cannot execute* (as opposed to failing), that is an
infrastructure failure — no report gets written (FR-024).
"""

from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from sane_cli.errors import InfrastructureError
from sane_cli.scaffold.installer import Runner, default_runner
from sane_cli.upgrade.report import MigrationDelta, SuiteResult, TestFailure
from sane_cli.upgrade.scratch import ScratchEnv

_COUNT_RE = re.compile(r"(\d+) (passed|failed|error|errors|skipped)")
_FAILED_LINE_RE = re.compile(r"^FAILED (\S+)(?: - (.*))?$", re.MULTILINE)
_REVISION_RE = re.compile(r"^revision(?::[^=]+)?=\s*['\"]([0-9A-Za-z_-]+)['\"]", re.MULTILINE)
_DOWN_REVISION_RE = re.compile(
    r"^down_revision(?::[^=]+)?=\s*(?:['\"]([0-9A-Za-z_-]+)['\"]|None)", re.MULTILINE
)

#: Filename keywords that mark a migration as foundational (auth/theme/registry
#: tables — the A-half of the A+C hybrid, ADR_S0001 §3).
_FOUNDATIONAL_HINTS = ("auth", "theme", "registry", "registered_apps", "user", "session")

# pytest exit codes that mean "the run executed" (0 ok, 1 failures, 5 no tests).
_EXECUTED_RETURNCODES = (0, 1, 5)


def parse_pytest_output(output: str) -> tuple[int, int, int, int, list[TestFailure]]:
    """Extract (passed, failed, errors, skipped, failures) from pytest output."""
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    for line in reversed(output.splitlines()):
        found = _COUNT_RE.findall(line)
        if found:
            for number, kind in found:
                counts["errors" if kind.startswith("error") else kind] = int(number)
            break
    failures = [
        TestFailure(node_id=node, message=(message or "").strip())
        for node, message in _FAILED_LINE_RE.findall(output)
    ]
    return counts["passed"], counts["failed"], counts["errors"], counts["skipped"], failures


def run_suite(
    name: str,
    python: Path,
    test_path: Path,
    *,
    runner: Runner = default_runner,
    cwd: Path | None = None,
) -> SuiteResult:
    """Run one pytest suite with the scratch interpreter; parse the results."""
    args = [
        str(python),
        "-m",
        "pytest",
        str(test_path),
        "-q",
        "--no-header",
        "-p",
        "no:cacheprovider",
    ]
    result = runner(args, cwd=cwd)
    if result.returncode not in _EXECUTED_RETURNCODES:
        tail = ((result.stderr or "") + "\n" + (result.stdout or "")).strip()[-500:]
        raise InfrastructureError(
            f"the {name} suite could not execute (pytest exited {result.returncode}).\n{tail}",
            remedy="fix the environment issue and re-run 'sane upgrade' "
            "(try --rebuild for a fresh scratch venv)",
        )
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    passed, failed, errors, skipped, failures = parse_pytest_output(output)
    return SuiteResult(
        name=name,
        passed=passed,
        failed=failed,
        errors=errors,
        skipped=skipped,
        failures=tuple(failures),
    )


def substrate_tests_path(scratch: ScratchEnv, *, runner: Runner = default_runner) -> Path | None:
    """Locate the installed candidate's test suite inside the scratch venv."""
    probe = "import pathlib, sane_core;print(pathlib.Path(sane_core.__file__).resolve().parent)"
    result = runner([str(scratch.python), "-c", probe])
    if result.returncode != 0:
        return None
    package_dir = Path((result.stdout or "").strip())
    for candidate in (package_dir / "tests", package_dir.parent / "tests"):
        if candidate.is_dir():
            return candidate
    return None


def _parse_chain(versions_dir: Path) -> dict[str, str | None]:
    """Map revision -> down_revision for every migration file in a directory."""
    chain: dict[str, str | None] = {}
    if not versions_dir.is_dir():
        return chain
    for path in sorted(versions_dir.glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        revision_match = _REVISION_RE.search(text)
        if not revision_match:
            continue
        down_match = _DOWN_REVISION_RE.search(text)
        chain[revision_match[1]] = down_match[1] if down_match and down_match[1] else None
    return chain


def _describe(versions_dir: Path, revision: str) -> str:
    for path in sorted(versions_dir.glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        match = _REVISION_RE.search(text)
        if match and match[1] == revision:
            first_line = text.lstrip().splitlines()[0].strip('"' + "'")
            return first_line.strip() or path.stem
    return revision


def collect_migration_delta(
    candidate_versions_dir: Path | None, app_versions_dir: Path
) -> tuple[MigrationDelta, ...]:
    """New substrate revisions vs the app's snapshotted chain + applicability."""
    if candidate_versions_dir is None:
        return ()
    candidate_chain = _parse_chain(candidate_versions_dir)
    app_chain = _parse_chain(app_versions_dir)
    known = set(app_chain)
    deltas: list[MigrationDelta] = []
    for revision, down in candidate_chain.items():
        if revision in app_chain:
            continue
        description = _describe(candidate_versions_dir, revision)
        bucket = (
            "foundational"
            if any(hint in description.lower() for hint in _FOUNDATIONAL_HINTS)
            else "evolving"
        )
        applies_cleanly = down is None or down in known
        known.add(revision)
        deltas.append(
            MigrationDelta(
                revision=revision,
                description=description,
                bucket=bucket,
                applies_cleanly=applies_cleanly,
            )
        )
    return tuple(deltas)


def run_verify_suites(
    app_root: Path,
    scratch: ScratchEnv,
    *,
    runner: Runner = default_runner,
) -> tuple[tuple[SuiteResult, ...], tuple[MigrationDelta, ...]]:
    """Execute both suites in a temp workspace + collect the migration delta."""
    workspace = Path(tempfile.mkdtemp(prefix="sane-verify-"))
    try:
        suites: list[SuiteResult] = []

        substrate_tests = substrate_tests_path(scratch, runner=runner)
        if substrate_tests is not None:
            suites.append(run_suite("substrate", scratch.python, substrate_tests, runner=runner))
        else:
            suites.append(SuiteResult(name="substrate"))  # candidate ships no test suite

        app_tests_src = app_root / "backend" / "tests"
        if not app_tests_src.is_dir():
            raise InfrastructureError(
                f"the app has no test suite at {app_tests_src} — verify cannot evaluate "
                "the candidate against this app.",
                remedy="add backend tests (scaffolded apps ship a starter suite)",
            )
        app_tests = workspace / "app-tests"
        shutil.copytree(app_tests_src, app_tests)
        # Make the app package importable for its copied tests.
        suites.append(
            run_suite(
                "app",
                scratch.python,
                app_tests,
                runner=runner,
                cwd=app_root / "backend",
            )
        )

        candidate_versions = None
        if substrate_tests is not None:
            # sane-core keeps its migrations in the package (sane_core/alembic);
            # releases before that kept them beside it (backend/alembic).
            root = substrate_tests.parent
            candidates = (
                root / "sane_core" / "alembic" / "versions",
                root / "alembic" / "versions",
            )
            candidate_versions = next((path for path in candidates if path.is_dir()), None)
        migration_delta = collect_migration_delta(
            candidate_versions, app_root / "backend" / "alembic" / "versions"
        )
        return tuple(suites), migration_delta
    finally:
        shutil.rmtree(workspace, ignore_errors=True)
