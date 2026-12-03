# SPDX-License-Identifier: Apache-2.0
"""The DI accessor for the resolved tenancy scope (build spec D5).

The firewall (``TenancyMiddleware``, CF style) resolves + validates the caller's
tenant/persona and stashes them on ``request.state``. Routes and services then
read them DI-natively (mytheon style) through :data:`TenantScopeDep`, so the
enforcement mechanism (middleware) and the read path (dependency-injected scope)
stay cleanly separated.

``TenantScope`` is the immutable value object a scoped read composes against via
:func:`sane_core.tenancy.filter.scope_to_tenant`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request


@dataclass(frozen=True)
class TenantScope:
    """The caller's resolved isolation scope for the current request.

    Attributes mirror the ``request.state`` names the firewall sets, so the two
    layers never disagree. ``is_sane_admin`` carries the substrate admin flag
    through unchanged; it does NOT widen the tenant/persona filter — admin HTTP
    surfaces (P4) decide what, if anything, to do with it.
    """

    user_id: str
    tenant_id: str
    persona_id: str
    is_sane_admin: bool = False


def get_tenant_scope(request: Request) -> TenantScope:
    """Read the firewall-resolved scope off ``request.state``.

    Depends on :class:`~sane_core.tenancy.middleware.TenancyMiddleware` having
    run first (it sets ``user_id`` / ``tenant_id`` / ``persona_id``). If the
    middleware is not mounted, or the path was exempt/non-scoped, the state
    attributes are absent — that is a wiring error (a scoped route asking for a
    scope that was never resolved), surfaced as a clear 500 rather than a
    silent cross-tenant read.
    """
    state = request.state
    try:
        return TenantScope(
            user_id=state.user_id,
            tenant_id=state.tenant_id,
            persona_id=state.persona_id,
            is_sane_admin=getattr(state, "is_sane_admin", False),
        )
    except AttributeError as exc:  # pragma: no cover - defensive wiring guard
        raise RuntimeError(
            "TenantScope requested but request.state carries no resolved scope. "
            "Mount TenancyMiddleware (create_sane_app(enable_tenancy=True)) and "
            "ensure this route is inside a scoped, non-exempt prefix."
        ) from exc


TenantScopeDep = Annotated[TenantScope, Depends(get_tenant_scope)]
"""Type alias for routes: ``async def route(scope: TenantScopeDep): ...``"""
