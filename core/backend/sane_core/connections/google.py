# SPDX-License-Identifier: Apache-2.0
"""Access tokens for connected Google accounts.

A ``google-oauth`` connection stores a refresh token with the client that
minted it (oauth-connect's "Connect Google" flow writes it). Code that calls
a Google API on the owner's behalf asks for a short-lived access token::

    from sane_core.connections.google import google_access_token

    token = await google_access_token(db, connection=connection)
    headers = {"Authorization": f"Bearer {token.token}"}

What it does:

* **Refresh grant**: it trades the refresh token for an access token at
  Google's token endpoint, server to server. The access token never touches
  the database and never goes out over Sane's API.
* **Cached until it expires**: each process keeps the token in memory and
  hands it out again until a minute before Google's expiry, so a busy plugin
  doesn't hit the token endpoint on every call. Reconnecting the account
  (new credentials) or deleting the connection drops the cached token. One
  refresh at a time per connection.
* **Connection health**: a refresh that works sets ``health_status`` to
  ``ok`` and stamps ``last_used_at``. Google refusing the refresh token
  (``invalid_grant``: revoked, expired or the password changed) sets
  ``failed`` and raises :class:`GoogleReconnectNeededError`, which tells the
  owner to connect the account again. Google or the network failing sets
  ``degraded`` and raises :class:`GoogleTokenUnavailableError`; try later.
  The caller commits.

The Connections page's "Test" button runs the same refresh for a Google
connection, so it now says whether the account still works.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.connections import crypto
from sane_core.connections.models import Connection, ConnectionType, HealthStatus
from sane_core.errors import SaneError

logger = logging.getLogger(__name__)

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 — endpoint URL, not a secret
#: Hand out a cached token only while it has at least this long left.
EARLY_REFRESH = timedelta(seconds=60)
#: How long to wait for Google's token endpoint.
TOKEN_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class GoogleAccessToken:
    """A short-lived Google access token. Its ``repr`` hides the token."""

    token: str = field(repr=False)
    expires_at: datetime
    #: The scopes Google granted, from the token response.
    scopes: frozenset[str]

    def fresh(self, *, now: datetime | None = None) -> bool:
        """True while the token has more than :data:`EARLY_REFRESH` left."""
        return (now or datetime.now(UTC)) < self.expires_at - EARLY_REFRESH


class NotAGoogleConnectionError(SaneError):
    """The connection isn't a ``google-oauth`` one."""

    slug = "connection_wrong_type"
    status = 409


class GoogleReconnectNeededError(SaneError):
    """Google refused the stored refresh token; the owner must connect again."""

    slug = "connection_reconnect_needed"
    status = 409


class GoogleTokenUnavailableError(SaneError):
    """Google or the network failed; the stored credential may still be fine."""

    slug = "connection_unavailable"
    status = 503


class _Refused(Exception):
    """Google answered ``invalid_grant`` (or another client error)."""


class _Unavailable(Exception):
    """No usable answer from Google."""


# connection id -> (fingerprint of the stored ciphertext, token)
_CACHE: dict[str, tuple[str, GoogleAccessToken]] = {}
_LOCKS: dict[str, asyncio.Lock] = {}


def _fingerprint(connection: Connection) -> str:
    """Changes whenever the stored credential changes (reconnect, key rotation)."""
    return hashlib.sha256(connection.encrypted_credentials.encode("utf-8")).hexdigest()


async def refresh_access_token(
    credentials: dict[str, Any],
    *,
    client: httpx.AsyncClient | None = None,
    now: datetime | None = None,
) -> GoogleAccessToken:
    """Trade a ``google-oauth`` credential's refresh token for an access token.

    Raises :class:`_Refused` when Google says no and :class:`_Unavailable`
    when it can't be asked. *client* is a test seam.
    """
    data = {
        "grant_type": "refresh_token",
        "client_id": credentials.get("client_id", ""),
        "client_secret": credentials.get("client_secret", ""),
        "refresh_token": credentials.get("refresh_token", ""),
    }
    own = client is None
    http = client or httpx.AsyncClient(timeout=TOKEN_TIMEOUT_SECONDS)
    try:
        response = await http.post(GOOGLE_TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        raise _Unavailable(type(exc).__name__) from exc
    finally:
        if own:
            await http.aclose()
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if 400 <= response.status_code < 500:
        # Google answers 400 invalid_grant for a revoked or expired refresh
        # token, and 401 invalid_client for a client that's gone.
        raise _Refused(str(body.get("error") or response.status_code))
    if response.status_code != 200:
        raise _Unavailable(f"http {response.status_code}")
    token = body.get("access_token")
    expires_in = body.get("expires_in")
    if not isinstance(token, str) or not token or not isinstance(expires_in, int | float):
        raise _Unavailable("malformed token response")
    scope = body.get("scope")
    return GoogleAccessToken(
        token=token,
        expires_at=(now or datetime.now(UTC)) + timedelta(seconds=float(expires_in)),
        scopes=frozenset(scope.split()) if isinstance(scope, str) else frozenset(),
    )


async def _record(db: AsyncSession, connection: Connection, health: HealthStatus) -> None:
    connection.health_status = health
    if health is HealthStatus.OK:
        connection.last_used_at = datetime.now(UTC)
    await db.flush()


async def google_access_token(
    db: AsyncSession,
    *,
    connection: Connection,
    client: httpx.AsyncClient | None = None,
) -> GoogleAccessToken:
    """An access token for a ``google-oauth`` connection, cached until it expires.

    The caller has already checked the connection belongs to whoever asks
    (``connections.service.get_connection`` with its owner). Updates the
    connection's health on a refresh and flushes; the caller commits.
    """
    if connection.provider_type != ConnectionType.GOOGLE_OAUTH:
        msg = f"Connection {connection.name!r} isn't a Google account."
        raise NotAGoogleConnectionError(msg)
    fingerprint = _fingerprint(connection)
    cached = _CACHE.get(connection.id)
    if cached and cached[0] == fingerprint and cached[1].fresh():
        return cached[1]
    lock = _LOCKS.setdefault(connection.id, asyncio.Lock())
    async with lock:
        cached = _CACHE.get(connection.id)
        if cached and cached[0] == fingerprint and cached[1].fresh():
            return cached[1]
        from sane_core.connections.service import _deserialize_credentials  # noqa: PLC0415 — cycle

        try:
            credentials = _deserialize_credentials(
                crypto.decrypt(connection.encrypted_credentials, connection.key_version)
            )
        except Exception as exc:
            logger.warning("google.token.undecryptable id=%s", connection.id)
            await _record(db, connection, HealthStatus.FAILED)
            msg = "The stored Google credential can't be read. Connect the account again."
            raise GoogleReconnectNeededError(msg) from exc
        try:
            token = await refresh_access_token(credentials, client=client)
        except _Refused as exc:
            logger.warning("google.token.refused id=%s error=%s", connection.id, exc)
            _CACHE.pop(connection.id, None)
            await _record(db, connection, HealthStatus.FAILED)
            msg = f"Google no longer accepts {connection.name!r}. Connect the account again."
            raise GoogleReconnectNeededError(msg, hint="Connect the Google account again.") from exc
        except _Unavailable as exc:
            logger.warning("google.token.unavailable id=%s reason=%s", connection.id, exc)
            await _record(db, connection, HealthStatus.DEGRADED)
            msg = "Couldn't reach Google for an access token. Try again shortly."
            raise GoogleTokenUnavailableError(msg) from exc
        _CACHE[connection.id] = (fingerprint, token)
        await _record(db, connection, HealthStatus.OK)
        logger.info("google.token.refreshed id=%s", connection.id)
        return token


def forget_access_token(connection_id: str) -> None:
    """Drop a connection's cached token (it was deleted)."""
    _CACHE.pop(connection_id, None)
    _LOCKS.pop(connection_id, None)


async def check_google_credentials(credentials: dict[str, Any]) -> tuple[bool, str]:
    """The Connections page's "Test" for a Google account: one refresh."""
    try:
        token = await refresh_access_token(credentials)
    except _Refused:
        return False, "Google refused the stored sign-in. Connect the account again."
    except _Unavailable:
        return False, "Couldn't reach Google. Try again shortly."
    granted = ", ".join(sorted(token.scopes)) or "none listed"
    return True, f"Google issued an access token. Granted scopes: {granted}."


def reset_for_testing() -> None:
    """Forget every cached token."""
    _CACHE.clear()
    _LOCKS.clear()
