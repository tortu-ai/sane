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
from sane_core.auth.two_step import require_admin_two_step
from sane_core.deps import DbSession
from sane_core.dev.service import get_sane_config


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


async def require_sane_admin(user: CurrentUser, db: DbSession) -> User:
    """The caller must be a Sane super admin with two-step sign-in on.

    A non-admin gets the same 404 as a route that doesn't exist. An admin
    without two-step (while ``TWO_STEP_REQUIRED_FOR_ADMINS`` is on) gets
    ``two_step_setup_required`` (403), which tells the screens to send them
    to turn it on.
    """
    if not user.is_sane_admin:
        raise _not_found()
    await require_admin_two_step(db, user_id=user.id)
    return user


SaneAdminUser = Annotated[User, Depends(require_sane_admin)]
"""Type alias for super-admin routes: ``async def route(user: SaneAdminUser): ...``"""


async def require_dev_tools(user: CurrentUser, db: DbSession) -> User:
    """Resolve the current user and gate on admin + capability flag.

    Returns the authenticated User on success. Raises 404 on any failure
    — caller-is-not-admin and capability-disabled produce identical errors
    so the surface doesn't leak why. An admin needs two-step sign-in too
    (:func:`require_sane_admin`).
    """
    await require_sane_admin(user, db)
    config = await get_sane_config(db)
    if not config.developer_tools_enabled:
        raise _not_found()
    return user


DevToolsUser = Annotated[User, Depends(require_dev_tools)]
"""Type alias for dev routes: ``async def route(user: DevToolsUser): ...``"""
