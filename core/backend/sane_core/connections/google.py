# SPDX-License-Identifier: Apache-2.0
"""Short-lived Google access tokens from a ``google-oauth`` connection.

A ``google-oauth`` connection (made by ``/api/v1/auth/connect/google/start``
or typed in) stores a client id, a client secret and a refresh token. A Google
API call needs an access token, which lasts about an hour. An app or plugin
asks for one here and gets it without ever touching the refresh token::

    from sane_core.connections.google import google_access_token

    token = await google_access_token(db, connection)
    headers = {"Authorization": f"Bearer {token.access_token}"}

What it does:

- Trades the refresh token at Google's token endpoint and keeps the answer
  in memory (per process) until a minute before it runs out.
- Sets the connection's ``health_status``: ``ok`` when Google answers,
  ``failed`` when Google refuses the refresh token (revoked, or the person
  took the app's access away), so the screens can ask them to connect again.
- Never logs a token or a secret; errors name the failure kind only.

Which Google APIs the token reaches depends on the scopes asked for when
connecting (``OAUTH_CONNECT_GOOGLE_SCOPES``). Mail apps need a Gmail scope,
for example ``https://www.googleapis.com/auth/gmail.modify`` to read mail
and change labels.

The caller checks that the connection is one the current user or group may
use (:func:`sane_core.connections.service.get_connection` with the owner)
before calling this.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.connections.models import Connection, ConnectionType, HealthStatus
from sane_core.connections.service import reveal_credentials_for_delegation

logger = logging.getLogger(__name__)

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 — an endpoint URL
HTTP_TIMEOUT_SECONDS = 10.0
#: Ask again this many seconds before Google's token runs out.
EARLY_SECONDS = 60

# Test seam: an httpx transport (None = the network).
_transport: httpx.AsyncBaseTransport | None = None

# connection id -> (token, monotonic deadline)
_CACHE: dict[str, tuple[GoogleAccessToken, float]] = {}


class GoogleTokenError(RuntimeError):
    """No access token. ``reconnect`` is True when the person has to connect again."""

    def __init__(self, message: str, *, reconnect: bool = False) -> None:
        super().__init__(message)
        self.reconnect = reconnect


@dataclass(frozen=True)
class GoogleAccessToken:
    """An access token and when it runs out. Never log or return it to a browser."""

    access_token: str
    expires_at: datetime
    scope: str

    def __repr__(self) -> str:  # keep the token out of logs and tracebacks
        return f"GoogleAccessToken(expires_at={self.expires_at.isoformat()}, scope={self.scope!r})"


def forget_cache() -> None:
    """Drop every cached access token (tests, key rotation, a disconnect)."""
    _CACHE.clear()


async def _refresh(credentials: dict[str, Any]) -> dict[str, Any]:
    data = {
        "grant_type": "refresh_token",
        "client_id": credentials["client_id"],
        "client_secret": credentials["client_secret"],
        "refresh_token": credentials["refresh_token"],
    }
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECONDS, transport=_transport) as http:
            resp = await http.post(GOOGLE_TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        msg = f"google token endpoint unreachable: {type(exc).__name__}"
        raise GoogleTokenError(msg) from exc
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code != 200 or "access_token" not in body:
        error = str(body.get("error", f"http_{resp.status_code}"))[:50]
        # invalid_grant: the refresh token was revoked or ran out.
        raise GoogleTokenError(
            f"google refused the refresh token: {error}",
            reconnect=error in {"invalid_grant", "unauthorized_client"},
        )
    return body


async def google_access_token(db: AsyncSession, connection: Connection) -> GoogleAccessToken:
    """Return a current access token for ``connection`` (see the module notes).

    Raises :class:`GoogleTokenError`. Flushes the connection's health; the
    caller's session commits.
    """
    if connection.provider_type != ConnectionType.GOOGLE_OAUTH:
        msg = f"not a google-oauth connection: {connection.provider_type}"
        raise GoogleTokenError(msg)

    cached = _CACHE.get(connection.id)
    if cached and cached[1] > time.monotonic():
        return cached[0]

    credentials = await reveal_credentials_for_delegation(connection)
    try:
        body = await _refresh(credentials)
    except GoogleTokenError as exc:
        logger.warning(
            "connection.google_token_failed id=%s reconnect=%s", connection.id, exc.reconnect
        )
        if exc.reconnect:
            connection.health_status = HealthStatus.FAILED
            await db.flush()
        raise

    lifetime = max(int(body.get("expires_in", 3600)), EARLY_SECONDS * 2)
    token = GoogleAccessToken(
        access_token=body["access_token"],
        expires_at=datetime.fromtimestamp(time.time() + lifetime, tz=UTC),
        scope=str(body.get("scope", "")),
    )
    _CACHE[connection.id] = (token, time.monotonic() + lifetime - EARLY_SECONDS)
    connection.health_status = HealthStatus.OK
    connection.last_used_at = datetime.now(UTC)
    await db.flush()
    logger.info("connection.google_token id=%s", connection.id)
    return token
