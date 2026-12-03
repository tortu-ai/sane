"""Publisher — fan-out engine, first consumer of the ``core/publish`` socket.

Given a Post + list of destinations (Connection ids and/or RegisteredApp
ids), dispatches in parallel via ``asyncio.gather``. Each destination's
outcome is recorded in a PublicationAttempt row so the operator's
dashboard can surface per-destination success/failure.

Tier 3 destinations (Connections) resolve through the socket host: the
destination Connection's type maps to the bound ``core/publish`` binding
via its target's ``connection_types`` (research R6); credentials are
decrypted via the Connections service and handed to the fulfiller in a
``FulfillerContext``. Tier 1/2 destinations (RegisteredApps) POST to the
satellite's ``/api/v1/sane/content`` endpoint (unchanged).

Failures on one destination never block the others — the socket host's
dispatch boundary captures per-fulfiller failures, and satellite calls
keep their per-destination try/except.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import httpx

from sane_core.connections import service as conn_service
from sane_core.connections.models import Connection
from sane_core.content.models import Post
from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.base import FulfillerContext
from sane_core.plugins.sockets.publish import PUBLISH, PublishPayload, PublishResult
from sane_core.registry.models import RegisteredApp
from sane_core.render import sanitize_html
from sane_core.workspace.models import PublicationAttempt, PublicationStatus

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from sane_core.auth.models import User

logger = logging.getLogger(__name__)

PUBLISH_TIMEOUT_SECONDS = 15.0


def _content_from_post(post: Post) -> PublishPayload:
    """Translate a Post ORM row into the ``core/publish`` payload shape.

    This is the sole translator from a stored Post into the fan-out payload,
    so it is the choke point where the render gate sanitizes ``body_html``
    before it leaves the substrate for any publish target (audit F1 — the
    off-box egress twin of the content-response sink).
    """
    return PublishPayload(
        id=post.id,
        slug=post.slug,
        title=post.title,
        summary=post.summary,
        body_markdown=post.body_markdown,
        body_html=sanitize_html(post.body_html),
        tags=[t.name for t in post.tags],
    )


async def _publish_to_connection(
    connection: Connection,
    content: PublishPayload,
    http_client: httpx.AsyncClient,
) -> PublicationAttempt:
    """Push to one Tier 3 Connection through the ``core/publish`` socket."""
    record = host.resolve_for_connection_type(PUBLISH, connection.provider_type)
    if record is None:
        # No bound target declares this connection type (e.g., github-pat).
        # Operator mistake; record as SKIPPED so the UI can surface it.
        return PublicationAttempt(
            post_id=content.id,
            connection_id=connection.id,
            status=PublicationStatus.SKIPPED,
            detail=(
                f"Connection type {connection.provider_type.value!r} is not a publishing platform."
            ),
        )

    ctx = FulfillerContext(
        credentials=await conn_service.reveal_credentials_for_delegation(connection),
        http_client=http_client,
        target_id=record.binding.target_id,
    )
    outcomes = await host.dispatch_fanout(
        PUBLISH, lambda target: target.publish(content), contexts={record: ctx}
    )
    if not outcomes:
        return PublicationAttempt(
            post_id=content.id,
            connection_id=connection.id,
            status=PublicationStatus.FAILED,
            detail="No socket fulfiller resolved for this destination.",
        )

    outcome = outcomes[0]
    if not outcome.ok:
        logger.warning(
            "publisher.fulfiller_exception id=%s type=%s plugin=%s target=%s",
            connection.id,
            connection.provider_type.value,
            outcome.plugin_id,
            outcome.target_id,
        )
        return PublicationAttempt(
            post_id=content.id,
            connection_id=connection.id,
            status=PublicationStatus.FAILED,
            detail=f"Adapter raised: {outcome.error}"[:1000],
        )

    result: PublishResult = outcome.result
    status = PublicationStatus.SUCCEEDED if result.ok else PublicationStatus.FAILED
    return PublicationAttempt(
        post_id=content.id,
        connection_id=connection.id,
        status=status,
        external_id=result.external_id,
        external_url=result.external_url,
        detail=result.detail[:1000],
    )


async def _publish_to_registered_app(
    app: RegisteredApp,
    content: PublishPayload,
    http_client: httpx.AsyncClient,
) -> PublicationAttempt:
    """Push to one Tier 1 / Tier 2 app via its Sane App Contract endpoint."""
    content_path = app.manifest.get("sane_api", {}).get("content") or "/api/v1/sane/content"
    url = f"{app.base_url.rstrip('/')}{content_path}"

    payload = {
        "slug": content.slug,
        "title": content.title,
        "summary": content.summary,
        "body_markdown": content.body_markdown,
        "body_html": content.body_html,
        "status": "published",
        "tags": content.tags,
    }

    try:
        response = await http_client.post(url, json=payload)
    except httpx.HTTPError as exc:
        return PublicationAttempt(
            post_id=content.id,
            registered_app_id=app.id,
            status=PublicationStatus.FAILED,
            detail=f"Network error: {type(exc).__name__}",
        )

    if response.status_code >= 400:
        return PublicationAttempt(
            post_id=content.id,
            registered_app_id=app.id,
            status=PublicationStatus.FAILED,
            detail=f"HTTP {response.status_code}",
        )

    try:
        data = response.json()
    except ValueError:
        return PublicationAttempt(
            post_id=content.id,
            registered_app_id=app.id,
            status=PublicationStatus.SUCCEEDED,
            detail=f"HTTP {response.status_code} (non-JSON response)",
        )

    return PublicationAttempt(
        post_id=content.id,
        registered_app_id=app.id,
        status=PublicationStatus.SUCCEEDED,
        external_id=data.get("id") if isinstance(data, dict) else None,
        external_url=f"{app.base_url.rstrip('/')}/posts/{content.slug}",
        detail="Published to satellite.",
    )


async def publish(
    db: AsyncSession,
    *,
    owner: User,
    post: Post,
    connections: list[Connection],
    registered_apps: list[RegisteredApp],
    http_client: httpx.AsyncClient | None = None,
) -> list[PublicationAttempt]:
    """Fan out a post to all destinations in parallel.

    ``connections`` and ``registered_apps`` must already be resolved +
    owner-checked by the caller (router). The publisher just dispatches
    and records outcomes.
    """
    content = _content_from_post(post)
    owned_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=PUBLISH_TIMEOUT_SECONDS, follow_redirects=True
    )

    try:
        tasks: list[asyncio.Task[PublicationAttempt]] = []
        for connection in connections:
            tasks.append(asyncio.create_task(_publish_to_connection(connection, content, client)))
        for app in registered_apps:
            tasks.append(asyncio.create_task(_publish_to_registered_app(app, content, client)))

        attempts: list[PublicationAttempt] = await asyncio.gather(*tasks)
    finally:
        if owned_client:
            await client.aclose()

    now = datetime.now(UTC)
    for attempt in attempts:
        attempt.attempted_at = now
        db.add(attempt)
    await db.flush()
    logger.info(
        "publisher.fanout post=%s owner=%s destinations=%d",
        post.id,
        owner.id,
        len(attempts),
    )
    return attempts
