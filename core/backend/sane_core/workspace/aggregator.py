"""Analytics aggregator — pulls stats from every registered app + Tier 3 connection.

First consumer of the ``core/aggregate`` socket (feature 002): Tier 3
Connections resolve to bound ``StatsSource`` fulfillers through the socket
host; per-source failures are captured by the host's dispatch boundary.
Registered-app (Tier 1/2) stat pulls are unchanged.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

import httpx

from sane_core.connections import service as conn_service
from sane_core.connections.models import Connection
from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.aggregate import AGGREGATE, PlatformStats
from sane_core.plugins.sockets.base import FulfillerContext
from sane_core.registry.models import RegisteredApp
from sane_core.workspace.schemas import PlatformStatsPublic

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from sane_core.auth.models import User

logger = logging.getLogger(__name__)

STATS_TIMEOUT_SECONDS = 15.0


async def _stats_from_connection(
    connection: Connection, http_client: httpx.AsyncClient
) -> PlatformStatsPublic:
    label = f"{connection.provider_type.value}: {connection.name}"
    record = host.resolve_for_connection_type(AGGREGATE, connection.provider_type)
    if record is None:
        return PlatformStatsPublic(
            source=connection.provider_type.value,
            label=label,
            detail="Not a publishing platform.",
        )

    ctx = FulfillerContext(
        credentials=await conn_service.reveal_credentials_for_delegation(connection),
        http_client=http_client,
        target_id=record.binding.target_id,
    )
    outcomes = await host.dispatch_fanout(
        AGGREGATE, lambda source: source.get_stats(), contexts={record: ctx}
    )
    if not outcomes or not outcomes[0].ok:
        outcome = outcomes[0] if outcomes else None
        logger.warning(
            "aggregator.fulfiller_exception id=%s plugin=%s target=%s",
            connection.id,
            getattr(outcome, "plugin_id", None),
            getattr(outcome, "target_id", None),
        )
        error = outcome.error if outcome is not None else "no fulfiller resolved"
        return PlatformStatsPublic(
            source=connection.provider_type.value,
            label=label,
            detail=f"Adapter raised: {error}",
        )

    stats: PlatformStats = outcomes[0].result
    return PlatformStatsPublic(
        source=stats.source,
        label=label,
        views=stats.views,
        subscribers=stats.subscribers,
        engagement=stats.engagement,
        detail=stats.detail,
    )


async def _stats_from_registered_app(
    app: RegisteredApp, http_client: httpx.AsyncClient
) -> PlatformStatsPublic:
    analytics_path = app.manifest.get("sane_api", {}).get("analytics") or "/api/v1/sane/analytics"
    url = f"{app.base_url.rstrip('/')}{analytics_path}"
    label = f"{app.app_type.value}: {app.name}"
    try:
        response = await http_client.get(url)
    except httpx.HTTPError as exc:
        return PlatformStatsPublic(
            source=app.app_type.value,
            label=label,
            detail=f"Network error: {type(exc).__name__}",
        )
    if response.status_code >= 400:
        return PlatformStatsPublic(
            source=app.app_type.value,
            label=label,
            detail=f"HTTP {response.status_code}",
        )
    try:
        data = response.json()
    except ValueError:
        return PlatformStatsPublic(
            source=app.app_type.value,
            label=label,
            detail="Non-JSON response.",
        )
    if not isinstance(data, dict):
        return PlatformStatsPublic(
            source=app.app_type.value,
            label=label,
            detail="Analytics payload was not a JSON object.",
        )
    return PlatformStatsPublic(
        source=app.app_type.value,
        label=label,
        views=data.get("views"),
        subscribers=data.get("subscribers"),
        engagement=data.get("engagement"),
        detail="",
    )


async def aggregate(
    db: AsyncSession,
    *,
    owner: User,
    connections: list[Connection],
    registered_apps: list[RegisteredApp],
    http_client: httpx.AsyncClient | None = None,
) -> list[PlatformStatsPublic]:
    """Fan out stat pulls across every configured source in parallel."""
    owned = http_client is None
    client = http_client or httpx.AsyncClient(timeout=STATS_TIMEOUT_SECONDS, follow_redirects=True)
    try:
        tasks: list[asyncio.Task[PlatformStatsPublic]] = []
        for c in connections:
            tasks.append(asyncio.create_task(_stats_from_connection(c, client)))
        for app in registered_apps:
            tasks.append(asyncio.create_task(_stats_from_registered_app(app, client)))
        rows = await asyncio.gather(*tasks)
    finally:
        if owned:
            await client.aclose()

    logger.info("aggregator.fanout owner=%s sources=%d", owner.id, len(rows))
    _ = db  # kept in the signature for future DB-backed caching
    return rows
