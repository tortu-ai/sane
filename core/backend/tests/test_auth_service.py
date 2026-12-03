"""Unit tests for sane_core.auth.service — hashing, tokens, session CRUD."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import Session
from sane_core.auth.service import (
    create_session,
    create_user,
    delete_session_by_token,
    generate_session_token,
    get_session_by_token,
    get_user_by_email,
    hash_password,
    hash_session_token,
    verify_password,
)

# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


@pytest.mark.asvs("V11.4.1")
def test_hash_password_produces_argon2id_output() -> None:
    hashed = hash_password("test-password-123")
    assert hashed.startswith("$argon2id$")


def test_hash_password_produces_different_hash_each_time() -> None:
    """Argon2 adds per-call salt; same input → different hash."""
    hashed_a = hash_password("same-password")
    hashed_b = hash_password("same-password")
    assert hashed_a != hashed_b


def test_verify_password_accepts_correct_password() -> None:
    hashed = hash_password("correct-password")
    assert verify_password("correct-password", hashed) is True


def test_verify_password_rejects_wrong_password() -> None:
    hashed = hash_password("correct-password")
    assert verify_password("wrong-password", hashed) is False


# ---------------------------------------------------------------------------
# Session tokens
# ---------------------------------------------------------------------------


@pytest.mark.asvs("V7.2.3")
def test_generate_session_token_is_64_hex_chars() -> None:
    token = generate_session_token()
    assert len(token) == 64
    assert re.fullmatch(r"[0-9a-f]{64}", token)


@pytest.mark.asvs("V7.2.3")
def test_generate_session_token_is_unique() -> None:
    tokens = {generate_session_token() for _ in range(100)}
    assert len(tokens) == 100  # no collisions in a small sample


@pytest.mark.asvs("V11.4.1")
def test_hash_session_token_matches_sha256() -> None:
    raw = "abc123" * 12
    expected = hashlib.sha256(raw.encode()).hexdigest()
    assert hash_session_token(raw) == expected


# ---------------------------------------------------------------------------
# User lookup / creation
# ---------------------------------------------------------------------------


async def test_get_user_by_email_returns_none_when_missing(db_session: AsyncSession) -> None:
    result = await get_user_by_email(db_session, "nobody@example.com")
    assert result is None


async def test_get_user_by_email_is_case_insensitive(db_session: AsyncSession) -> None:
    await create_user(db_session, email="Case@Example.Com", password="password123!")
    await db_session.commit()

    lower = await get_user_by_email(db_session, "case@example.com")
    upper = await get_user_by_email(db_session, "CASE@EXAMPLE.COM")
    spaced = await get_user_by_email(db_session, "  case@example.com  ")
    assert lower is not None
    assert upper is not None
    assert spaced is not None
    assert lower.id == upper.id == spaced.id


async def test_create_user_hashes_password(db_session: AsyncSession) -> None:
    plaintext = "strong-password-12345"
    user = await create_user(db_session, email="test@example.com", password=plaintext)
    await db_session.commit()
    assert user.hashed_password != plaintext
    assert verify_password(plaintext, user.hashed_password) is True


# ---------------------------------------------------------------------------
# Session CRUD
# ---------------------------------------------------------------------------


async def test_create_session_returns_session_and_raw_token(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="s@example.com", password="password123!")
    await db_session.commit()

    session, raw_token = await create_session(db_session, user=user)
    await db_session.commit()

    assert len(raw_token) == 64
    assert session.token_hash == hash_session_token(raw_token)
    assert session.user_id == user.id
    # 24h default expiry ≈ now + 24h
    delta = session.expires_at - datetime.now(UTC)
    assert timedelta(hours=23, minutes=55) < delta < timedelta(hours=24, minutes=5)


async def test_create_session_with_metadata(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="meta@example.com", password="password123!")
    await db_session.commit()

    session, _token = await create_session(
        db_session,
        user=user,
        user_agent="Mozilla/5.0 (test)",
        ip_address="127.0.0.1",
    )
    await db_session.commit()

    assert session.user_agent == "Mozilla/5.0 (test)"
    assert session.ip_address == "127.0.0.1"


async def test_get_session_by_token_returns_active(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="active@example.com", password="password123!")
    await db_session.commit()
    _session, raw_token = await create_session(db_session, user=user)
    await db_session.commit()

    found = await get_session_by_token(db_session, raw_token)
    assert found is not None
    assert found.user_id == user.id


async def test_get_session_by_token_returns_none_for_unknown(db_session: AsyncSession) -> None:
    assert await get_session_by_token(db_session, "unknown-token-value") is None


async def test_get_session_by_token_returns_none_when_expired(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="expired@example.com", password="password123!")
    await db_session.commit()
    session, raw_token = await create_session(db_session, user=user)
    session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()

    assert await get_session_by_token(db_session, raw_token) is None


async def test_delete_session_by_token_removes_session(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="del@example.com", password="password123!")
    await db_session.commit()
    _session, raw_token = await create_session(db_session, user=user)
    await db_session.commit()

    deleted = await delete_session_by_token(db_session, raw_token)
    assert deleted is True
    assert await get_session_by_token(db_session, raw_token) is None


async def test_delete_session_by_token_is_idempotent(db_session: AsyncSession) -> None:
    deleted = await delete_session_by_token(db_session, "no-such-token")
    assert deleted is False


# ---------------------------------------------------------------------------
# Session.is_expired edge cases
# ---------------------------------------------------------------------------


async def test_session_is_expired_false_when_future(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="future@example.com", password="password123!")
    await db_session.commit()
    session, _ = await create_session(db_session, user=user)
    assert session.is_expired() is False


async def test_session_is_expired_accepts_reference_now(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="ref@example.com", password="password123!")
    await db_session.commit()
    session, _ = await create_session(db_session, user=user)
    future = datetime.now(UTC) + timedelta(days=365)
    assert session.is_expired(now=future) is True


def test_session_is_expired_reads_naive_expires_at_as_utc() -> None:
    """A tz-naive expires_at (set in Python, not read back) is read as UTC."""
    expired = Session(user_id="u", token_hash="h", expires_at=datetime(2020, 1, 1))
    assert expired.is_expired() is True
    later = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1)
    assert Session(user_id="u", token_hash="h", expires_at=later).is_expired() is False


# ---------------------------------------------------------------------------
# __repr__ methods — sanity-check smoke tests
# ---------------------------------------------------------------------------


async def test_user_repr_includes_identity_fields(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="repr@example.com", password="password123!")
    await db_session.commit()
    text = repr(user)
    assert "User" in text
    assert user.id in text
    assert "repr@example.com" in text


async def test_session_repr_includes_user_id_and_expired_flag(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="sessrepr@example.com", password="password123!")
    await db_session.commit()
    session, _ = await create_session(db_session, user=user)
    await db_session.commit()
    text = repr(session)
    assert "Session" in text
    assert user.id in text
    assert "expired=False" in text


# SSO stub test was superseded in Phase 2 Commit 3 — real JWT tests live in
# tests/test_auth_sso.py.
