"""Legacy-Parity sweep (Fable ruling ②a) — verdict arithmetic, fail-closed
validation, waiver expiry, and the exact Crucible coverage-report schema.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from sane_cli.preflight.legacy_parity import (
    GAP,
    PARITY,
    RETAIN,
    LegacySurface,
    Verdict,
    Waiver,
    inventory_surfaces,
    run_sweep,
)
from sane_cli.preflight.run_legacy_parity import run as run_from_disk

FIXED_STAMP = "2026-07-16T00:00:00+00:00"
NOW = datetime(2026, 7, 16, tzinfo=timezone.utc)


def _manifest(**over) -> dict:
    base = {
        "app": "careerforge",
        "complete": True,
        "legacy_surfaces": {
            "main_legacy": "backend/app/main_legacy.py",
            "specify_legacy": ".specify.legacy/",
            "not_yet_swapped": [],
        },
        "route_collisions": [],
    }
    base.update(over)
    return base


class _AllParity:
    def resolve(self, surface: LegacySurface) -> Verdict:
        return Verdict(PARITY, note="sane-native fully replaces it")


def test_coverage_report_matches_crucible_schema():
    report = run_sweep(_manifest(), generated_at=FIXED_STAMP, now=NOW)

    assert set(report) == {"sweep", "app", "generated_at", "surfaces", "waivers", "greenlight"}
    assert report["sweep"] == "legacy-parity"
    assert report["app"] == "careerforge"
    assert report["generated_at"] == FIXED_STAMP
    assert isinstance(report["greenlight"], bool)
    for surface in report["surfaces"]:
        assert set(surface) == {"id", "kind", "verdict", "evidence", "note"}
        assert surface["verdict"] in {PARITY, GAP, RETAIN}
    for waiver in report["waivers"]:
        assert set(waiver) == {"surface_id", "owner", "expires"}


def test_default_resolver_withholds_greenlight():
    report = run_sweep(_manifest(), generated_at=FIXED_STAMP, now=NOW)
    verdicts = {s["id"]: s["verdict"] for s in report["surfaces"]}
    assert verdicts["main_legacy.py"] == RETAIN
    assert verdicts[".specify.legacy"] == RETAIN
    assert report["greenlight"] is False


def test_all_parity_greenlights():
    report = run_sweep(_manifest(), resolver=_AllParity(), generated_at=FIXED_STAMP, now=NOW)
    assert all(s["verdict"] == PARITY for s in report["surfaces"])
    assert report["greenlight"] is True


def test_retain_with_matching_waivers_greenlights():
    waivers = [
        Waiver("main_legacy.py", "fable", "M4"),
        Waiver(".specify.legacy", "fable", "2026-09-01"),
    ]
    report = run_sweep(_manifest(), waivers=waivers, generated_at=FIXED_STAMP, now=NOW)
    assert report["greenlight"] is True
    assert len(report["waivers"]) == 2


def test_route_collision_is_gap_and_blocks_until_waived():
    man = _manifest(route_collisions=[{"path": "/api/v1", "source": "billing.router"}])

    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    collision = next(s for s in report["surfaces"] if s["kind"] == "route-collision")
    assert collision["verdict"] == GAP
    assert report["greenlight"] is False

    waivers = [
        Waiver("main_legacy.py", "fable", "M4"),
        Waiver(".specify.legacy", "fable", "M4"),
        Waiver("route-collision:/api/v1", "fable", "M4"),
    ]
    waived = run_sweep(man, waivers=waivers, generated_at=FIXED_STAMP, now=NOW)
    assert waived["greenlight"] is True


def test_uncarried_and_direct_routes_and_middleware_block_as_surfaces():
    man = _manifest(
        uncarried_targets=[
            {"ref": "sec.router", "reason": "non-literal include_router kwarg 'dependencies'"}
        ],
        direct_app_routes=["/legacy-direct"],
        app_middleware=[{"ref": "RateLimit", "detail": "app.add_middleware(RateLimit)"}],
        collision_unverifiable=["jobs.router"],
    )
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    kinds = {s["kind"] for s in report["surfaces"]}
    assert {"uncarried-route", "direct-route", "app-middleware", "collision-unverifiable"} <= kinds
    verdicts = {s["kind"]: s["verdict"] for s in report["surfaces"]}
    # dropped/unmounted/unverifiable routes are hard GAPs; middleware is a judged RETAIN
    assert verdicts["uncarried-route"] == GAP
    assert verdicts["direct-route"] == GAP
    assert verdicts["collision-unverifiable"] == GAP
    assert verdicts["app-middleware"] == RETAIN
    assert report["greenlight"] is False


def test_entrypoint_not_located_is_blocking_gap():
    # CF pilot / FIX 2: no backend entrypoint located → hard GAP → greenlight false.
    man = _manifest(entrypoint_located=False, entrypoint_package=None)
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    surface = next(s for s in report["surfaces"] if s["kind"] == "entrypoint-not-located")
    assert surface["verdict"] == GAP
    assert "manual verification required" in surface["note"]
    assert report["greenlight"] is False


def test_app_unidentified_is_blocking_gap():
    # NEW-1: a factory/aliased entrypoint (app_identified=False) yields a hard GAP
    # so routes that were 100% uncarried cannot slip past the gate.
    man = _manifest(app_identified=False)
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    surface = next(s for s in report["surfaces"] if s["kind"] == "app-unidentified")
    assert surface["verdict"] == GAP
    assert "manual verification required" in surface["note"]
    assert report["greenlight"] is False

    # Waiving only the entrypoint RETAINs does NOT clear the app-unidentified GAP.
    partial = [Waiver("main_legacy.py", "fable", "M4"), Waiver(".specify.legacy", "fable", "M4")]
    assert run_sweep(man, waivers=partial, generated_at=FIXED_STAMP, now=NOW)["greenlight"] is False

    # It clears only once the app-unidentified surface is explicitly adjudicated.
    full = partial + [Waiver("app-unidentified", "fable", "M4")]
    assert run_sweep(man, waivers=full, generated_at=FIXED_STAMP, now=NOW)["greenlight"] is True


def test_missing_legacy_surfaces_fails_closed():
    man = {"app": "x", "complete": True, "route_collisions": []}  # no legacy_surfaces
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    assert report["surfaces"] == []
    assert report["greenlight"] is False


def test_incomplete_manifest_fails_closed():
    man = _manifest()
    man["complete"] = False  # migration did not finish
    report = run_sweep(man, resolver=_AllParity(), generated_at=FIXED_STAMP, now=NOW)
    # even all-PARITY cannot greenlight an incomplete manifest
    assert report["greenlight"] is False


def test_validated_zero_surface_manifest_greenlights_vacuously():
    man = {
        "app": "greenfieldish",
        "complete": True,
        "legacy_surfaces": {"main_legacy": None, "specify_legacy": None, "not_yet_swapped": []},
        "route_collisions": [],
    }
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    assert report["surfaces"] == []
    assert report["greenlight"] is True


def test_expired_waiver_does_not_clear():
    waivers = [
        Waiver("main_legacy.py", "fable", "2026-01-01"),  # past
        Waiver(".specify.legacy", "fable", "2026-01-01"),  # past
    ]
    report = run_sweep(_manifest(), waivers=waivers, generated_at=FIXED_STAMP, now=NOW)
    assert report["greenlight"] is False

    # the same waivers, evaluated before their expiry, DO clear.
    early = datetime(2025, 12, 1, tzinfo=timezone.utc)
    report_early = run_sweep(_manifest(), waivers=waivers, generated_at=FIXED_STAMP, now=early)
    assert report_early["greenlight"] is True


def test_inventory_includes_not_yet_swapped_subsystems():
    man = _manifest(
        legacy_surfaces={
            "main_legacy": None,
            "specify_legacy": None,
            "not_yet_swapped": ["auth", "tenancy"],
        }
    )
    surfaces = inventory_surfaces(man)
    assert {s.id for s in surfaces} == {"subsystem:auth", "subsystem:tenancy"}
    assert all(s.kind == "subsystem" for s in surfaces)


def test_thin_runner_reads_manifest_from_disk(tmp_path):
    mdir = tmp_path / "docs" / "planning"
    mdir.mkdir(parents=True)
    (mdir / "migration-legacy.json").write_text(json.dumps(_manifest()), encoding="utf-8")

    report = run_from_disk(tmp_path, generated_at=FIXED_STAMP, now=NOW)
    assert report["sweep"] == "legacy-parity"
    assert report["app"] == "careerforge"
    assert report["greenlight"] is False


def test_empty_carry_suspicious_is_blocking_gap():
    # SF-3: app identified + rewired but 0 carried / 0 direct / 0 uncarried is a
    # near-certain discovery miss — a hard GAP that a lone main_legacy waiver
    # cannot greenlight.
    man = _manifest(
        rewired=True,
        app_identified=True,
        carried_routers=[],
        direct_app_routes=[],
        uncarried_targets=[],
    )
    report = run_sweep(man, generated_at=FIXED_STAMP, now=NOW)
    surface = next(s for s in report["surfaces"] if s["kind"] == "empty-carry-suspicious")
    assert surface["verdict"] == GAP
    assert "discovery miss" in surface["note"]
    assert report["greenlight"] is False

    partial = run_sweep(
        man, waivers=[Waiver("main_legacy.py", "fable", "M9")], generated_at=FIXED_STAMP, now=NOW
    )
    assert partial["greenlight"] is False
