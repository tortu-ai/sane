"""Backend entrypoint discovery (CF pilot fix).

Covers the four real fleet shapes: a NAMED-package app (``backend/cf/main.py``,
``packages=["cf"]``), the greenfield ``app/`` shape (via scan), a factory /
unlocatable entrypoint (fail closed), and the boot-verify tightening.
"""

from __future__ import annotations

import json

import pytest

from sane_cli.boot import interview as interview_mod
from sane_cli.boot import verify as verify_mod
from sane_cli.boot.entrypoint import resolve_entrypoint
from sane_cli.boot.orchestrator import boot
from sane_cli.errors import BootVerifyError

CF_LEGACY_MAIN = """\
from fastapi import FastAPI

from cf.mw import PersonaResolverMiddleware
from cf.routers import billing, jobs

app = FastAPI(title="careerforge legacy")
app.add_middleware(PersonaResolverMiddleware)
app.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
app.include_router(billing.router, prefix="/api/v1", tags=["billing"])
"""

CF_PYPROJECT = """\
[project]
name = "cf-backend"
version = "0.1.0"

[project.scripts]
cf = "cf.main:app"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["cf"]
"""


def _make_named_package_app(tmp_path, *, with_main=True, main_source=CF_LEGACY_MAIN):
    """A CF-shaped legacy app: named package ``backend/cf`` (NOT ``backend/app``)."""
    container = tmp_path / "careerforge" / "websites" / "prime"
    legacy = container / "poc"
    pkg = legacy / "backend" / "cf"
    (pkg / "routers").mkdir(parents=True)
    (pkg / "__init__.py").write_text('__version__ = "0.1.0"\n', encoding="utf-8")
    if with_main:
        (pkg / "main.py").write_text(main_source, encoding="utf-8")
    else:
        # routes registered inside a factory module; NO main.py anywhere.
        (pkg / "app_factory.py").write_text(
            "from fastapi import FastAPI\n\n\ndef create_app():\n    return FastAPI()\n",
            encoding="utf-8",
        )
    (pkg / "mw.py").write_text(
        "class PersonaResolverMiddleware:\n    def __init__(self, app):\n        self.app = app\n",
        encoding="utf-8",
    )
    (pkg / "routers" / "__init__.py").write_text("", encoding="utf-8")
    for name in ("jobs", "billing"):
        (pkg / "routers" / f"{name}.py").write_text(
            "from fastapi import APIRouter\n\nrouter = APIRouter()\n", encoding="utf-8"
        )
    (legacy / "backend" / "pyproject.toml").write_text(CF_PYPROJECT, encoding="utf-8")
    frontend = legacy / "frontend"
    frontend.mkdir(parents=True)
    (frontend / "package.json").write_text('{"name": "cf-frontend"}\n', encoding="utf-8")
    return container, legacy


def _cf_request(container, legacy):
    return interview_mod.from_options(
        app_name="careerforge",
        app_path=str(container),
        prefix="cf",
        hostname="cf.example.com",
        placement="tortu-apps",
        owner_agent="fable",
        migrate_from=str(legacy),
    )


# ---- resolve_entrypoint unit coverage (no boot) -------------------------------


def test_resolve_named_package_via_app_prefix(tmp_path):
    backend = tmp_path / "backend"
    (backend / "cf").mkdir(parents=True)
    (backend / "cf" / "main.py").write_text("app = create_sane_app()\n", encoding="utf-8")
    (backend / "pyproject.toml").write_text(
        '[tool.hatch.build.targets.wheel]\npackages = ["cf"]\n', encoding="utf-8"
    )
    ep = resolve_entrypoint(backend, app_prefix="cf")
    assert ep is not None
    assert ep.package == "cf"
    assert ep.run_command == "uvicorn cf.main:app"


def test_resolve_app_package_via_scan(tmp_path):
    # Greenfield shape: package is `app`, app_prefix ("cf") points nowhere → scan.
    backend = tmp_path / "backend"
    (backend / "app").mkdir(parents=True)
    (backend / "app" / "main.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8"
    )
    (backend / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    ep = resolve_entrypoint(backend, app_prefix="cf")
    assert ep is not None
    assert ep.package == "app"
    assert ep.source == "scan"


def test_resolve_none_when_no_main(tmp_path):
    backend = tmp_path / "backend"
    (backend / "cf").mkdir(parents=True)
    (backend / "pyproject.toml").write_text(
        '[tool.hatch.build.targets.wheel]\npackages = ["cf"]\n', encoding="utf-8"
    )
    assert resolve_entrypoint(backend, app_prefix="cf") is None


def test_resolve_none_when_scan_ambiguous(tmp_path):
    backend = tmp_path / "backend"
    for pkg in ("svc_a", "svc_b"):
        (backend / pkg).mkdir(parents=True)
        (backend / pkg / "main.py").write_text(
            "from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8"
        )
    (backend / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    assert resolve_entrypoint(backend) is None


# ---- full boot() integration --------------------------------------------------


def test_named_package_app_carries_routers(tmp_path, boot_deps):
    container, legacy = _make_named_package_app(tmp_path)
    report = boot(_cf_request(container, legacy), boot_deps)
    target = report.target

    # Shim written at the NAMED package, NOT an orphan backend/app.
    assert not (target / "backend" / "app").exists()
    shim = target / "backend" / "cf" / "main.py"
    assert shim.is_file()
    main_text = shim.read_text()
    assert "create_sane_app" in main_text
    assert "extra_routers=[_carry]" in main_text
    assert "from cf.routers import jobs" in main_text
    assert "from cf.routers import billing" in main_text
    assert (target / "backend" / "cf" / "main_legacy.py").is_file()

    m = report.migration
    assert m.entrypoint_package == "cf"
    assert m.entrypoint_located is True
    assert m.run_command == "uvicorn cf.main:app"
    assert m.carried_routers == ["jobs.router", "billing.router"]
    assert m.route_collisions == [{"path": "/api/v1", "source": "billing.router"}]

    data = json.loads((target / "docs" / "planning" / "migration-legacy.json").read_text())
    assert data["entrypoint_package"] == "cf"
    assert data["entrypoint_located"] is True
    assert data["legacy_surfaces"]["main_legacy"] == "backend/cf/main_legacy.py"
    assert data["app_middleware"] == [
        {
            "ref": "PersonaResolverMiddleware",
            "detail": "app.add_middleware(PersonaResolverMiddleware)",
        }
    ]


def test_no_entrypoint_located_fails_closed(tmp_path, boot_deps):
    container, legacy = _make_named_package_app(tmp_path, with_main=False)

    # FIX 3: boot-verify refuses the empty carry — boot() raises.
    with pytest.raises(BootVerifyError):
        boot(_cf_request(container, legacy), boot_deps)

    # FIX 2: the audit manifest is still written and the sweep fails closed on it.
    target = container / "sane"
    data = json.loads((target / "docs" / "planning" / "migration-legacy.json").read_text())
    assert data["entrypoint_located"] is False

    from sane_cli.preflight.legacy_parity import run_sweep

    report = run_sweep(data)
    kinds = {s["kind"] for s in report["surfaces"]}
    assert "entrypoint-not-located" in kinds
    assert report["greenlight"] is False


def test_boot_verify_rejects_empty_carry(tmp_path):
    # A named-package shim exists + a manifest that says nothing was located.
    backend = tmp_path / "sane" / "backend"
    (backend / "cf").mkdir(parents=True)
    (backend / "cf" / "main.py").write_text("app = create_sane_app()\n", encoding="utf-8")
    (backend / "pyproject.toml").write_text(
        '[tool.hatch.build.targets.wheel]\npackages = ["cf"]\n\n'
        "[tool.sane]\n"
        'sane_core_version = "1.0.0"\n'
        'app_prefix = "cf"\n'
        'production_hostname = "cf.example.com"\n'
        'sane_cli_version = "1.0.0"\n'
        'scaffolded_at = "2026-07-15T12:00:00+00:00"\n',
        encoding="utf-8",
    )
    planning = tmp_path / "sane" / "docs" / "planning"
    planning.mkdir(parents=True)
    (planning / "migration-legacy.json").write_text(
        json.dumps({"entrypoint_located": False, "carried_routers": []}), encoding="utf-8"
    )
    with pytest.raises(BootVerifyError):
        verify_mod.boot_verify(tmp_path / "sane")


HATCH_ONLY_PYPROJECT = '[tool.hatch.build.targets.wheel]\npackages = ["cf"]\n'

HELPER_WIRED_MAIN = """\
from fastapi import FastAPI

from cf.wiring import wire_routes

app = FastAPI(title="careerforge legacy")
wire_routes(app)
"""


def test_resolve_hatch_packages_only(tmp_path):
    # SF: no app_prefix, no [project.scripts] — resolution via hatch packages.
    b = tmp_path / "backend"
    (b / "cf").mkdir(parents=True)
    (b / "cf" / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
    (b / "pyproject.toml").write_text(HATCH_ONLY_PYPROJECT)
    ep = resolve_entrypoint(b, app_prefix=None)
    assert ep is not None
    assert ep.package == "cf"
    assert ep.source == "tool.hatch.packages"


def test_resolve_annotated_assignment_app(tmp_path):
    # SF-1: `app: FastAPI = FastAPI()` (AnnAssign) must be recognised.
    b = tmp_path / "backend"
    (b / "cf").mkdir(parents=True)
    (b / "cf" / "main.py").write_text("from fastapi import FastAPI\napp: FastAPI = FastAPI()\n")
    (b / "pyproject.toml").write_text(HATCH_ONLY_PYPROJECT)
    ep = resolve_entrypoint(b, app_prefix="cf")
    assert ep is not None and ep.package == "cf"


def test_declared_candidate_without_app_falls_through_to_scan(tmp_path):
    # SF-2: declared packages=["cf"] but cf/main.py has no app; scan finds svc.
    b = tmp_path / "backend"
    (b / "cf").mkdir(parents=True)
    (b / "cf" / "main.py").write_text("X = 1\n")
    (b / "svc").mkdir(parents=True)
    (b / "svc" / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
    (b / "pyproject.toml").write_text(HATCH_ONLY_PYPROJECT)
    ep = resolve_entrypoint(b, app_prefix=None)
    assert ep is not None and ep.package == "svc" and ep.source == "scan"


def test_helper_wired_empty_carry_is_suspicious(tmp_path, boot_deps):
    # SF-3: FastAPI located + rewired but routes wired by a helper the static pass
    # can't follow → 0 carried/direct/uncarried → empty-carry-suspicious hard GAP.
    container, legacy = _make_named_package_app(tmp_path, main_source=HELPER_WIRED_MAIN)
    report = boot(_cf_request(container, legacy), boot_deps)
    target = report.target
    assert report.migration.entrypoint_located is True
    assert report.migration.carried_routers == []

    from sane_cli.preflight.legacy_parity import Waiver, run_sweep

    data = json.loads((target / "docs" / "planning" / "migration-legacy.json").read_text())
    assert data["app_identified"] is True and data["rewired"] is True

    rep = run_sweep(data)
    kinds = {s["kind"] for s in rep["surfaces"]}
    assert "empty-carry-suspicious" in kinds
    assert rep["greenlight"] is False
    # Waiving ONLY the generic main_legacy RETAIN must not greenlight it.
    partial = run_sweep(data, waivers=[Waiver("main_legacy.py", "fable", "M9")])
    assert partial["greenlight"] is False


CF_FACTORY_MAIN = """\
from fastapi import FastAPI

from cf.mw import PersonaResolverMiddleware
from cf.factories import build_module_routers

app = FastAPI(title="careerforge legacy")
app.add_middleware(PersonaResolverMiddleware)
for _r in build_module_routers():
    app.include_router(_r, prefix="/api/v1/cf", tags=["cf"])
"""


def test_factory_router_carried_end_to_end(tmp_path, boot_deps):
    # CF's dynamic routers (factory loop + literal prefix) now carry — no more
    # dynamic-router waiver, and the empty-carry-suspicious gate does NOT trip.
    container, legacy = _make_named_package_app(tmp_path, main_source=CF_FACTORY_MAIN)
    report = boot(_cf_request(container, legacy), boot_deps)
    target = report.target

    shim = (target / "backend" / "cf" / "main.py").read_text()
    assert "from cf.factories import build_module_routers" in shim
    assert "for _r in build_module_routers():" in shim
    assert "_carry.include_router(_r, prefix='/api/v1/cf', tags=['cf'])" in shim
    assert "extra_routers=[_carry]" in shim

    m = report.migration
    assert m.carried_routers == ["for _r in build_module_routers()"]
    assert m.route_collisions == [{"path": "/api/v1/cf", "source": "build_module_routers()"}]

    data = json.loads((target / "docs" / "planning" / "migration-legacy.json").read_text())
    assert data["carried_routers"][0]["loop_over"] == "build_module_routers()"
    assert data["app_middleware"][0]["ref"] == "PersonaResolverMiddleware"

    # carried is non-empty → empty-carry-suspicious must NOT fire.
    from sane_cli.preflight.legacy_parity import run_sweep

    rep = run_sweep(data)
    kinds = {s["kind"] for s in rep["surfaces"]}
    assert "empty-carry-suspicious" not in kinds
