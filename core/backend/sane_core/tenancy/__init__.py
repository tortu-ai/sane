# SPDX-License-Identifier: Apache-2.0
"""``sane_core.tenancy`` — the multi-tenant isolation keystone (#533).

Combines two independently-proven designs into one opt-in substrate package:

  * **Model** (CareerForge) — ``tenant_id`` + ``Persona`` / ``UserActivePersona``
    + a per-row ``TenantScopedMixin``.
  * **Enforcement** — mytheon's centralized, absent-not-403 query filter for
    reads (``scope_to_tenant`` / ``scope_to_member_worlds``) PLUS CF's persona
    firewall (``TenancyMiddleware``) that 403s a foreign-tenant persona borrow.

Tenancy is OFF by default. An app opts in via
``create_sane_app(enable_tenancy=True)`` (or ``settings.tenancy_enabled``);
bare sane-core and existing distributions are unaffected, and the three tables
stay inert until enabled.
"""

from __future__ import annotations

from sane_core.tenancy.admin import (
    SwitchPersonaInput,
    build_tenancy_admin_router,
)
from sane_core.tenancy.errors import SLUG_STATUS, envelope, error_response
from sane_core.tenancy.filter import (
    member_world_ids,
    scope_to_member_worlds,
    scope_to_tenant,
)
from sane_core.tenancy.middleware import (
    DEFAULT_ACTIVE_PERSONA_HEADER,
    Principal,
    PrincipalSource,
    TenancyMiddleware,
    header_shim_principal_source,
    session_principal_source,
)
from sane_core.tenancy.models import (
    AdminActingPersona,
    Persona,
    Tenant,
    TenantScopedMixin,
    UserActivePersona,
)
from sane_core.tenancy.scope import TenantScope, TenantScopeDep, get_tenant_scope

__all__ = [
    "DEFAULT_ACTIVE_PERSONA_HEADER",
    "SLUG_STATUS",
    # models
    "AdminActingPersona",
    "Persona",
    "Principal",
    "PrincipalSource",
    # admin account-switch surface (P4)
    "SwitchPersonaInput",
    # middleware (firewall) + principal sources
    "TenancyMiddleware",
    "Tenant",
    # scope (DI accessor)
    "TenantScope",
    "TenantScopeDep",
    "TenantScopedMixin",
    "UserActivePersona",
    "build_tenancy_admin_router",
    "envelope",
    # errors
    "error_response",
    "get_tenant_scope",
    "header_shim_principal_source",
    "member_world_ids",
    "scope_to_member_worlds",
    # filter (both strategies)
    "scope_to_tenant",
    "session_principal_source",
]
