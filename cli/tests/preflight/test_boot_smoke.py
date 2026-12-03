"""Runtime boot-smoke (Fable #5) — healthy pass, state-contract 500 → GAP, import → GAP.

These exercise a real ASGI app, so they need FastAPI/httpx (present in a migrated
app's pre-flight env). ``importorskip`` keeps sane-cli's own suite green where the
web stack isn't installed.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI, Request  # noqa: E402

from sane_cli.preflight.boot_smoke import (  # noqa: E402
    BootSmokeResult,
    default_probes,
    run_boot_smoke,
    smoke_import,
)
from sane_cli.preflight.legacy_parity import GAP, PARITY, run_sweep  # noqa: E402
from sane_cli.preflight.run_legacy_parity import run as run_from_disk  # noqa: E402


def _healthy_app():
    app = FastAPI()

    @app.get("/api/v1/health")
    def health():
        return {"ok": True}

    return app


def _state_break_app():
    # Mirrors the tenancy state-contract break: a route reads an unpopulated
    # request.state key -> AttributeError -> 500 at runtime.
    app = FastAPI()

    @app.get("/")
    def root(request: Request):
        return {"tenant": request.state.tenant_id}

    return app


def _validated_manifest(**over):
    m = {
        "app": "cf",
        "complete": True,
        "legacy_surfaces": {"main_legacy": None, "specify_legacy": None, "not_yet_swapped": []},
        "route_collisions": [],
        "carried_routers": [],
    }
    m.update(over)
    return m


def test_boot_smoke_healthy_passes():
    assert run_boot_smoke(_healthy_app()).passed is True


def test_boot_smoke_state_break_fails():
    res = run_boot_smoke(_state_break_app())
    assert res.passed is False
    assert "/" in res.evidence and "500" in res.evidence


def test_smoke_import_failure_is_failed():
    res = smoke_import("sane_cli._does_not_exist:app")
    assert res.passed is False
    assert "import" in res.evidence


def test_run_sweep_folds_boot_smoke_gap_and_blocks():
    rep = run_sweep(_validated_manifest(), boot_smoke=BootSmokeResult(False, "/: 500", "broke"))
    surface = next(s for s in rep["surfaces"] if s["kind"] == "boot-smoke")
    assert surface["verdict"] == GAP
    assert rep["greenlight"] is False
    # Locked coverage-report schema unchanged.
    assert set(rep) == {"sweep", "app", "generated_at", "surfaces", "waivers", "greenlight"}
    assert set(surface) == {"id", "kind", "verdict", "evidence", "note"}


def test_run_sweep_boot_smoke_pass_is_parity_and_greenlights():
    rep = run_sweep(_validated_manifest(), boot_smoke=BootSmokeResult(True, "ok", "healthy"))
    surface = next(s for s in rep["surfaces"] if s["kind"] == "boot-smoke")
    assert surface["verdict"] == PARITY
    assert rep["greenlight"] is True


def test_runner_runs_smoke_and_gaps_on_500(tmp_path):
    mdir = tmp_path / "docs" / "planning"
    mdir.mkdir(parents=True)
    (mdir / "migration-legacy.json").write_text(json.dumps(_validated_manifest()))

    rep = run_from_disk(tmp_path, smoke_app=_state_break_app())
    kinds = {s["kind"] for s in rep["surfaces"]}
    assert "boot-smoke" in kinds
    assert rep["greenlight"] is False


def test_runner_healthy_smoke_greenlights(tmp_path):
    mdir = tmp_path / "docs" / "planning"
    mdir.mkdir(parents=True)
    (mdir / "migration-legacy.json").write_text(json.dumps(_validated_manifest()))

    rep = run_from_disk(tmp_path, smoke_app=_healthy_app())
    surface = next(s for s in rep["surfaces"] if s["kind"] == "boot-smoke")
    assert surface["verdict"] == PARITY
    assert rep["greenlight"] is True


def test_default_probes_include_carried_prefixes():
    manifest = _validated_manifest(carried_routers=[{"prefix": "/api/v1/cf"}, {"prefix": None}])
    probes = default_probes(manifest)
    assert "/" in probes and "/api/v1/health" in probes and "/api/v1/cf" in probes


# --- Locked Q1/Q2 behavior --------------------------------------------------


def _forbidden_app():
    # A gated route that returns 403 (the firewall enforcing) — under synthesized
    # auth this is a soft signal, NOT a failure (Q2).
    from fastapi import Response

    app = FastAPI()

    @app.get("/api/v1/cf")
    def scoped():
        return Response(status_code=403)

    return app


def _tenancy_echo_app():
    # A header-shim-style middleware that populates request.state.tenant_id from
    # the substrate's X-Tenant-Id header; the route asserts it arrived. If the
    # synthesized context did NOT reach the route, the assert -> 500 -> fail.
    from starlette.middleware.base import BaseHTTPMiddleware

    app = FastAPI()

    class _Shim(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            request.state.tenant_id = request.headers.get("X-Tenant-Id")
            return await call_next(request)

    app.add_middleware(_Shim)

    @app.get("/api/v1/cf")
    def scoped(request: Request):
        assert request.state.tenant_id == "boot-smoke-tenant"
        return {"ok": True}

    return app


def test_4xx_under_synth_auth_is_pass_but_recorded():
    res = run_boot_smoke(_forbidden_app(), probes=["/api/v1/cf"])
    assert res.passed is True  # 403 is not a 5xx
    assert "403" in res.note
    assert "soft signal" in res.note


def test_synthesized_tenancy_context_reaches_carried_route():
    # Proves Q1: the substrate tenancy headers are injected and drive the
    # request.state.tenant_id path (the route asserts the synth value, non-5xx).
    res = run_boot_smoke(_tenancy_echo_app(), probes=["/api/v1/cf"])
    assert res.passed is True


def test_state_contract_break_on_carried_route_fails():
    # A carried route reading an UNPOPULATED request.state key (broken swap) 500s
    # even under synthesized auth → hard fail.
    app = FastAPI()

    @app.get("/api/v1/cf")
    def scoped(request: Request):
        return {"persona": request.state.persona_id}

    res = run_boot_smoke(app, probes=["/api/v1/cf"])
    assert res.passed is False
    assert "500" in res.evidence
