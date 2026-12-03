"""Legacy-Parity pre-flight sweep (Fable ruling ②a; spec:
``260716-legacy-parity-preflight-sweep.md``).

What it does
------------
Reads the durable legacy-surface manifest sane boot's migrate path persists
(``docs/planning/migration-legacy.json``) and runs the sweep:

1. **Inventory (deterministic):** enumerate every retained legacy surface AND
   every surfaced carry-over gap the manifest records — ``main_legacy.py``,
   ``.specify.legacy/``, not-yet-swapped subsystems, route collisions,
   unverifiable collisions, uncarried/dropped router targets, routes hung
   directly on the app, and legacy app middleware.
2. **Verdict per surface (inference at the leaf):** a typed
   :class:`VerdictResolver` hook returns PARITY / GAP / RETAIN per surface — the
   seam where a *bounded* PRPF inference-leaf verdict plugs in (spec: "inference
   only at leaves"). No inference call is invented; the default
   :class:`DeterministicScaffoldResolver` judges only from manifest facts.
3. **Arithmetic greenlight (Doug's condition):** the app clears only when the
   manifest is validated (fail-closed) AND every surface is cleared.

Output — Crucible coverage-report shape (Fable's forward-compat contract),
emitted verbatim::

    {"sweep": "legacy-parity", "app": "...", "generated_at": "...",
     "surfaces": [{"id","kind","verdict","evidence","note"}],
     "waivers":  [{"surface_id","owner","expires"}],
     "greenlight": <bool>}

Greenlight arithmetic (blessed against Fable's note — TRUE iff every surface is
PARITY (→removal planned) OR GAP (→fixed) OR RETAIN (→covered by a waiver)):

- **PARITY** clears unconditionally.
- A genuinely **fixed GAP** re-sweeps to PARITY; a GAP still reported blocks
  unless an owner takes the explicit, documented decision to ship with it,
  expressed as an unexpired **waiver**.
- **RETAIN** clears only under an unexpired matching **waiver**.

Two safety rails added after adversarial review:

- **Fail closed (#6):** a manifest missing ``legacy_surfaces`` or not explicitly
  ``complete`` yields ``greenlight=false`` regardless of surfaces. Only a
  validated manifest (complete, with a surfaces block) may greenlight — including
  the vacuous zero-surface case.
- **Waiver expiry (#7):** a waiver whose ``expires`` is a date in the past does
  NOT clear its surface. Milestone-named expiries (non-dates) are treated as
  active (not time-bound).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Protocol, runtime_checkable

# Mirrors ``sane_cli.boot.migrate.LEGACY_MANIFEST_RELPATH`` — declared here too
# so the sweep stays standalone/absorbable (Crucible ingests the manifest, not
# the boot package).
MANIFEST_RELPATH = "docs/planning/migration-legacy.json"

PARITY = "PARITY"
GAP = "GAP"
RETAIN = "RETAIN"
VERDICTS: tuple[str, ...] = (PARITY, GAP, RETAIN)

# Kinds whose retained legacy is a judged keep/replace decision (RETAIN by
# default — needs a waiver). Everything else surfaced is a hard GAP by default
# (a lost/dropped/conflicting route that must be fixed or explicitly waived).
_RETAIN_KINDS = frozenset({"entrypoint", "spec-baseline", "subsystem", "app-middleware"})
# Gate-integrity gaps: the manifest looks incomplete, so nothing may greenlight.
_GATE_INTEGRITY_KINDS = frozenset({"entrypoint-not-located", "empty-carry-suspicious"})


@dataclass(frozen=True)
class LegacySurface:
    """One retained legacy surface / surfaced carry-over gap from the manifest."""

    id: str
    kind: str
    evidence: str = ""
    note: str = ""


@dataclass(frozen=True)
class Verdict:
    """A per-surface parity verdict — the output of the inference leaf."""

    verdict: str
    evidence: str = ""
    note: str = ""


@dataclass(frozen=True)
class Waiver:
    """A documented decision to keep a legacy surface for now."""

    surface_id: str
    owner: str
    expires: str  # ISO date (time-bound) or milestone name (not time-bound)


@runtime_checkable
class VerdictResolver(Protocol):
    """The inference-leaf seam: judge parity for one surface."""

    def resolve(self, surface: LegacySurface) -> Verdict: ...


class DeterministicScaffoldResolver:
    """Conservative default resolver — judges ONLY from manifest facts.

    No inference call is invented (that is the leaf's job). It assigns a GAP to
    any surfaced lost/conflicting route and a RETAIN to any judged keep/replace
    surface, so nothing silently greenlights until a real per-surface verdict or
    a waiver is supplied.
    """

    def resolve(self, surface: LegacySurface) -> Verdict:
        if surface.kind == "app-unidentified":
            return Verdict(
                GAP,
                evidence=surface.evidence,
                note="App entrypoint not statically identified — routes may be uncarried; "
                "manual verification required.",
            )
        if surface.kind in _GATE_INTEGRITY_KINDS:
            # These carry their own explanation; a generic note would hide why
            # the gate is blocking.
            return Verdict(GAP, evidence=surface.evidence, note=surface.note)
        if surface.kind in _RETAIN_KINDS:
            return Verdict(
                RETAIN,
                evidence=surface.evidence,
                note="Retained legacy surface awaiting parity adjudication "
                "(inference leaf pending).",
            )
        return Verdict(
            GAP,
            evidence=surface.evidence,
            note="Carry-over gap — must be fixed or explicitly waived before public release.",
        )


def inventory_surfaces(manifest: dict) -> list[LegacySurface]:
    """Deterministic inventory of retained legacy surfaces + surfaced gaps."""
    surfaces: list[LegacySurface] = []
    legacy = manifest.get("legacy_surfaces", {}) or {}

    # Gate integrity (NEW-1): a factory/aliased entrypoint yields no include_router
    # calls in main_legacy, so nothing is carried and nothing lands in
    # `uncarried` — the routes registered inside the factory would slip past the
    # gate. An explicit app_identified=False is itself a hard GAP.
    if manifest.get("app_identified") is False:
        surfaces.append(
            LegacySurface(
                "app-unidentified",
                "app-unidentified",
                str(legacy.get("main_legacy") or manifest.get("target_root") or "main_legacy.py"),
                "App entrypoint not statically identified — routes may be uncarried; "
                "manual verification required.",
            )
        )

    # Gate integrity: no backend entrypoint located at all (FIX 2 / CF pilot).
    # A factory/aliased or unlocatable entrypoint means routes may be ENTIRELY
    # uncarried while nothing else surfaces — a hard GAP that blocks greenlight.
    if manifest.get("entrypoint_located") is False:
        surfaces.append(
            LegacySurface(
                "entrypoint-not-located",
                "entrypoint-not-located",
                str(manifest.get("target_root") or "backend/"),
                "Migration rewired but no backend entrypoint package was located — "
                "routes may be entirely uncarried; manual verification required.",
            )
        )

    # Gate integrity (SF-3): a rewired app whose FastAPI instance WAS identified
    # but exposes zero carried routers, zero direct routes, and zero uncarried
    # targets is almost certainly a discovery miss (routes wired by a helper the
    # static pass didn't follow — the exact CF failure shape). Emit a hard GAP so
    # it cannot be greenlit by routinely waiving only the generic main_legacy
    # RETAIN. Counts come straight from the manifest's own lists.
    if (
        manifest.get("rewired") is True
        and manifest.get("app_identified") is True
        and not (manifest.get("carried_routers") or [])
        and not (manifest.get("direct_app_routes") or [])
        and not (manifest.get("uncarried_targets") or [])
    ):
        surfaces.append(
            LegacySurface(
                "empty-carry-suspicious",
                "empty-carry-suspicious",
                str(legacy.get("main_legacy") or manifest.get("target_root") or "backend/"),
                "FastAPI app located but exposes no routes — almost certainly a "
                "discovery miss; confirm before waiving.",
            )
        )

    if legacy.get("main_legacy"):
        surfaces.append(
            LegacySurface(
                "main_legacy.py",
                "entrypoint",
                str(legacy["main_legacy"]),
                "Preserved pre-migration FastAPI entry point.",
            )
        )
    if legacy.get("specify_legacy"):
        surfaces.append(
            LegacySurface(
                ".specify.legacy",
                "spec-baseline",
                str(legacy["specify_legacy"]),
                "Preserved legacy spec-kit baseline (merge rule #2).",
            )
        )
    for name in legacy.get("not_yet_swapped", []) or []:
        pkg = manifest.get("entrypoint_package") or "app"
        surfaces.append(
            LegacySurface(
                f"subsystem:{name}",
                "subsystem",
                f"backend/{pkg}/{name}/",
                f"App carries its own '{name}' alongside sane_core.{name}.",
            )
        )
    for col in manifest.get("route_collisions", []) or []:
        path = col.get("path", "?")
        source = col.get("source", "?")
        surfaces.append(
            LegacySurface(
                f"route-collision:{path}",
                "route-collision",
                f"{source} -> {path}",
                "Auto-carried app route collides with a sane-native surface.",
            )
        )
    for ref in manifest.get("collision_unverifiable", []) or []:
        surfaces.append(
            LegacySurface(
                f"collision-unverifiable:{ref}",
                "collision-unverifiable",
                str(ref),
                "Carried router has no literal include prefix; a router-level "
                "prefix collision could not be verified statically.",
            )
        )
    for item in manifest.get("uncarried_targets", []) or []:
        ref = item.get("ref", "?") if isinstance(item, dict) else str(item)
        reason = item.get("reason", "") if isinstance(item, dict) else ""
        surfaces.append(
            LegacySurface(
                f"uncarried:{ref}",
                "uncarried-route",
                f"{ref} — {reason}" if reason else str(ref),
                "Router could not be auto-carried; its routes are NOT mounted.",
            )
        )
    for path in manifest.get("direct_app_routes", []) or []:
        surfaces.append(
            LegacySurface(
                f"direct-route:{path}",
                "direct-route",
                str(path),
                "Route declared directly on the legacy app (no router); NOT carried.",
            )
        )
    for mw in manifest.get("app_middleware", []) or []:
        ref = mw.get("ref", "?") if isinstance(mw, dict) else str(mw)
        detail = mw.get("detail", "") if isinstance(mw, dict) else ""
        surfaces.append(
            LegacySurface(
                f"middleware:{ref}",
                "app-middleware",
                detail or str(ref),
                "Legacy app middleware — not carried; adjudicate replace-vs-retain.",
            )
        )
    return surfaces


def _manifest_validated(manifest: dict) -> bool:
    """Fail-closed gate (#6): only a complete manifest with a surfaces block."""
    return isinstance(manifest.get("legacy_surfaces"), dict) and manifest.get("complete") is True


def _parse_expiry(expires: str) -> date | None:
    """An ISO date if *expires* is one, else None (milestone name — not time-bound)."""
    try:
        return date.fromisoformat(expires)
    except (ValueError, TypeError):
        return None


def _active_waived_ids(waivers: list[Waiver], now: datetime) -> set[str]:
    """Surface ids covered by an UNEXPIRED waiver (#7)."""
    today = now.date()
    active: set[str] = set()
    for waiver in waivers:
        expiry = _parse_expiry(waiver.expires)
        if expiry is None or today <= expiry:
            active.add(waiver.surface_id)
    return active


def _cleared(verdict: str, surface_id: str, waived: set[str]) -> bool:
    """PARITY clears unconditionally; GAP/RETAIN clear only under an active waiver."""
    if verdict == PARITY:
        return True
    return surface_id in waived


def run_sweep(
    manifest: dict,
    *,
    resolver: VerdictResolver | None = None,
    waivers: list[Waiver] | None = None,
    generated_at: str | None = None,
    now: datetime | None = None,
    boot_smoke=None,
) -> dict:
    """Run the Legacy-Parity sweep → the Crucible coverage-report dict.

    ``resolver`` is the inference-leaf hook (defaults to the deterministic
    scaffold). ``waivers`` are documented keep decisions (expiry enforced via
    ``now``). ``generated_at`` / ``now`` are injectable for deterministic tests.
    ``boot_smoke`` is an optional runtime-smoke result (duck-typed:
    ``.passed`` / ``.evidence`` / ``.note``) folded in as one extra ``boot-smoke``
    surface — GAP on failure (blocks greenlight), PARITY on pass. The locked
    coverage-report schema is unchanged; only a surface is added.
    """
    resolver = resolver or DeterministicScaffoldResolver()
    waiver_list = list(waivers or [])
    now = now or datetime.now(timezone.utc)
    waived = _active_waived_ids(waiver_list, now)

    surfaces = inventory_surfaces(manifest)
    report_surfaces: list[dict] = []
    all_cleared = True
    for surface in surfaces:
        verdict = resolver.resolve(surface)
        if verdict.verdict not in VERDICTS:
            raise ValueError(
                f"resolver returned invalid verdict {verdict.verdict!r} for {surface.id!r}; "
                f"expected one of {VERDICTS}"
            )
        report_surfaces.append(
            {
                "id": surface.id,
                "kind": surface.kind,
                "verdict": verdict.verdict,
                "evidence": verdict.evidence or surface.evidence,
                "note": verdict.note or surface.note,
            }
        )
        if not _cleared(verdict.verdict, surface.id, waived):
            all_cleared = False

    # Runtime boot-smoke (Fable #5): fold the result in as one extra surface —
    # GAP on failure blocks greenlight; PARITY on pass is informational.
    if boot_smoke is not None:
        smoke_verdict = PARITY if boot_smoke.passed else GAP
        report_surfaces.append(
            {
                "id": "boot-smoke",
                "kind": "boot-smoke",
                "verdict": smoke_verdict,
                "evidence": boot_smoke.evidence,
                "note": boot_smoke.note,
            }
        )
        if not _cleared(smoke_verdict, "boot-smoke", waived):
            all_cleared = False

    # Fail closed (#6): an unvalidated/incomplete manifest never greenlights.
    greenlight = all_cleared and _manifest_validated(manifest)

    stamp = generated_at or datetime.now(timezone.utc).isoformat()
    return {
        "sweep": "legacy-parity",
        "app": manifest.get("app", "<unknown>"),
        "generated_at": stamp,
        "surfaces": report_surfaces,
        "waivers": [
            {"surface_id": w.surface_id, "owner": w.owner, "expires": w.expires}
            for w in waiver_list
        ],
        "greenlight": greenlight,
    }


def load_manifest(path: Path | str) -> dict:
    """Load the legacy-surface manifest from an app target root or a file path."""
    p = Path(path)
    if p.is_dir():
        p = p / MANIFEST_RELPATH
    return json.loads(p.read_text(encoding="utf-8"))
