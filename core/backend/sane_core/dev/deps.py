"""Developer Tools dependency — gates /api/v1/dev/* routes.

Returns 404 (not 403) when either the capability is disabled or the caller
is not a Sane admin. Disabled routes are indistinguishable from routes that
don't exist. See ADR-0008 §3.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status

from sane_core.auth.deps import CurrentUser
from sane_core.auth.models import User
from sane_core.deps import DbSession
from sane_core.dev.service import get_sane_config


async def require_dev_tools(user: CurrentUser, db: DbSession) -> User:
    """Resolve the current user and gate on admin + capability flag.

    Returns the authenticated User on success. Raises 404 on any failure
    — caller-is-not-admin and capability-disabled produce identical errors
    so the surface doesn't leak why.
    """
    not_found = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    if not user.is_sane_admin:
        raise not_found
    config = await get_sane_config(db)
    if not config.developer_tools_enabled:
        raise not_found
    return user


DevToolsUser = Annotated[User, Depends(require_dev_tools)]
"""Type alias for dev routes: ``async def route(user: DevToolsUser): ...``"""
