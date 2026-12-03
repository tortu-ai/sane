"""VerifyReport model + markdown/front-matter writer (data-model §2, FR-023).

A report is written only when verify *ran* (result ``clean`` or
``failures``); infrastructure failures never produce one. Reports are
append-only history under ``.sane/verify-reports/``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sane_cli.pin import SANE_CORE_GIT_URL, sane_core_tag

SCHEMA = "sane-base/verify-report/v1"
REPORTS_DIR = Path(".sane") / "verify-reports"


@dataclass(frozen=True)
class TestFailure:
    node_id: str
    message: str


@dataclass(frozen=True)
class SuiteResult:
    name: str
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    failures: tuple[TestFailure, ...] = ()

    @property
    def clean(self) -> bool:
        return self.failed == 0 and self.errors == 0


@dataclass(frozen=True)
class MigrationDelta:
    revision: str
    description: str
    bucket: str  # foundational | evolving
    applies_cleanly: bool


@dataclass(frozen=True)
class VerifyReport:
    app: str
    app_prefix: str
    pinned_version: str
    candidate_version: str
    sane_cli_version: str
    started_at: datetime
    finished_at: datetime
    suites: tuple[SuiteResult, ...] = ()
    new_migrations: tuple[MigrationDelta, ...] = ()

    @property
    def result(self) -> str:
        return "clean" if all(suite.clean for suite in self.suites) else "failures"

    @property
    def recommendation(self) -> str:
        return "adopt" if self.result == "clean" else "fix"


def _ts(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_frontmatter(report: VerifyReport) -> str:
    """Hand-rolled YAML front-matter block (fixed, small schema)."""
    lines = [
        "---",
        f"schema: {SCHEMA}",
        f"app: {report.app}",
        f"app_prefix: {report.app_prefix}",
        f"pinned_version: {report.pinned_version}",
        f"candidate_version: {report.candidate_version}",
        f"sane_cli_version: {report.sane_cli_version}",
        f"started_at: {_ts(report.started_at)}",
        f"finished_at: {_ts(report.finished_at)}",
        f"result: {report.result}",
        f"recommendation: {report.recommendation}",
        "suites:",
    ]
    for suite in report.suites:
        lines.append(
            f"  {suite.name}: {{passed: {suite.passed}, failed: {suite.failed}, "
            f"errors: {suite.errors}, skipped: {suite.skipped}}}"
        )
    if report.new_migrations:
        lines.append("new_migrations:")
        for migration in report.new_migrations:
            lines.append(f"  - revision: {migration.revision}")
            lines.append(f"    applies_cleanly: {str(migration.applies_cleanly).lower()}")
    else:
        lines.append("new_migrations: []")
    lines.append("---")
    return "\n".join(lines) + "\n"


def render_markdown(report: VerifyReport) -> str:
    """Front-matter + the four required body sections (data-model §2)."""
    out = [to_frontmatter(report)]
    out.append(
        f"\n# Verify Report — sane-core {report.pinned_version} → {report.candidate_version}\n"
    )

    # 1. Summary
    out.append("## Summary\n")
    if report.result == "clean":
        out.append(
            f"All suites passed against sane-core {report.candidate_version}. "
            "The candidate is safe to adopt for this app as tested.\n"
        )
    else:
        failing = [suite.name for suite in report.suites if not suite.clean]
        out.append(
            f"Verify ran to completion and found failures in: {', '.join(failing)}. "
            "The fix phase is needed before adopting the candidate.\n"
        )

    # 2. Suite Results
    out.append("## Suite Results\n")
    out.append("| Suite | Passed | Failed | Errors | Skipped |")
    out.append("|---|---|---|---|---|")
    for suite in report.suites:
        out.append(
            f"| {suite.name} | {suite.passed} | {suite.failed} | {suite.errors} | {suite.skipped} |"
        )
    out.append("")
    for suite in report.suites:
        if suite.failures:
            out.append(f"Failing tests — {suite.name}:\n")
            for failure in suite.failures:
                out.append(f"- `{failure.node_id}` — {failure.message}")
            out.append("")

    # 3. Migration Delta
    out.append("## Migration Delta\n")
    if not report.new_migrations:
        out.append("No new Alembic migrations between the pinned and candidate versions.\n")
    else:
        out.append("| Revision | Description | Bucket | Applies cleanly |")
        out.append("|---|---|---|---|")
        for migration in report.new_migrations:
            out.append(
                f"| {migration.revision} | {migration.description} | {migration.bucket} | "
                f"{'yes' if migration.applies_cleanly else 'no'} |"
            )
        out.append("")

    # 4. Recommended Next Step
    out.append("## Recommended Next Step\n")
    if report.recommendation == "adopt":
        out.append(
            "Adopt (a deliberate human action — sane-cli never changes the pin):\n\n"
            f"1. Edit `[tool.sane].sane_core_version` in `backend/pyproject.toml` "
            f"to `{report.candidate_version}` yourself.\n"
            "2. Commit the change.\n"
            "3. Re-run `sane upgrade --check` to confirm the new pin is current.\n"
        )
    else:
        out.append(
            "Fix the failures above, then re-run `sane upgrade`.\n\n"
            "For fix-phase guidance, see the sane-core "
            f"{report.candidate_version} release notes ({SANE_CORE_GIT_URL}/releases/tag/"
            f"{sane_core_tag(report.candidate_version)}) and `core/CHANGELOG.md` in "
            f"{SANE_CORE_GIT_URL}. Adoption remains a manual manifest edit + commit "
            "after a clean verify.\n"
        )
    return "\n".join(out)


def write(app_root: Path, report: VerifyReport) -> Path:
    """Write the report under ``.sane/verify-reports/``; never touches prior reports."""
    directory = app_root / REPORTS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    stem = report.finished_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"{stem}.md"
    counter = 1
    while path.exists():  # append-only: never overwrite an existing report
        path = directory / f"{stem}-{counter}.md"
        counter += 1
    path.write_text(render_markdown(report), encoding="utf-8")
    return path
