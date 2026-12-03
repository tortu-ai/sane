"""H1 regression: a password signup can't pre-claim someone else's email.

An attacker registers ``victim@example.com`` with a password before the
victim ever signs up. When the victim later signs in through a provider or a
magic link (which prove the email), they must get the account and the
attacker must be locked out: password gone, attacker sessions revoked.
"""

from __future__ import annotations

from sqlalchemy import select

from sane_core.auth.models import Session
from sane_core.auth.service import (
    create_session,
    create_user,
    get_or_create_user_by_verified_email,
    get_session_by_token,
    verify_password,
)

VICTIM = "victim@example.com"
ATTACKER_PASSWORD = "attacker-chosen-pw"


async def test_verified_login_claims_unverified_password_account(db_session) -> None:
    squatter = await create_user(db_session, email=VICTIM, password=ATTACKER_PASSWORD)
    _, attacker_token = await create_session(db_session, user=squatter)
    assert squatter.email_verified_at is None

    user, created = await get_or_create_user_by_verified_email(
        db_session, email=VICTIM, provider="google", subject="victim-sub"
    )

    assert created is False
    assert user.id == squatter.id
    assert user.email_verified_at is not None
    assert not verify_password(ATTACKER_PASSWORD, user.hashed_password)
    assert user.hashed_password is None
    assert await get_session_by_token(db_session, attacker_token) is None


async def test_magic_link_also_claims_it(db_session) -> None:
    squatter = await create_user(db_session, email=VICTIM, password=ATTACKER_PASSWORD)
    await create_session(db_session, user=squatter)

    user, _ = await get_or_create_user_by_verified_email(db_session, email=VICTIM)

    assert user.hashed_password is None
    remaining = (await db_session.execute(select(Session).where(Session.user_id == user.id))).all()
    assert remaining == []


async def test_verified_account_keeps_password_and_sessions(db_session) -> None:
    """Once verified, later provider links don't touch the password."""
    owner, _ = await get_or_create_user_by_verified_email(db_session, email=VICTIM)
    owner.hashed_password = "set-later-by-owner"
    _, token = await create_session(db_session, user=owner)

    user, _ = await get_or_create_user_by_verified_email(
        db_session, email=VICTIM, provider="google", subject="victim-sub"
    )

    assert user.hashed_password == "set-later-by-owner"
    assert await get_session_by_token(db_session, token) is not None


async def test_new_verified_account_is_marked_verified(db_session) -> None:
    user, created = await get_or_create_user_by_verified_email(db_session, email=VICTIM)
    assert created is True
    assert user.email_verified_at is not None
