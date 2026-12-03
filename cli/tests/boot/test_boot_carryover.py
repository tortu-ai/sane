"""Auto-carry-over (Fable ruling ① + adversarial-review fixes) and the durable
legacy-surface manifest (A2).

A migrated app's OWN routers are discovered from ``main_legacy.py`` and re-mounted
under the substrate shim via ``extra_routers`` — importing each router's SOURCE
module (never ``main_legacy``, whose import would run the legacy app's side
effects). All include kwargs are preserved; a route that collides with a
sane-native surface is flagged; app middleware, non-carryable targets, and direct
app routes are surfaced (never silently dropped); and the full picture is
persisted to ``docs/planning/migration-legacy.json``.
"""

from __future__ import annotations

import json

from sane_cli.boot import carryover as carryover_mod
from sane_cli.boot import interview as interview_mod
from sane_cli.boot.orchestrator import boot

# Realistic legacy entry point: routers imported from their OWN source modules,
# mounted with kwargs (incl. include_in_schema), one colliding prefix (/api/v1),
# and app-level middleware.
LEGACY_MAIN_WITH_ROUTERS = """\
from fastapi import FastAPI

from app.mw import RateLimit
from app.routers import billing, jobs

app = FastAPI(title="careerforge legacy")
app.add_middleware(RateLimit)
app.include_router(jobs.router, prefix="/jobs", tags=["jobs"], include_in_schema=False)
app.include_router(billing.router, prefix="/api/v1", tags=["billing"])
"""


def _migrate_request(container, legacy):
    return interview_mod.from_options(
        app_name="careerforge",
        app_path=str(container),
        prefix="cf",
        hostname="cf.example.com",
        placement="tortu-apps",
        owner_agent="fable",
        migrate_from=str(legacy),
    )


def _make_router_app(make_legacy_app):
    container, legacy = make_legacy_app("careerforge")
    app_dir = legacy / "backend" / "app"
    (app_dir / "main.py").write_text(LEGACY_MAIN_WITH_ROUTERS, encoding="utf-8")
    (app_dir / "mw.py").write_text(
        "class RateLimit:\n    def __init__(self, app):\n        self.app = app\n", encoding="utf-8"
    )
    routers = app_dir / "routers"
    routers.mkdir(parents=True)
    (routers / "__init__.py").write_text("", encoding="utf-8")
    for name in ("jobs", "billing"):
        (routers / f"{name}.py").write_text(
            "from fastapi import APIRouter\n\nrouter = APIRouter()\n", encoding="utf-8"
        )
    return container, legacy


def test_carryover_imports_source_modules_not_main_legacy(boot_deps, make_legacy_app):
    container, legacy = _make_router_app(make_legacy_app)
    report = boot(_migrate_request(container, legacy), boot_deps)
    target = report.target

    main_text = (target / "backend" / "app" / "main.py").read_text()
    assert "create_sane_app" in main_text
    assert "extra_routers=[_carry]" in main_text
    # BLOCKER 1: never import main_legacy — import the routers' own source modules.
    assert "from . import main_legacy" not in main_text
    assert "from app.routers import jobs" in main_text
    assert "from app.routers import billing" in main_text
    # All kwargs preserved verbatim, not just prefix/tags.
    assert (
        "_carry.include_router(jobs.router, prefix='/jobs', tags=['jobs'], "
        "include_in_schema=False)" in main_text
    )
    assert "_carry.include_router(billing.router, prefix='/api/v1', tags=['billing'])" in main_text

    m = report.migration
    assert m.carried_routers == ["jobs.router", "billing.router"]
    assert m.route_collisions == [{"path": "/api/v1", "source": "billing.router"}]


def test_carryover_persists_manifest_with_gaps_and_completeness(boot_deps, make_legacy_app):
    container, legacy = _make_router_app(make_legacy_app)
    report = boot(_migrate_request(container, legacy), boot_deps)
    target = report.target

    manifest_path = target / "docs" / "planning" / "migration-legacy.json"
    assert manifest_path.is_file()
    assert report.migration.manifest_path == manifest_path

    data = json.loads(manifest_path.read_text())
    assert data["schema"] == "sane boot/migration-legacy"
    assert data["version"] == 3
    assert data["complete"] is True
    assert data["app_identified"] is True
    assert data["legacy_surfaces"]["main_legacy"] == "backend/app/main_legacy.py"

    refs = [r["ref"] for r in data["carried_routers"]]
    assert refs == ["jobs.router", "billing.router"]
    jobs_entry = data["carried_routers"][0]
    assert jobs_entry["prefix"] == "/jobs"
    assert jobs_entry["imports"] == ["from app.routers import jobs"]
    assert "include_in_schema=False" in jobs_entry["kwargs"]

    assert data["route_collisions"] == [{"path": "/api/v1", "source": "billing.router"}]
    assert data["app_middleware"] == [
        {"ref": "RateLimit", "detail": "app.add_middleware(RateLimit)"}
    ]


def test_bare_legacy_main_carries_nothing_but_still_boots(boot_deps, make_legacy_app):
    container, legacy = make_legacy_app("careerforge")
    report = boot(_migrate_request(container, legacy), boot_deps)
    target = report.target

    main_text = (target / "backend" / "app" / "main.py").read_text()
    assert "create_sane_app" in main_text
    assert "extra_routers=[_carry]" not in main_text
    assert "_carry = APIRouter()" not in main_text
    assert report.migration.carried_routers == []
    assert report.migration.route_collisions == []
    # Manifest is still complete (migration finished) and the app was identified.
    data = json.loads((target / "docs" / "planning" / "migration-legacy.json").read_text())
    assert data["complete"] is True
    assert data["app_identified"] is True


# ---- discover() unit coverage for the adversarial-review fixes -----------------


def test_non_literal_dependencies_kwarg_flags_uncarried():
    src = (
        "from fastapi import FastAPI\n"
        "from app.routers import sec\n\n"
        "app = FastAPI()\n"
        "app.include_router(sec.router, dependencies=[Depends(guard)])\n"
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert plan.uncarried[0].ref == "sec.router"
    assert "dependencies" in plan.uncarried[0].reason


def test_non_literal_prefix_flags_uncarried():
    src = (
        "from fastapi import FastAPI\n"
        "from app.routers import api\n"
        "from app.config import settings\n\n"
        "app = FastAPI()\n"
        "app.include_router(api.router, prefix=settings.API_V1_STR)\n"
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert plan.uncarried[0].ref == "api.router"
    assert "prefix" in plan.uncarried[0].reason


def test_factory_app_is_not_harvested():
    src = (
        "from fastapi import FastAPI\n"
        "from app.factory import create_app\n"
        "from app.routers import jobs\n\n"
        "app = create_app()\n"
        'app.include_router(jobs.router, prefix="/jobs")\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.app_identified is False
    assert plan.routers == []
    assert plan.uncarried[0].ref == "jobs.router"
    assert "not statically identified" in plan.uncarried[0].reason


def test_dynamic_target_and_direct_routes_flagged():
    src = (
        "from fastapi import FastAPI\n\n"
        "app = FastAPI()\n\n\n"
        '@app.get("/legacy-direct")\n'
        "def direct():\n    return {}\n\n\n"
        'app.include_router(build_router(), prefix="/dyn")\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert plan.uncarried[0].ref == "build_router()"
    assert "dynamic" in plan.uncarried[0].reason
    assert plan.direct_app_routes == ["/legacy-direct"]


def test_missing_include_prefix_is_collision_unverifiable():
    src = (
        "from fastapi import FastAPI\n"
        "from app.routers import jobs\n\n"
        "app = FastAPI()\n"
        "app.include_router(jobs.router)\n"
    )
    plan = carryover_mod.discover(src)
    assert [r.ref for r in plan.routers] == ["jobs.router"]
    assert plan.collisions == []
    assert plan.collision_unverifiable == ["jobs.router"]


def test_empty_string_prefix_is_collision_unverifiable():
    # An explicit prefix="" is path-equivalent to no prefix (NEW-2) — it must not
    # escape collision_unverifiable via the "verified" branch.
    src = (
        "from fastapi import FastAPI\n"
        "from app.routers import jobs\n\n"
        "app = FastAPI()\n"
        'app.include_router(jobs.router, prefix="")\n'
    )
    plan = carryover_mod.discover(src)
    assert [r.ref for r in plan.routers] == ["jobs.router"]
    assert plan.collisions == []
    assert plan.collision_unverifiable == ["jobs.router"]


def test_non_literal_direct_route_is_surfaced():
    # A direct @app.get(NON_LITERAL) route still exists — surface it (NEW-3),
    # do not silently drop it because the path isn't a string literal.
    src = (
        "from fastapi import FastAPI\n\n"
        "PING = '/ping'\n"
        "app = FastAPI()\n\n\n"
        "@app.get(PING)\n"
        "def ping():\n    return {}\n"
    )
    plan = carryover_mod.discover(src)
    assert plan.direct_app_routes == ["<non-literal:PING>"]


def test_annotated_assignment_app_is_identified_and_carries():
    # SF-1: `app: FastAPI = FastAPI()` (annotated) must be identified so its
    # routers are carried, not missed.
    src = (
        "from fastapi import FastAPI\n"
        "from app.routers import jobs\n\n"
        'app: FastAPI = FastAPI(title="x")\n'
        'app.include_router(jobs.router, prefix="/jobs")\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.app_identified is True
    assert [r.ref for r in plan.routers] == ["jobs.router"]
    assert plan.routers[0].imports == ["from app.routers import jobs"]


CF_FACTORY_MAIN = (
    "from fastapi import FastAPI\n\n"
    "from cf.factories import build_module_routers\n\n"
    'app = FastAPI(title="careerforge legacy")\n'
    "for _r in build_module_routers():\n"
    '    app.include_router(_r, prefix="/api/v1/cf", tags=["cf"])\n'
)


def test_factory_loop_carries_with_literal_prefix():
    # Fable-approved factory-replay: a router produced by an importable factory
    # and mounted with a LITERAL prefix is carried by replaying the loop.
    plan = carryover_mod.discover(CF_FACTORY_MAIN)
    assert len(plan.routers) == 1
    r = plan.routers[0]
    assert r.ref == "_r"
    assert r.loop_over == "build_module_routers()"
    assert r.label == "for _r in build_module_routers()"
    assert r.imports == ["from cf.factories import build_module_routers"]
    assert plan.uncarried == []
    assert [{"path": c.path, "source": c.source} for c in plan.collisions] == [
        {"path": "/api/v1/cf", "source": "build_module_routers()"}
    ]
    block = carryover_mod.render_carryover_block(plan)
    assert "from cf.factories import build_module_routers" in block
    assert "for _r in build_module_routers():" in block
    assert "    _carry.include_router(_r, prefix='/api/v1/cf', tags=['cf'])" in block


def test_factory_loop_non_literal_prefix_stays_uncarried():
    src = (
        "from fastapi import FastAPI\n"
        "from cf.factories import build_module_routers\n"
        "from cf.config import settings\n"
        "app = FastAPI()\n"
        "for _r in build_module_routers():\n"
        "    app.include_router(_r, prefix=settings.PREFIX)\n"
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "prefix" in plan.uncarried[0].reason


def test_factory_loop_not_importable_stays_uncarried():
    src = (
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "def build_local():\n    return []\n"
        "for _r in build_local():\n"
        '    app.include_router(_r, prefix="/x")\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "not resolvable to an importable source" in plan.uncarried[0].reason


# --- Factory-router carry-over: coverage Fable required for bless ---------------

FACTORY_MAIN_PLAIN = (
    "from fastapi import FastAPI\n"
    "from app.factories import build_module_routers\n\n"
    "app = FastAPI()\n"
    "for r in build_module_routers():\n"
    '    app.include_router(r, prefix="/x")\n'
)


def test_factory_loop_happy_path_shim_import_and_loop():
    # HAPPY PATH: importable factory + literal prefix → carried via loop-replay.
    plan = carryover_mod.discover(FACTORY_MAIN_PLAIN)
    assert len(plan.routers) == 1
    router = plan.routers[0]
    assert router.ref == "r"
    assert router.loop_over == "build_module_routers()"
    assert router.label == "for r in build_module_routers()"
    assert router.imports == ["from app.factories import build_module_routers"]
    assert plan.uncarried == []
    assert plan.collisions == []  # /x is not a sane-native prefix

    block = carryover_mod.render_carryover_block(plan)
    # the factory's source-module import is re-emitted (never main_legacy)
    assert "from app.factories import build_module_routers" in block
    assert "from . import main_legacy" not in block
    # the loop is replayed verbatim onto the aggregator
    assert "for r in build_module_routers():" in block
    assert "    _carry.include_router(r, prefix='/x')" in block


def test_factory_loop_non_literal_prefix_uncarried():
    # FAIL-SAFE: a runtime prefix can't keep collision detection honest.
    src = (
        "from fastapi import FastAPI\n"
        "from app.factories import build_module_routers\n"
        "from app.config import settings\n"
        "app = FastAPI()\n"
        "for r in build_module_routers():\n"
        "    app.include_router(r, prefix=settings.PREFIX)\n"
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "prefix" in plan.uncarried[0].reason


def test_factory_loop_factory_not_import_bound_uncarried():
    # FAIL-SAFE: factory defined locally (not importable) → never guess.
    src = (
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "def build_module_routers():\n    return []\n"
        "for r in build_module_routers():\n"
        '    app.include_router(r, prefix="/x")\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "not resolvable to an importable source" in plan.uncarried[0].reason


def test_factory_loop_kwargs_splat_uncarried():
    # FAIL-SAFE: a **kwargs splat can't be replayed safely.
    src = (
        "from fastapi import FastAPI\n"
        "from app.factories import build_module_routers\n"
        "EXTRA = {}\n"
        "app = FastAPI()\n"
        "for r in build_module_routers():\n"
        '    app.include_router(r, prefix="/x", **EXTRA)\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "splat" in plan.uncarried[0].reason


def test_factory_loop_non_literal_kwarg_uncarried():
    # FAIL-SAFE: dropping a non-literal kwarg (e.g. dependencies=) would
    # un-guard a route, so the whole factory carry is flagged instead.
    src = (
        "from fastapi import FastAPI\n"
        "from app.factories import build_module_routers\n"
        "app = FastAPI()\n"
        "for r in build_module_routers():\n"
        '    app.include_router(r, prefix="/x", dependencies=[Depends(guard)])\n'
    )
    plan = carryover_mod.discover(src)
    assert plan.routers == []
    assert len(plan.uncarried) == 1
    assert "dependencies" in plan.uncarried[0].reason


def test_factory_loop_collision_under_reserved_prefix():
    # COLLISION: a factory loop mounting under /api/v1 is flagged (still carried).
    src = (
        "from fastapi import FastAPI\n"
        "from app.factories import build_module_routers\n"
        "app = FastAPI()\n"
        "for r in build_module_routers():\n"
        '    app.include_router(r, prefix="/api/v1")\n'
    )
    plan = carryover_mod.discover(src)
    assert len(plan.routers) == 1
    assert plan.routers[0].loop_over == "build_module_routers()"
    assert [{"path": c.path, "source": c.source} for c in plan.collisions] == [
        {"path": "/api/v1", "source": "build_module_routers()"}
    ]
