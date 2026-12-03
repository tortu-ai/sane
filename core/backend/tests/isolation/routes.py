"""Find every group-scoped route in a Sane app by looking at its routes.

The isolation suite is driven from this list, not from a hand-kept one, so a
new route that touches a group gets checked (or fails the job until it is
taught how) without anyone remembering to add it.

A route is group-scoped when any of these is true:

* its path has a ``{group_id}`` or ``{tenant_id}`` parameter;
* its request body has a ``group_id`` or ``tenant_id`` field;
* it depends on the tenancy firewall's scope (``get_tenant_scope``, which
  ``TenantScopeDep`` and ``sane_core.access.require_permission`` use);
* it is guarded by ``require_group_permission`` or ``require_service_permission``.

Routes with the group in the path are probed generically
(``test_group_routes.py``). Every other kind needs an explicit probe, listed
in :data:`EXPLICIT_PROBES`; ``test_route_detector.py`` fails when one is missing.
"""

from __future__ import annotations

import re
import typing
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts
from pydantic import BaseModel

from sane_core.tenancy.scope import get_tenant_scope

GROUP_FIELDS = frozenset({"group_id", "tenant_id"})
GUARD_FACTORIES = frozenset(
    {"require_group_permission", "require_permission", "require_service_permission"}
)
_PATH_PARAM = re.compile(r"{(\w+)(?::\w+)?}")


@dataclass(frozen=True)
class GroupRoute:
    method: str
    path: str
    path_params: tuple[str, ...]
    reasons: frozenset[str]
    has_body: bool

    @property
    def id(self) -> str:
        return f"{self.method} {self.path}"

    @property
    def group_in_path(self) -> bool:
        return "path" in self.reasons

    @property
    def group_param(self) -> str:
        return next(p for p in self.path_params if p in GROUP_FIELDS)


def _tree(dependant: Dependant) -> Iterator[Dependant]:
    """The route's dependant and every sub-dependency under it."""
    yield dependant
    for dep in dependant.dependencies:
        yield from _tree(dep)


def _models(annotation: object) -> Iterator[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        yield annotation
        return
    for arg in typing.get_args(annotation):
        yield from _models(arg)


def _reasons(path: str, root: Dependant) -> tuple[frozenset[str], tuple[str, ...], bool]:
    reasons: set[str] = set()
    params = tuple(_PATH_PARAM.findall(path))
    if GROUP_FIELDS.intersection(params):
        reasons.add("path")
    has_body = False
    for dependant in _tree(root):
        for body in dependant.body_params:
            has_body = True
            for model in _models(body.field_info.annotation):
                if GROUP_FIELDS.intersection(model.model_fields):
                    reasons.add("body")
        call = dependant.call
        if call is get_tenant_scope:
            reasons.add("firewall")
        factory = getattr(call, "__qualname__", "").split(".", 1)[0]
        if factory in GUARD_FACTORIES:
            reasons.add(factory)
    return frozenset(reasons), params, has_body


def group_scoped_routes(app: FastAPI) -> list[GroupRoute]:
    """Every (method, path) of *app* that reads or changes a group's rows."""
    found: dict[str, GroupRoute] = {}
    # FastAPI keeps included routers nested; iter_route_contexts walks them and
    # gives each route its full path.
    for context in iter_route_contexts(app.routes):
        route = context.original_route
        if not isinstance(route, APIRoute):
            continue
        path = context.path or route.path
        dependant = getattr(context, "dependant", None) or route.dependant
        reasons, params, has_body = _reasons(path, dependant)
        if not reasons:
            continue
        for method in sorted((context.methods or route.methods) - {"HEAD", "OPTIONS"}):
            group_route = GroupRoute(method, path, params, reasons, has_body)
            found.setdefault(group_route.id, group_route)
    return sorted(found.values(), key=lambda r: (r.path, r.method))


# -- explicit probes ------------------------------------------------------------

#: Group-scoped routes the generic test can't drive (the group isn't in the
#: path), each with the test that probes it by hand, as ``module::test``.
EXPLICIT_PROBES: dict[str, str] = {
    "PUT /api/v1/groups/active": "test_group_selection::test_active_group_cannot_point_elsewhere",
}
