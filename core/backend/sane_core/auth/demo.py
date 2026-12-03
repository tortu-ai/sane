# SPDX-License-Identifier: Apache-2.0
"""One-click "try the demo" sign-in: ``POST /api/v1/auth/demo``.

Exists only on a demo site. ``create_sane_app`` mounts this router only with
``DEMO`` on, and the route checks again on every call, so with ``DEMO`` off
the path is a plain 404 and no one can sign in as a demo user.

It opens a session for the seeded demo sign-in user (``demo@example.com``,
marked by the demo seed) and makes the demo group that session's active
group. Before the first seed it answers ``demo_not_seeded`` (503).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status

from sane_core.auth.router import _set_session_cookie
from sane_core.auth.schemas import UserPublic
from sane_core.auth.service import create_session
from sane_core.config import get_settings
from sane_core.demo.errors import DemoNotSeededError
from sane_core.demo.service import get_demo_group_id, get_demo_sign_in_user
from sane_core.deps import DbSession
from sane_core.security.ratelimit import client_ip, rate_limit
from sane_core.tenancy.groups import set_active_group

router = APIRouter()


@router.post(
    "/demo",
    response_model=UserPublic,
    summary="Sign in as the demo user (demo sites only)",
    dependencies=[Depends(rate_limit("login"))],
)
async def demo_sign_in(
    response: Response,
    request: Request,
    db: DbSession,
    user_agent: Annotated[str | None, Header()] = None,
) -> UserPublic:
    """Open a session as the demo user, with the demo group active.

    404 unless ``DEMO`` is on; ``demo_not_seeded`` (503) before the demo
    data exists. Shares the password login's rate limit.
    """
    if not get_settings().demo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    user = await get_demo_sign_in_user(db)
    if user is None:
        raise DemoNotSeededError
    db_session, raw_token = await create_session(
        db, user=user, user_agent=user_agent, ip_address=client_ip(request)
    )
    group_id = await get_demo_group_id(db, user)
    if group_id is not None:
        await set_active_group(db, db_session=db_session, user=user, tenant_id=group_id)
    _set_session_cookie(response, raw_token)
    return UserPublic.model_validate(user)
