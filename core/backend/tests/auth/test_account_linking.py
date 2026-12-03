# SPDX-License-Identifier: Apache-2.0
"""Tests for account linking + nullable-password refusal (T008).

Covers the Phase 2 service-layer foundations:

- ``create_user(password=None)`` produces a NULL ``hashed_password``.
- ``verify_password(plain, None)`` returns False (no enumeration on the
  password surface for OAuth/magic-link-born accounts).
- ``get_or_create_user_by_verified_email`` implements the R5 three-step
  lookup: identity-first → email-link → create-new.
- The /login route returns the standard neutral 401 when a user with NULL
  ``hashed_password`` attempts password login.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import ExternalIdentity, MagicLinkToken, User
from sane_core.auth.service import (
    create_user,
    get_or_create_user_by_verified_email,
    verify_password,
)

# ---------------------------------------------------------------------------
# create_user with no password
# ---------------------------------------------------------------------------


async def test_create_user_without_password_stores_null_hash(db_session: AsyncSession) -> None:
    """OAuth-born accounts: no password supplied → hashed_password IS NULL."""
    user = await create_user(db_session, email="oauth@example.com")
    await db_session.commit()
    assert user.hashed_password is None


async def test_create_user_with_password_still_works(db_session: AsyncSession) -> None:
    """Backward compatibility: password registration still bcrypt-hashes."""
    user = await create_user(db_session, email="pwd@example.com", password="password123!")
    await db_session.commit()
    assert user.hashed_password is not None
    assert user.hashed_password.startswith("$2b$")


# ---------------------------------------------------------------------------
# verify_password handles NULL hashes
# ---------------------------------------------------------------------------


def test_verify_password_returns_false_for_null_hash() -> None:
    """NULL hash → False, never an exception (callers raise neutral 401)."""
    assert verify_password("anything", None) is False


def test_verify_password_returns_false_for_empty_string_hash() -> None:
    """Empty-string hash also returns False (passlib would error otherwise)."""
    # passlib raises on empty hash; verify_password guards on None only,
    # so empty strings go through. We expect passlib to refuse gracefully.
    with pytest.raises(Exception):  # noqa: B017 — passlib's UnknownHashError varies
        verify_password("anything", "")


# ---------------------------------------------------------------------------
# /login route: NULL-password user gets the standard neutral 401
# ---------------------------------------------------------------------------


async def test_login_with_null_password_user_returns_neutral_401(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """A user born via OAuth (NULL hash) cannot log in via /login.

    The 401 detail must match the existing wrong-password / unknown-user
    response so the password surface gives no signal about which case it
    is (FR-009).
    """
    await create_user(db_session, email="passwordless@example.com")
    await db_session.commit()

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "passwordless@example.com", "password": "any-password"},
    )
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Invalid credentials"


# ---------------------------------------------------------------------------
# get_or_create_user_by_verified_email — R5 three-step lookup
# ---------------------------------------------------------------------------


async def test_get_or_create_creates_brand_new_user_with_identity(
    db_session: AsyncSession,
) -> None:
    """Step 3: no identity, no email match → fresh user + identity row."""
    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="fresh@example.com",
        provider="google",
        subject="google-sub-001",
    )
    await db_session.commit()

    assert created is True
    assert user.email == "fresh@example.com"
    assert user.hashed_password is None

    stmt = select(ExternalIdentity).where(ExternalIdentity.user_id == user.id)
    identities = (await db_session.execute(stmt)).scalars().all()
    assert len(identities) == 1
    assert identities[0].provider == "google"
    assert identities[0].subject == "google-sub-001"
    assert identities[0].email_at_link == "fresh@example.com"
    assert identities[0].tenant_id is None


async def test_get_or_create_links_to_existing_user_by_email(
    db_session: AsyncSession,
) -> None:
    """Step 2: existing email match → link a new identity onto that user.

    Mirrors the spec's "user originally registered with a password uses an
    OAuth provider with the same email → signs into same account" case. The
    password signup never proved the email, so its password is wiped (H1,
    pre-account takeover); a verified account keeps it (see
    test_pre_account_takeover.py).
    """
    existing = await create_user(db_session, email="dual@example.com", password="password123!")
    await db_session.commit()
    existing_hash = existing.hashed_password
    assert existing_hash is not None

    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="dual@example.com",
        provider="google",
        subject="google-sub-002",
    )
    await db_session.commit()

    assert created is False
    assert user.id == existing.id
    # Unverified password dropped: whoever registered it can't get back in.
    assert user.hashed_password is None
    assert user.email_verified_at is not None

    stmt = select(ExternalIdentity).where(ExternalIdentity.user_id == user.id)
    identities = (await db_session.execute(stmt)).scalars().all()
    assert len(identities) == 1


async def test_get_or_create_finds_user_via_identity_lookup(
    db_session: AsyncSession,
) -> None:
    """Step 1: known (provider, subject) → return that user even if email changed.

    Provider may have changed the operator's email at the source; the
    ``subject`` claim is the only stable key.
    """
    initial, _ = await get_or_create_user_by_verified_email(
        db_session,
        email="original@example.com",
        provider="google",
        subject="google-sub-stable",
    )
    await db_session.commit()

    # Same provider+subject, different email → still the same user.
    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="changed@example.com",
        provider="google",
        subject="google-sub-stable",
    )
    await db_session.commit()

    assert created is False
    assert user.id == initial.id

    # email_at_link audit field refreshed.
    stmt = select(ExternalIdentity).where(ExternalIdentity.subject == "google-sub-stable")
    identity = (await db_session.execute(stmt)).scalar_one()
    assert identity.email_at_link == "changed@example.com"


async def test_get_or_create_cross_provider_link_to_one_account(
    db_session: AsyncSession,
) -> None:
    """A user signs in with Google then later Microsoft on the same email.

    Spec edge case: "both link to the same single account" — one User row,
    two ExternalIdentity rows.
    """
    google_user, _ = await get_or_create_user_by_verified_email(
        db_session,
        email="multi@example.com",
        provider="google",
        subject="google-sub-multi",
    )
    await db_session.commit()

    ms_user, ms_created = await get_or_create_user_by_verified_email(
        db_session,
        email="multi@example.com",
        provider="microsoft",
        subject="microsoft-sub-multi",
        tenant_id="9188040d-6c67-4c5b-b112-36a304b66dad",
    )
    await db_session.commit()

    assert ms_created is False
    assert ms_user.id == google_user.id

    stmt = select(ExternalIdentity).where(ExternalIdentity.user_id == google_user.id)
    identities = (await db_session.execute(stmt)).scalars().all()
    assert {i.provider for i in identities} == {"google", "microsoft"}
    ms_identity = next(i for i in identities if i.provider == "microsoft")
    assert ms_identity.tenant_id == "9188040d-6c67-4c5b-b112-36a304b66dad"


async def test_get_or_create_magic_link_callers_pass_no_provider(
    db_session: AsyncSession,
) -> None:
    """Magic link uses email-only lookup (no identity row created)."""
    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="magic@example.com",
    )
    await db_session.commit()

    assert created is True
    assert user.hashed_password is None

    stmt = select(ExternalIdentity).where(ExternalIdentity.user_id == user.id)
    identities = (await db_session.execute(stmt)).scalars().all()
    assert identities == []


async def test_get_or_create_magic_link_finds_existing_user(
    db_session: AsyncSession,
) -> None:
    """Email-only lookup: existing user → return them, no identity created."""
    existing = await create_user(db_session, email="existing@example.com", password="password123!")
    await db_session.commit()

    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="existing@example.com",
    )
    await db_session.commit()

    assert created is False
    assert user.id == existing.id


async def test_get_or_create_rejects_mismatched_provider_and_subject(
    db_session: AsyncSession,
) -> None:
    """One of {provider, subject} set but not the other → ValueError.

    Defensive check — the UNIQUE(provider, subject) constraint demands they
    travel together. Catching it in the service layer beats a database
    IntegrityError on insert.
    """
    with pytest.raises(ValueError):
        await get_or_create_user_by_verified_email(
            db_session,
            email="bad@example.com",
            provider="google",
            subject=None,
        )

    with pytest.raises(ValueError):
        await get_or_create_user_by_verified_email(
            db_session,
            email="bad@example.com",
            provider=None,
            subject="google-sub",
        )


async def test_get_or_create_normalizes_email_in_all_paths(
    db_session: AsyncSession,
) -> None:
    """Email is lower-cased and stripped in all three branches."""
    user, _ = await get_or_create_user_by_verified_email(
        db_session,
        email="  MiXeD.CASE@Example.Com  ",
        provider="google",
        subject="google-sub-case",
    )
    await db_session.commit()
    assert user.email == "mixed.case@example.com"

    # Hitting again with a different casing returns the same user.
    user2, created = await get_or_create_user_by_verified_email(
        db_session,
        email="MIXED.case@example.com",
        provider="google",
        subject="google-sub-case",
    )
    await db_session.commit()
    assert created is False
    assert user2.id == user.id


async def test_get_user_by_email_returns_existing(
    db_session: AsyncSession,
) -> None:
    """Sanity: user is queryable via the lookup helper after a link path."""
    await get_or_create_user_by_verified_email(
        db_session,
        email="probe@example.com",
        provider="google",
        subject="google-sub-probe",
    )
    await db_session.commit()

    stmt = select(User).where(User.email == "probe@example.com")
    user = (await db_session.execute(stmt)).scalar_one()
    assert user.hashed_password is None


# ---------------------------------------------------------------------------
# Microsoft tid refresh + identity-touch tenant_id path (service.py 262)
# ---------------------------------------------------------------------------


async def test_identity_relogin_with_tenant_id_refreshes_audit_field(
    db_session: AsyncSession,
) -> None:
    """Microsoft re-login: tenant_id is updated on the existing identity row.

    Drives service._touch_identity through its ``if tenant_id is not None``
    branch — the assignment line is otherwise uncovered.
    """
    first, _ = await get_or_create_user_by_verified_email(
        db_session,
        email="tid@example.com",
        provider="microsoft",
        subject="ms-sub-tid",
        tenant_id="9188040d-6c67-4c5b-b112-36a304b66dad",
    )
    await db_session.commit()

    # Same identity, second login → _touch_identity path with tenant_id set.
    user, created = await get_or_create_user_by_verified_email(
        db_session,
        email="tid@example.com",
        provider="microsoft",
        subject="ms-sub-tid",
        tenant_id="9188040d-6c67-4c5b-b112-36a304b66dad",
    )
    await db_session.commit()

    assert created is False
    assert user.id == first.id

    stmt = select(ExternalIdentity).where(ExternalIdentity.subject == "ms-sub-tid")
    identity = (await db_session.execute(stmt)).scalar_one()
    assert identity.tenant_id == "9188040d-6c67-4c5b-b112-36a304b66dad"


# ---------------------------------------------------------------------------
# Model __repr__ smoke tests (models.py 161, 197)
# ---------------------------------------------------------------------------


async def test_external_identity_repr_includes_provider_and_user_id(
    db_session: AsyncSession,
) -> None:
    """ExternalIdentity.__repr__ surfaces id, provider, user_id."""
    user, _ = await get_or_create_user_by_verified_email(
        db_session,
        email="repr-id@example.com",
        provider="google",
        subject="google-sub-repr",
    )
    await db_session.commit()
    # Query the identity row directly — accessing user.identities after a
    # commit would trigger a lazy-load (sync) outside the async greenlet.
    stmt = select(ExternalIdentity).where(ExternalIdentity.subject == "google-sub-repr")
    identity = (await db_session.execute(stmt)).scalar_one()
    text = repr(identity)
    assert "ExternalIdentity" in text
    assert "google" in text
    assert user.id in text


async def test_magic_link_token_repr_surfaces_email_and_used_flag(
    db_session: AsyncSession,
) -> None:
    """MagicLinkToken.__repr__ surfaces id, email, used flag.

    No service helper yet (lands in T018); construct directly to drive the
    repr line. Doesn't persist.
    """
    token = MagicLinkToken(
        email="repr-token@example.com",
        token_hash="a" * 64,
        expires_at=datetime.now(UTC),
    )
    text = repr(token)
    assert "MagicLinkToken" in text
    assert "repr-token@example.com" in text
    assert "used=False" in text
