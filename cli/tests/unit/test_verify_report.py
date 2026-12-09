"""Verify-report writer tests (T031, data-model §2)."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from sane_cli.upgrade.report import (
    MigrationDelta,
    SuiteResult,
    TestFailure,
    VerifyReport,
    render_markdown,
    to_frontmatter,
    write,
)

START = datetime(2026, 7, 3, 18, 2, 11, tzinfo=timezone.utc)
END = datetime(2026, 7, 3, 18, 6, 40, tzinfo=timezone.utc)


def clean_report() -> VerifyReport:
    return VerifyReport(
        app="myapp",
        app_prefix="myapp",
        pinned_version="0.1.0",
        candidate_version="0.2.0",
        sane_cli_version="0.1.0",
        started_at=START,
        finished_at=END,
        suites=(
            SuiteResult(name="substrate", passed=391, skipped=3),
            SuiteResult(name="app", passed=42),
        ),
        new_migrations=(MigrationDelta("4f2a9c1d77aa", "add themes column", "foundational", True),),
    )


def failing_report() -> VerifyReport:
    return VerifyReport(
        app="myapp",
        app_prefix="myapp",
        pinned_version="0.1.0",
        candidate_version="0.2.0",
        sane_cli_version="0.1.0",
        started_at=START,
        finished_at=END,
        suites=(
            SuiteResult(name="substrate", passed=390, failed=1),
            SuiteResult(
                name="app",
                passed=40,
                failed=2,
                failures=(TestFailure("tests/test_x.py::test_a", "assert 1 == 2"),),
            ),
        ),
        new_migrations=(MigrationDelta("9b8e0d2c31fe", "widen tokens", "evolving", False),),
    )


def test_frontmatter_schema_clean():
    fm = to_frontmatter(clean_report())
    assert fm.startswith("---\n")
    assert "schema: sane-base/verify-report/v1" in fm
    assert "result: clean" in fm
    assert "recommendation: adopt" in fm
    assert "started_at: 2026-07-03T18:02:11Z" in fm
    assert "finished_at: 2026-07-03T18:06:40Z" in fm
    assert "substrate: {passed: 391, failed: 0, errors: 0, skipped: 3}" in fm
    assert "- revision: 4f2a9c1d77aa" in fm
    assert "applies_cleanly: true" in fm


def test_frontmatter_schema_failures():
    fm = to_frontmatter(failing_report())
    assert "result: failures" in fm
    assert "recommendation: fix" in fm
    assert "applies_cleanly: false" in fm


def test_markdown_has_four_required_sections():
    text = render_markdown(clean_report())
    sections = ("## Summary", "## Suite Results", "## Migration Delta", "## Recommended Next Step")
    for section in sections:
        assert section in text


def test_adopt_recommendation_is_manual_edit_never_auto_bump():
    text = render_markdown(clean_report())
    assert "sane_core_version" in text
    assert "yourself" in text
    assert "sane-cli never changes the pin" in text
    assert "auto-bump" not in text.lower().replace("never auto-bump", "")


def test_fix_recommendation_points_at_upgrade_notes():
    text = render_markdown(failing_report())
    # H7: the notes live with the release in the monorepo, not a retired repo.
    assert "https://github.com/tortu-community/sane/releases/tag/core/v0.2.0" in text
    assert "core/CHANGELOG.md" in text
    assert "sane-dev" not in text
    assert "tests/test_x.py::test_a" in text


def test_write_uses_timestamped_filename(tmp_path):
    path = write(tmp_path, clean_report())
    assert path.parent == tmp_path / ".sane" / "verify-reports"
    assert re.fullmatch(r"20260703T180640Z\.md", path.name)
    assert path.read_text(encoding="utf-8").startswith("---\n")


def test_write_is_append_only(tmp_path):
    first = write(tmp_path, clean_report())
    original = first.read_text(encoding="utf-8")
    second = write(tmp_path, failing_report())
    assert first.exists() and second.exists()
    assert first != second
    assert first.read_text(encoding="utf-8") == original  # prior reports untouched


def test_empty_migration_delta_renders_explicitly(tmp_path):
    report = VerifyReport(
        app="myapp",
        app_prefix="myapp",
        pinned_version="0.1.0",
        candidate_version="0.2.0",
        sane_cli_version="0.1.0",
        started_at=START,
        finished_at=END,
        suites=(SuiteResult(name="substrate", passed=1), SuiteResult(name="app", passed=1)),
    )
    assert "new_migrations: []" in to_frontmatter(report)
    assert "No new Alembic migrations" in render_markdown(report)
