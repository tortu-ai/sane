"""Unit tests for sane_core.connections.service."""

from __future__ import annotations

import json

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.connections import crypto, service
from sane_core.connections.models import ConnectionType, HealthStatus
from sane_core.connections.schemas import (
    ConnectionCreate,
    ConnectionUpdate,
    GithubPatCredential,
    GoogleOAuthCredential,
    LlmCredential,
)


@pytest.fixture(autouse=True)
def _master_key(monkeypatch: pytest.MonkeyPatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", key)
    get_settings.cache_clear()
    crypto.reset_cache()
    yield
    crypto.reset_cache()


async def _make_user(db_session: AsyncSession, email: str = "ops@example.com"):
    user = await create_user(db_session, email=email, password="password123!")
    await db_session.commit()
    return user


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


async def test_create_connection_encrypts_credentials(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    payload = ConnectionCreate(
        name="personal github",
        credentials=GithubPatCredential(token="ghp_example_1234567890"),
    )
    connection = await service.create_connection(db_session, owner=user, payload=payload)
    await db_session.commit()

    assert connection.provider_type == ConnectionType.GITHUB_PAT
    assert connection.name == "personal github"
    assert connection.health_status == HealthStatus.UNKNOWN

    # The ciphertext must NOT contain the raw token string.
    assert "ghp_example_1234567890" not in connection.encrypted_credentials
    # And decryption must produce the original payload JSON.
    decrypted = json.loads(crypto.decrypt(connection.encrypted_credentials))
    assert decrypted["token"] == "ghp_example_1234567890"


async def test_create_connection_trims_name_and_scope(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    payload = ConnectionCreate(
        name="  spaced  ",
        scope="  plugin-a,plugin-b  ",
        credentials=GithubPatCredential(token="ghp_abc123xyz"),
    )
    connection = await service.create_connection(db_session, owner=user, payload=payload)
    assert connection.name == "spaced"
    assert connection.scope == "plugin-a,plugin-b"


async def test_same_user_same_provider_same_name_is_rejected(
    db_session: AsyncSession,
) -> None:
    """Unique constraint on (owner, provider_type, name)."""
    user = await _make_user(db_session)
    payload = ConnectionCreate(
        name="dup",
        credentials=GithubPatCredential(token="ghp_example_1234567890"),
    )
    await service.create_connection(db_session, owner=user, payload=payload)
    await db_session.commit()

    with pytest.raises(IntegrityError):
        await service.create_connection(db_session, owner=user, payload=payload)
        await db_session.commit()


# ---------------------------------------------------------------------------
# List / get (scoped by owner)
# ---------------------------------------------------------------------------


async def test_list_returns_only_owners_connections(db_session: AsyncSession) -> None:
    alice = await _make_user(db_session, email="alice@example.com")
    bob = await _make_user(db_session, email="bob@example.com")

    await service.create_connection(
        db_session,
        owner=alice,
        payload=ConnectionCreate(
            name="alice-gh",
            credentials=GithubPatCredential(token="ghp_alice_1234567890"),
        ),
    )
    await service.create_connection(
        db_session,
        owner=bob,
        payload=ConnectionCreate(
            name="bob-gh",
            credentials=GithubPatCredential(token="ghp_bob_1234567890"),
        ),
    )
    await db_session.commit()

    alice_list = await service.list_connections(db_session, owner=alice)
    bob_list = await service.list_connections(db_session, owner=bob)
    assert len(alice_list) == 1
    assert len(bob_list) == 1
    assert alice_list[0].name == "alice-gh"
    assert bob_list[0].name == "bob-gh"


async def test_get_returns_none_when_not_owner(db_session: AsyncSession) -> None:
    alice = await _make_user(db_session, email="alice@example.com")
    bob = await _make_user(db_session, email="bob@example.com")
    c = await service.create_connection(
        db_session,
        owner=alice,
        payload=ConnectionCreate(
            name="alice-only",
            credentials=GithubPatCredential(token="ghp_alice_9876543210"),
        ),
    )
    await db_session.commit()

    # Bob should not be able to see Alice's connection, even with the id.
    result = await service.get_connection(db_session, owner=bob, connection_id=c.id)
    assert result is None


async def test_get_returns_connection_when_owner(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="mine",
            credentials=GithubPatCredential(token="ghp_mine_1234567890"),
        ),
    )
    await db_session.commit()

    result = await service.get_connection(db_session, owner=user, connection_id=c.id)
    assert result is not None
    assert result.id == c.id


async def test_get_returns_none_for_unknown_id(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    result = await service.get_connection(
        db_session, owner=user, connection_id="00000000-0000-0000-0000-000000000000"
    )
    assert result is None


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


async def test_update_scope_only(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="scope-test",
            credentials=GithubPatCredential(token="ghp_scope_1234567890"),
        ),
    )
    await db_session.commit()

    original_cipher = c.encrypted_credentials
    await service.update_connection(
        db_session,
        owner=user,
        connection=c,
        payload=ConnectionUpdate(scope="plugin-x,plugin-y"),
    )
    await db_session.commit()
    assert c.scope == "plugin-x,plugin-y"
    assert c.encrypted_credentials == original_cipher  # untouched


async def test_update_name_only(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="old",
            credentials=GithubPatCredential(token="ghp_same_1234567890"),
        ),
    )
    await db_session.commit()

    original_cipher = c.encrypted_credentials
    await service.update_connection(
        db_session,
        owner=user,
        connection=c,
        payload=ConnectionUpdate(name="new"),
    )
    await db_session.commit()
    assert c.name == "new"
    # Credential untouched
    assert c.encrypted_credentials == original_cipher


async def test_update_credentials_rotates_ciphertext_and_resets_health(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="gh",
            credentials=GithubPatCredential(token="ghp_first_1234567890"),
        ),
    )
    c.health_status = HealthStatus.OK
    await db_session.commit()

    original_cipher = c.encrypted_credentials
    await service.update_connection(
        db_session,
        owner=user,
        connection=c,
        payload=ConnectionUpdate(credentials=GithubPatCredential(token="ghp_rotated_1234567890")),
    )
    await db_session.commit()
    assert c.encrypted_credentials != original_cipher
    assert c.health_status == HealthStatus.UNKNOWN  # reset on rotate


async def test_update_rejects_provider_type_change(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="gh",
            credentials=GithubPatCredential(token="ghp_abc_1234567890"),
        ),
    )
    await db_session.commit()

    # Attempt to swap type from GITHUB_PAT → LLM_ANTHROPIC
    with pytest.raises(ValueError, match="provider_type is immutable"):
        await service.update_connection(
            db_session,
            owner=user,
            connection=c,
            payload=ConnectionUpdate(
                credentials=LlmCredential(type=ConnectionType.LLM_ANTHROPIC, api_key="sk-ant-test")
            ),
        )


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------


async def test_delete_removes_connection(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="deletable",
            credentials=GithubPatCredential(token="ghp_del_1234567890"),
        ),
    )
    await db_session.commit()
    await service.delete_connection(db_session, owner=user, connection=c)
    await db_session.commit()
    result = await service.get_connection(db_session, owner=user, connection_id=c.id)
    assert result is None


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------


async def test_test_connection_returns_ok_for_valid_ciphertext(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="google",
            credentials=GoogleOAuthCredential(
                client_id="cid-123",
                client_secret="csecret-abc",
                refresh_token="rt-xyz",
            ),
        ),
    )
    await db_session.commit()

    result = await service.test_connection(db_session, connection=c)
    assert result.ok is True
    assert c.health_status == HealthStatus.OK
    assert c.last_used_at is not None


async def test_test_connection_returns_failed_for_unreadable_ciphertext(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="corrupt",
            credentials=GithubPatCredential(token="ghp_cor_1234567890"),
        ),
    )
    c.encrypted_credentials = "garbage"
    await db_session.commit()

    result = await service.test_connection(db_session, connection=c)
    assert result.ok is False
    assert c.health_status == HealthStatus.FAILED


# ---------------------------------------------------------------------------
# reveal_credentials_for_delegation (internal-only path)
# ---------------------------------------------------------------------------


async def test_reveal_credentials_returns_decrypted_payload(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="reveal",
            credentials=GithubPatCredential(token="ghp_reveal_1234567890"),
        ),
    )
    await db_session.commit()
    payload = await service.reveal_credentials_for_delegation(c)
    assert payload["token"] == "ghp_reveal_1234567890"


# ---------------------------------------------------------------------------
# Connection __repr__ never contains credentials
# ---------------------------------------------------------------------------


async def test_connection_repr_excludes_credentials(
    db_session: AsyncSession,
) -> None:
    user = await _make_user(db_session)
    c = await service.create_connection(
        db_session,
        owner=user,
        payload=ConnectionCreate(
            name="safe",
            credentials=GithubPatCredential(token="ghp_never_logged_1234567890"),
        ),
    )
    text = repr(c)
    assert "ghp_never_logged_1234567890" not in text
    assert "encrypted_credentials" not in text.lower() or c.encrypted_credentials not in text
