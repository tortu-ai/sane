"""Workspace router — /api/v1/workspace/*."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.deps import CurrentUser
from sane_core.auth.models import User
from sane_core.connections import crypto
from sane_core.connections.models import Connection, OwnerKind
from sane_core.content import service as content_service
from sane_core.deps import DbSession
from sane_core.registry.models import RegisteredApp
from sane_core.workspace import aggregator, publisher
from sane_core.workspace.schemas import (
    AnalyticsResponse,
    PublicationAttemptPublic,
    PublishRequest,
    PublishResponse,
)

router = APIRouter()


@router.post(
    "/publish",
    response_model=PublishResponse,
    summary="Publish a post to one or more destinations",
)
async def publish_post(
    payload: PublishRequest, user: CurrentUser, db: DbSession
) -> PublishResponse:
    """Fan out the post to every destination in parallel and return the results.

    Destinations may be a mix of Tier 1/2 RegisteredApps and Tier 3
    Connections. Each destination's outcome is recorded in its own
    PublicationAttempt row so the operator can see which succeeded
    and which didn't.
    """
    if not crypto.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Connections Hub is not configured — cannot resolve credentials.",
        )

    post = await content_service.get_post(db, owner=user, post_id=payload.post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    connection_ids: list[str] = []
    registered_app_ids: list[str] = []
    for dest in payload.destinations:
        if bool(dest.connection_id) == bool(dest.registered_app_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Each destination must set exactly one of connection_id or registered_app_id."
                ),
            )
        if dest.connection_id:
            connection_ids.append(dest.connection_id)
        else:
            # dest.registered_app_id is non-empty here by the above check
            assert dest.registered_app_id is not None
            registered_app_ids.append(dest.registered_app_id)

    connections: list[Connection] = []
    if connection_ids:
        stmt = select(Connection).where(
            Connection.owner_kind == OwnerKind.USER,
            Connection.owner_id == user.id,
            Connection.id.in_(connection_ids),
        )
        result = await db.execute(stmt)
        connections = list(result.scalars().all())
        if len(connections) != len(set(connection_ids)):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more connection_ids not found.",
            )

    registered_apps: list[RegisteredApp] = []
    if registered_app_ids:
        stmt = select(RegisteredApp).where(
            RegisteredApp.owner_id == user.id,
            RegisteredApp.id.in_(registered_app_ids),
        )
        result = await db.execute(stmt)
        registered_apps = list(result.scalars().all())
        if len(registered_apps) != len(set(registered_app_ids)):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more registered_app_ids not found.",
            )

    attempts = await publisher.publish(
        db,
        owner=user,
        post=post,
        connections=connections,
        registered_apps=registered_apps,
    )
    return PublishResponse(
        post_id=post.id,
        attempts=[PublicationAttemptPublic.model_validate(a) for a in attempts],
    )


async def _load_owner_resources(
    db: AsyncSession, user: User
) -> tuple[list[Connection], list[RegisteredApp]]:
    conn_result = await db.execute(
        select(Connection).where(
            Connection.owner_kind == OwnerKind.USER, Connection.owner_id == user.id
        )
    )
    app_result = await db.execute(select(RegisteredApp).where(RegisteredApp.owner_id == user.id))
    return list(conn_result.scalars().all()), list(app_result.scalars().all())


@router.get(
    "/analytics",
    response_model=AnalyticsResponse,
    summary="Aggregate stats from all connected apps + Tier 3 platforms",
)
async def get_analytics(user: CurrentUser, db: DbSession) -> AnalyticsResponse:
    """Return one PlatformStats row per source."""
    if not crypto.is_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Connections Hub is not configured — cannot resolve credentials.",
        )
    connections, apps = await _load_owner_resources(db, user)
    rows = await aggregator.aggregate(db, owner=user, connections=connections, registered_apps=apps)
    return AnalyticsResponse(rows=rows)
