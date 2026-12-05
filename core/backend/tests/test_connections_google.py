"""Access tokens for connected Google accounts (sane_core.connections.google)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.connections import crypto, google, service
from sane_core.connections.models import Connection, HealthStatus
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionUpdate,
    GithubPatCredential,
    GoogleOAuthCredential,
)


@pytest.fixture(autouse=True)
def _master_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()
    google.reset_for_testing()
    yield
    crypto.reset_cache()
    google.reset_for_testing()


async def _owner(db: AsyncSession) -> User:
    found = await db.scalar(select(User).where(User.email == "mail@example.com"))
    return found or await create_user(db, email="mail@example.com", password="password123!")


class FakeGoogle:
    """Google's token endpoint: counts calls and answers what a test sets."""

    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.status = 200
        self.body: object = {
            "access_token": "ya29.first",
            "expires_in": 3599,
            "scope": "https://www.googleapis.com/auth/gmail.modify openid",
            "token_type": "Bearer",
        }
        self.fail: Exception | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == google.GOOGLE_TOKEN_URL
        form = dict(httpx.QueryParams(request.content.decode()))
        self.calls.append(form)
        if self.fail is not None:
            raise self.fail
        return httpx.Response(self.status, json=self.body)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))


async def _google_connection(db: AsyncSession) -> Connection:
    user = await _owner(db)
    connection = await service.create_connection(
        db,
        owner=user,
        payload=ConnectionCreate(
            name="Google",
            credentials=GoogleOAuthCredential(
                client_id="cid", client_secret="csecret", refresh_token="rt-1"
            ),
        ),
    )
    await db.commit()
    return connection


async def test_refreshes_with_the_stored_credential(db_session: AsyncSession) -> None:
    fake = FakeGoogle()
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        token = await google.google_access_token(db_session, connection=connection, client=client)
    assert token.token == "ya29.first"
    assert "ya29" not in repr(token)
    assert "https://www.googleapis.com/auth/gmail.modify" in token.scopes
    assert fake.calls == [
        {
            "grant_type": "refresh_token",
            "client_id": "cid",
            "client_secret": "csecret",
            "refresh_token": "rt-1",
        }
    ]
    assert connection.health_status == HealthStatus.OK
    assert connection.last_used_at is not None


async def test_hands_out_the_cached_token_until_it_expires(db_session: AsyncSession) -> None:
    fake = FakeGoogle()
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        first = await google.google_access_token(db_session, connection=connection, client=client)
        again = await google.google_access_token(db_session, connection=connection, client=client)
        assert again is first
        assert len(fake.calls) == 1
        # Within a minute of expiry it asks Google again.
        fake.body = {"access_token": "ya29.second", "expires_in": 3599}
        fingerprint, _ = google._CACHE[connection.id]
        nearly_gone = google.GoogleAccessToken(
            token=first.token,
            expires_at=datetime.now(UTC) + timedelta(seconds=30),
            scopes=first.scopes,
        )
        google._CACHE[connection.id] = (fingerprint, nearly_gone)
        fresh = await google.google_access_token(db_session, connection=connection, client=client)
    assert fresh.token == "ya29.second"
    assert len(fake.calls) == 2


async def test_one_refresh_at_a_time(db_session: AsyncSession) -> None:
    fake = FakeGoogle()
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        tokens = await asyncio.gather(
            *(
                google.google_access_token(db_session, connection=connection, client=client)
                for _ in range(3)
            )
        )
    assert {t.token for t in tokens} == {"ya29.first"}
    assert len(fake.calls) == 1


async def test_reconnecting_drops_the_cached_token(db_session: AsyncSession) -> None:
    fake = FakeGoogle()
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        await google.google_access_token(db_session, connection=connection, client=client)
        await service.update_connection(
            db_session,
            owner=await _owner(db_session),
            connection=connection,
            payload=ConnectionUpdate(
                credentials=GoogleOAuthCredential(
                    client_id="cid", client_secret="csecret", refresh_token="rt-2"
                )
            ),
        )
        await google.google_access_token(db_session, connection=connection, client=client)
    assert [c["refresh_token"] for c in fake.calls] == ["rt-1", "rt-2"]


async def test_deleting_forgets_the_token(db_session: AsyncSession) -> None:
    fake = FakeGoogle()
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        await google.google_access_token(db_session, connection=connection, client=client)
    assert connection.id in google._CACHE
    await service.delete_connection(
        db_session, owner=await _owner(db_session), connection=connection
    )
    assert connection.id not in google._CACHE


@pytest.mark.parametrize(("status", "error"), [(400, "invalid_grant"), (401, "invalid_client")])
async def test_a_refused_refresh_token_needs_a_reconnect(
    db_session: AsyncSession, status: int, error: str
) -> None:
    fake = FakeGoogle()
    fake.status = status
    fake.body = {"error": error, "error_description": "Token has been expired or revoked."}
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        with pytest.raises(google.GoogleReconnectNeededError) as raised:
            await google.google_access_token(db_session, connection=connection, client=client)
    assert raised.value.slug == "connection_reconnect_needed"
    assert connection.health_status == HealthStatus.FAILED


@pytest.mark.parametrize(
    "breakage",
    [
        lambda fake: setattr(fake, "fail", httpx.ConnectTimeout("slow")),
        lambda fake: setattr(fake, "status", 503),
        lambda fake: setattr(fake, "body", {"token_type": "Bearer"}),
        lambda fake: setattr(fake, "body", ["not", "an", "object"]),
    ],
)
async def test_google_down_is_degraded_not_failed(
    db_session: AsyncSession, breakage: Callable[[FakeGoogle], None]
) -> None:
    fake = FakeGoogle()
    breakage(fake)
    connection = await _google_connection(db_session)
    async with fake.client() as client:
        with pytest.raises(google.GoogleTokenUnavailableError):
            await google.google_access_token(db_session, connection=connection, client=client)
    assert connection.health_status == HealthStatus.DEGRADED
    assert connection.id not in google._CACHE


async def test_only_google_connections(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="gh@example.com", password="password123!")
    connection = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="gh", credentials=GithubPatCredential(token="ghp_1234567890")
        ),
    )
    with pytest.raises(google.NotAGoogleConnectionError):
        await google.google_access_token(db_session, connection=connection)


async def test_unreadable_credential_needs_a_reconnect(db_session: AsyncSession) -> None:
    connection = await _google_connection(db_session)
    connection.encrypted_credentials = "garbage"
    with pytest.raises(google.GoogleReconnectNeededError):
        await google.google_access_token(db_session, connection=connection)
    assert connection.health_status == HealthStatus.FAILED


async def test_the_test_button_refreshes(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGoogle()
    real = google.refresh_access_token

    async def through_fake(credentials, *, client=None, now=None):
        async with fake.client() as own:
            return await real(credentials, client=own, now=now)

    monkeypatch.setattr(google, "refresh_access_token", through_fake)
    connection = await _google_connection(db_session)
    result = await service.test_connection(db_session, connection=connection)
    assert result.ok is True
    assert "gmail.modify" in result.detail
    assert connection.health_status == HealthStatus.OK

    fake.status = 400
    fake.body = {"error": "invalid_grant"}
    result = await service.test_connection(db_session, connection=connection)
    assert result.ok is False
    assert "Connect the account again" in result.detail
    assert connection.health_status == HealthStatus.FAILED
