"""Canon conformance + the spec-kit merge rule (core step 4, open-question #2).

Open-question #2 (spec-kit sequencing risk): step 4 (canon conformance) and
step 5 (``sane init``) each carry their own spec-kit initialization, so the
repo must not end up with two competing ``.specify/`` baselines.

**Merge rule (resolved):** ``sane init`` OWNS the single canonical ``.specify/``
baseline — it is delivered by construction as part of the scaffold. Canon
conformance NEVER initializes a second spec-kit; it is additive and idempotent:

* Greenfield — capstone conformance rule "conform BEFORE build" is satisfied by
  construction (the scaffold ships the constitution); this step only reconciles
  the docs/planning/structure layer on top of the init-produced baseline.
* Migration — "conform DURING": the init baseline is canonical; a pre-existing
  legacy ``.specify/`` carried in by the migrated repo is PRESERVED under
  ``.specify.legacy/`` (never silently overwritten or duplicated) — this is done
  in ``migrate`` so exactly one ``.specify/`` remains. This step then ensures the
  baseline is present (gap-filling it if the legacy repo had none) and writes the
  conformance planning record.

The deeper "how to reconcile a legacy .specify doc-by-doc vs preserve-wholesale"
is a canon policy call flagged for Doug; the reversible preserve-under-legacy
shape is implemented so migration is never blocked on it.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sane_cli.boot.request import BootRequest
from sane_cli.scaffold import render

CONFORMANCE_DOC = Path("docs") / "planning" / "conformance.md"


def _specify_root(target: Path) -> Path:
    return target / ".specify"


def has_baseline(target: Path) -> bool:
    """True when the single canonical spec-kit baseline is present."""
    return (_specify_root(target) / "memory" / "constitution.md").is_file()


def ensure_baseline(target: Path, ctx: dict) -> bool:
    """Gap-fill the spec-kit baseline iff absent; return True if it was rendered.

    Enforces the merge rule: exactly one ``.specify/``. If a baseline already
    exists (init produced it, or migration preserved+seeded it) this is a no-op —
    conformance never lays down a competing baseline.
    """
    if has_baseline(target):
        return False
    render.render_tree("speckit", _specify_root(target), ctx)
    return True


def conform(target: Path, request: BootRequest, ctx: dict, *, now: datetime | None = None) -> Path:
    """Fold canon conformance into the build (idempotent). Returns the record path.

    Conformance here is docs/planning/structure — the code-structural half is
    delivered by the sane-cli scaffold by construction (capstone conformance
    rule). Concretely: guarantee the single spec-kit baseline, then write an
    idempotent conformance record under ``docs/planning/``.
    """
    ensure_baseline(target, ctx)
    stamp = (now or datetime.now().astimezone()).isoformat()
    record = target / CONFORMANCE_DOC
    record.parent.mkdir(parents=True, exist_ok=True)
    mode = "migration (conform DURING)" if request.is_migration else "greenfield (conform BEFORE)"
    record.write_text(
        "# Canon conformance record\n\n"
        f"- app: {request.app_name}\n"
        f"- repo: {request.repo_name}\n"
        f"- mode: {mode}\n"
        f"- spec-kit baseline: single `.specify/` owned by `sane init` (merge rule #2)\n"
        f"- conformed_at: {stamp}\n\n"
        "Conformance covers docs/planning/structure; the code-structural half is\n"
        "delivered by the sane-cli scaffold (`create_sane_app`) by construction.\n",
        encoding="utf-8",
    )
    return record


def confirm_conformance(target: Path) -> bool:
    """Final-conformance confirm (closing-step): one baseline + the record exist."""
    legacy_dupe = (target / ".specify.legacy").exists() and not has_baseline(target)
    return has_baseline(target) and (target / CONFORMANCE_DOC).is_file() and not legacy_dupe
