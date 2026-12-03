"""Developer Tools service layer — config + audit log.

Helpers here exist so the router stays thin and the admin-toggle + audit-write
paths are easy to test in isolation.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.dev.models import DevAuditLog, SaneConfig

# Singleton primary key — enforced by CheckConstraint on the table.
_CONFIG_ID = 1


async def get_sane_config(db: AsyncSession) -> SaneConfig:
    """Fetch the singleton SaneConfig row. Creates it if absent (first-run).

    The migration seeds row id=1, so the auto-create here is a defense against
    databases restored from old dumps that predate the singleton table.
    """
    stmt = select(SaneConfig).where(SaneConfig.id == _CONFIG_ID)
    result = await db.execute(stmt)
    config = result.scalar_one_or_none()
    if config is None:
        config = SaneConfig(id=_CONFIG_ID, developer_tools_enabled=False)
        db.add(config)
        await db.flush()
    return config


async def set_developer_tools_enabled(
    db: AsyncSession, *, enabled: bool, actor: User
) -> SaneConfig:
    """Flip the developer-tools capability flag.

    When enabling, record who did it and when. When disabling, clear both.
    Idempotent — re-enabling doesn't bump the timestamp if already enabled.
    """
    config = await get_sane_config(db)
    if config.developer_tools_enabled == enabled:
        return config

    config.developer_tools_enabled = enabled
    if enabled:
        config.developer_tools_enabled_at = datetime.now(UTC)
        config.developer_tools_enabled_by_user_id = actor.id
    else:
        config.developer_tools_enabled_at = None
        config.developer_tools_enabled_by_user_id = None
    await db.flush()
    return config


async def count_audit_log_rows(db: AsyncSession) -> int:
    """Return the total number of rows in dev_audit_log."""
    result = await db.execute(select(func.count()).select_from(DevAuditLog))
    return int(result.scalar_one())


async def write_audit_log(
    db: AsyncSession,
    *,
    actor: User,
    route: str,
    method: str,
    status_code: int,
    request_params: dict | None = None,
    target: User | None = None,
    notes: str | None = None,
) -> DevAuditLog:
    """Append an audit row for a /api/v1/dev/* call.

    Callers are responsible for redacting ``request_params`` — never pass raw
    tokens, passwords, or other secrets.
    """
    row = DevAuditLog(
        actor_user_id=actor.id,
        route=route,
        method=method,
        request_params=request_params,
        status_code=status_code,
        target_user_id=target.id if target else None,
        notes=notes,
    )
    db.add(row)
    await db.flush()
    return row
