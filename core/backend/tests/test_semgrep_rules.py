"""The Semgrep XSS rules at the repo root (.semgrep/xss.yml) stay well formed.

A scanning job runs Semgrep with this file; a rule that doesn't parse would
break that job. Semgrep isn't a dependency here, so this test checks the YAML
and the rule shape, and asks Semgrep itself to validate the file only when it
is installed.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

RULES_FILE = Path(__file__).resolve().parents[3] / ".semgrep" / "xss.yml"

EXPECTED_IDS = {
    "sane-xss-dangerously-set-inner-html",
    "sane-xss-inner-html-assignment",
    "sane-xss-insert-adjacent-html",
    "sane-xss-document-write",
    "sane-xss-javascript-url",
    "sane-xss-html-response-formatted",
    "sane-xss-jinja2-autoescape-off",
    "sane-xss-markup-non-literal",
}

PATTERN_KEYS = {"pattern", "patterns", "pattern-either", "pattern-regex"}


def _rules() -> list[dict]:
    data = yaml.safe_load(RULES_FILE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert isinstance(data.get("rules"), list)
    return data["rules"]


def test_rules_file_parses_and_has_every_rule() -> None:
    ids = [rule["id"] for rule in _rules()]
    assert len(ids) == len(set(ids)), "duplicate rule id"
    assert set(ids) == EXPECTED_IDS


@pytest.mark.parametrize("rule", _rules(), ids=lambda rule: rule["id"])
def test_rule_shape(rule: dict) -> None:
    assert rule["id"].startswith("sane-xss-")
    assert isinstance(rule["message"], str) and rule["message"].strip()
    assert rule["severity"] in {"ERROR", "WARNING", "INFO"}
    assert rule["languages"] and set(rule["languages"]) <= {"python", "javascript", "typescript"}
    assert len(PATTERN_KEYS & rule.keys()) == 1, "exactly one top-level pattern key"


def test_safe_html_component_is_the_only_exclusion_on_the_frontend() -> None:
    rule = next(r for r in _rules() if r["id"] == "sane-xss-dangerously-set-inner-html")
    assert rule["paths"]["exclude"] == ["**/components/security/SafeHtml.tsx"]
    component = RULES_FILE.parents[1] / "core/frontend/components/security/SafeHtml.tsx"
    assert component.is_file()


SEMGREP = shutil.which("semgrep")


@pytest.mark.skipif(SEMGREP is None, reason="semgrep is not installed")
def test_semgrep_validates_the_rules() -> None:  # pragma: no cover - needs semgrep
    result = subprocess.run(  # noqa: S603 - fixed argv, no user input
        [str(SEMGREP), "--validate", "--metrics=off", "--config", str(RULES_FILE)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
