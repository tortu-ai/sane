"""sane-core runs the same secrets runner sane-cli puts in every app.

core/scripts/secrets/ is a copy of the app template's scripts/secrets/, so a
fix to one must land in both. This test fails when they drift.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
TEMPLATE = REPO / "cli" / "sane_cli" / "templates" / "app" / "scripts" / "secrets"
CORE = REPO / "core" / "scripts" / "secrets"


@pytest.mark.skipif(not CORE.is_dir(), reason="sane-core not in this checkout")
def test_core_secrets_runner_matches_app_template():
    template = sorted(p.relative_to(TEMPLATE) for p in TEMPLATE.rglob("*.py"))
    core = sorted(p.relative_to(CORE) for p in CORE.rglob("*.py"))
    assert core == template
    for rel in template:
        assert (CORE / rel).read_text() == (TEMPLATE / rel).read_text(), rel
