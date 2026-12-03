"""The route detector finds every group-scoped route, and each one has a probe."""

from __future__ import annotations

import importlib

from fastapi import APIRouter, Depends, FastAPI
from pydantic import BaseModel

from sane_core.access.deps import require_permission
from sane_core.main import create_app
from sane_core.service_keys import require_service_permission
from sane_core.tenancy import TenantScopeDep

from .routes import EXPLICIT_PROBES, group_scoped_routes

#: Sane's group routes as of this suite. More may appear; none may vanish
#: from detection without this test noticing.
KNOWN = {
    "PUT /api/v1/groups/active",
    "GET /api/v1/groups/{group_id}",
    "PATCH /api/v1/groups/{group_id}",
    "GET /api/v1/groups/{group_id}/members",
    "PATCH /api/v1/groups/{group_id}/members/{user_id}",
    "DELETE /api/v1/groups/{group_id}/members/{user_id}",
    "GET /api/v1/groups/{group_id}/join-requests",
    "POST /api/v1/groups/{group_id}/join-requests/{user_id}/approve",
    "POST /api/v1/groups/{group_id}/join-requests/{user_id}/decline",
    "GET /api/v1/groups/{group_id}/invites",
    "POST /api/v1/groups/{group_id}/invites",
    "DELETE /api/v1/groups/{group_id}/invites/{invite_id}",
}


def test_sanes_group_routes_are_detected() -> None:
    found = {r.id for r in group_scoped_routes(create_app())}
    assert found >= KNOWN, sorted(KNOWN - found)


def test_every_group_route_has_a_probe() -> None:
    """A group route the generic probe can't drive must have a hand-written one."""
    missing = [
        f"{r.id} ({', '.join(sorted(r.reasons))})"
        for r in group_scoped_routes(create_app())
        if not r.group_in_path and r.id not in EXPLICIT_PROBES
    ]
    assert not missing, (
        "These routes reach a group but have no isolation probe. Add a test in "
        "tests/isolation/ and list it in routes.EXPLICIT_PROBES: " + "; ".join(missing)
    )


def test_listed_probes_exist() -> None:
    for route_id, ref in EXPLICIT_PROBES.items():
        module, name = ref.split("::")
        test = getattr(importlib.import_module(f"tests.isolation.{module}"), name, None)
        assert callable(test), f"{route_id}: {ref} doesn't exist"


class Pick(BaseModel):
    tenant_id: str


def test_detector_sees_each_kind_of_group_route() -> None:
    router = APIRouter()

    @router.get("/by-path/{tenant_id}")
    async def by_path(tenant_id: str) -> None: ...

    @router.post("/by-body")
    async def by_body(body: Pick | None = None) -> None: ...

    @router.get("/by-scope")
    async def by_scope(scope: TenantScopeDep) -> None: ...

    @router.get("/by-permission", dependencies=[Depends(require_permission("group.view"))])
    async def by_permission() -> None: ...

    @router.get("/by-key", dependencies=[Depends(require_service_permission("group.view"))])
    async def by_key() -> None: ...

    @router.get("/unrelated/{thing_id}")
    async def unrelated(thing_id: str) -> None: ...

    app = FastAPI()
    app.include_router(router, prefix="/x")
    found = {r.id: r.reasons for r in group_scoped_routes(app)}
    assert found == {
        "GET /x/by-path/{tenant_id}": {"path"},
        "POST /x/by-body": {"body"},
        "GET /x/by-scope": {"firewall"},
        "GET /x/by-permission": {"firewall", "require_permission"},
        "GET /x/by-key": {"require_service_permission"},
    }
