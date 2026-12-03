"""Developer Tools routes — /api/v1/dev/*. See ADR-0008.

All routes beyond /config are gated by ``require_dev_tools`` (admin + capability
flag both required). /config itself requires only admin, so the Settings UI
can render the toggle regardless of whether the capability is currently on.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request, status

from sane_core.auth.deps import CurrentUser
from sane_core.auth.service import create_session
from sane_core.deps import DbSession
from sane_core.dev.deps import DevToolsUser
from sane_core.dev.schemas import (
    AutomationTokenResponse,
    DevConfigResponse,
    DevConfigToggleRequest,
)
from sane_core.dev.service import (
    count_audit_log_rows,
    get_sane_config,
    set_developer_tools_enabled,
    write_audit_log,
)
from sane_core.security.ratelimit import client_ip

router = APIRouter()

# How long an automation token stays valid. Intentionally short so a leaked
# token has a small blast radius.
_AUTOMATION_TOKEN_TTL_HOURS = 1


def _not_found() -> HTTPException:
    """404 used when the caller is not an admin. Same shape as disabled routes."""
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


# ---------------------------------------------------------------------------
# Config — admin-only, but NOT capability-gated. Admins need to see the toggle
# even when dev tools are disabled so they can enable them.
# ---------------------------------------------------------------------------


@router.get(
    "/config",
    response_model=DevConfigResponse,
    summary="Current dev-tools capability state (admin-only)",
)
async def get_config(user: CurrentUser, db: DbSession) -> DevConfigResponse:
    if not user.is_sane_admin:
        raise _not_found()
    config = await get_sane_config(db)
    rows = await count_audit_log_rows(db)
    enabled_by_email = config.enabled_by.email if config.enabled_by is not None else None
    return DevConfigResponse(
        developer_tools_enabled=config.developer_tools_enabled,
        developer_tools_enabled_at=config.developer_tools_enabled_at,
        developer_tools_enabled_by_email=enabled_by_email,
        audit_log_rows=rows,
    )


@router.put(
    "/config",
    response_model=DevConfigResponse,
    summary="Flip the dev-tools capability flag (admin-only)",
)
async def toggle_config(
    payload: DevConfigToggleRequest,
    user: CurrentUser,
    db: DbSession,
) -> DevConfigResponse:
    if not user.is_sane_admin:
        raise _not_found()
    config = await set_developer_tools_enabled(
        db, enabled=payload.developer_tools_enabled, actor=user
    )
    # Audit the flip regardless of capability state — this is a privileged
    # action worth recording whether the toggle was turning on or off.
    await write_audit_log(
        db,
        actor=user,
        route="/api/v1/dev/config",
        method="PUT",
        status_code=200,
        request_params={"developer_tools_enabled": payload.developer_tools_enabled},
    )
    rows = await count_audit_log_rows(db)
    enabled_by_email = config.enabled_by.email if config.enabled_by is not None else None
    return DevConfigResponse(
        developer_tools_enabled=config.developer_tools_enabled,
        developer_tools_enabled_at=config.developer_tools_enabled_at,
        developer_tools_enabled_by_email=enabled_by_email,
        audit_log_rows=rows,
    )


# ---------------------------------------------------------------------------
# Automation token — capability-gated. Equivalent to the interim
# /api/v1/auth/automation-token endpoint it replaces (see ADR-0008 §6).
# ---------------------------------------------------------------------------


@router.post(
    "/automation-token",
    response_model=AutomationTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Mint a short-lived session token (admin + capability required)",
)
async def create_automation_token(
    user: DevToolsUser,
    request: Request,
    db: DbSession,
    user_agent: Annotated[str | None, Header()] = None,
) -> AutomationTokenResponse:
    session, raw_token = await create_session(
        db,
        user=user,
        user_agent=f"automation:{user_agent or 'unknown'}",
        ip_address=client_ip(request),
        ttl_hours=_AUTOMATION_TOKEN_TTL_HOURS,
    )
    await write_audit_log(
        db,
        actor=user,
        route="/api/v1/dev/automation-token",
        method="POST",
        status_code=201,
        request_params={"ttl_hours": _AUTOMATION_TOKEN_TTL_HOURS},
        notes=f"session_id={session.id}",
    )
    return AutomationTokenResponse(token=raw_token, expires_at=session.expires_at)
