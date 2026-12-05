"""Google access tokens from a google-oauth connection (sane_core.connections.google)."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.connections import crypto, google, service
from sane_core.connections.models import ConnectionType, HealthStatus
from sane_core.connections.schemas import (
    ConnectionCreate,
    CredentialPayload,
    GithubPatCredential,
    GoogleOAuthCredential,
    ImapCredential,
)


@pytest.fixture(autouse=True)
def _master_key(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()
    google.forget_cache()
    yield
    crypto.reset_cache()
    google.forget_cache()
    google._transport = None


def _google_answers(status: int, body: dict, seen: list[dict] | None = None) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == google.GOOGLE_TOKEN_URL
        if seen is not None:
            seen.append(dict(httpx.QueryParams(request.content.decode())))
        return httpx.Response(status, json=body)

    google._transport = httpx.MockTransport(handler)


async def _connection(db: AsyncSession, credentials=None):
    user = await create_user(db, email="mail@example.com", password="password123!")
    payload = ConnectionCreate(
        name="gmail",
        credentials=credentials
        or GoogleOAuthCredential(client_id="cid", client_secret="csecret", refresh_token="rt-1"),
    )
    connection = await service.create_connection(db, owner=user, payload=payload)
    await db.commit()
    return connection


async def test_trades_the_refresh_token_and_caches(db_session: AsyncSession) -> None:
    connection = await _connection(db_session)
    seen: list[dict] = []
    _google_answers(
        200, {"access_token": "at-1", "expires_in": 3599, "scope": "gmail.modify"}, seen
    )

    token = await google.google_access_token(db_session, connection)
    assert token.access_token == "at-1"
    assert token.scope == "gmail.modify"
    assert "at-1" not in repr(token)
    assert seen == [
        {
            "grant_type": "refresh_token",
            "client_id": "cid",
            "client_secret": "csecret",
            "refresh_token": "rt-1",
        }
    ]
    assert connection.health_status == HealthStatus.OK

    again = await google.google_access_token(db_session, connection)
    assert again is token
    assert len(seen) == 1, "the second call used the cached token"


async def test_revoked_refresh_token_marks_the_connection_failed(
    db_session: AsyncSession,
) -> None:
    connection = await _connection(db_session)
    _google_answers(400, {"error": "invalid_grant"})
    with pytest.raises(google.GoogleTokenError) as caught:
        await google.google_access_token(db_session, connection)
    assert caught.value.reconnect is True
    assert "rt-1" not in str(caught.value)
    assert connection.health_status == HealthStatus.FAILED


async def test_network_trouble_is_not_a_reconnect(db_session: AsyncSession) -> None:
    connection = await _connection(db_session)

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    google._transport = httpx.MockTransport(down)
    with pytest.raises(google.GoogleTokenError) as caught:
        await google.google_access_token(db_session, connection)
    assert caught.value.reconnect is False
    assert connection.health_status == HealthStatus.UNKNOWN


async def test_only_google_connections(db_session: AsyncSession) -> None:
    connection = await _connection(db_session, GithubPatCredential(token="ghp_example_1234567890"))
    with pytest.raises(google.GoogleTokenError):
        await google.google_access_token(db_session, connection)


def test_imap_credential_shape() -> None:
    adapter = TypeAdapter(CredentialPayload)
    cred = adapter.validate_python(
        {"type": "imap", "host": "imap.example.com", "username": "me", "password": "app-pw"}
    )
    assert isinstance(cred, ImapCredential)
    assert (cred.port, cred.security) == (993, "tls")
    assert cred.type == ConnectionType.IMAP
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "imap", "host": "x", "username": "me", "password": ""})
