# SPDX-License-Identifier: Apache-2.0
"""The plugin's one permission, ``costs.read``, and the service-key check for it."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header
from sane_core.access import AccessRegistry, get_access_registry
from sane_core.deps import DbSession
from sane_core.service_keys import (
    ServiceKeyForbiddenError,
    ServiceKeyOwnerKind,
    ServicePrincipal,
    require_service_permission,
)

PLUGIN_ID = "costs"
COSTS_READ = "costs.read"


def register_costs_permission(registry: AccessRegistry | None = None) -> None:
    """Register ``costs.read`` (owned by ``costs``). Safe to call more than once."""
    (registry or get_access_registry()).add_permission(COSTS_READ, owner=PLUGIN_ID)


# require_service_permission refuses a permission that isn't registered yet.
register_costs_permission()
_service_key = require_service_permission(COSTS_READ)


async def require_costs_reader(
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> ServicePrincipal:
    """Allow an app-owned service key that carries ``costs.read``; refuse anything else.

    Signed-in browser sessions are not accepted: the key comes only in
    ``Authorization: Bearer sane_...``. A group's key is refused even with
    ``costs.read``, because the costs are the app's, not one group's.
    """
    # Register again in case the app replaced the access registry after load.
    register_costs_permission()
    principal = await _service_key(db=db, authorization=authorization, group=None)
    if principal.owner_kind is not ServiceKeyOwnerKind.APP:
        msg = "The app's costs are read with an app-owned service key, not a group's."
        raise ServiceKeyForbiddenError(msg)
    return principal


CostsReader = Annotated[ServicePrincipal, Depends(require_costs_reader)]
