# SPDX-License-Identifier: Apache-2.0
"""A user's own profile, soft-deleting a user, and "delete my data".

Plain async service functions over an :class:`AsyncSession`; they flush but
never commit, so the caller (a route's ``get_db``) owns the transaction.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.service import record_audit
from sane_core.auth.models import Session, User
from sane_core.tenancy.models import Invite
from sane_core.users.data import EraseResult, UserDataRegistry, erase_user_data
from sane_core.users.languages import normalize_language_tag

DISPLAY_NAME_MAX = 200


class _Unset:
    """Marker for "leave this field as it is" (``None`` means "clear it")."""

    def __repr__(self) -> str:
        return "UNSET"


UNSET = _Unset()


def clean_display_name(value: str | None) -> str | None:
    """Trim a display name; blank becomes ``None``. Raises ``ValueError`` if too long."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if len(cleaned) > DISPLAY_NAME_MAX:
        msg = f"A display name is at most {DISPLAY_NAME_MAX} characters."
        raise ValueError(msg)
    return cleaned or None


async def update_profile(
    db: AsyncSession,
    user: User,
    *,
    display_name: str | _Unset | None = UNSET,
    preferred_language: str | _Unset | None = UNSET,
) -> User:
    """Change a user's own display name and/or preferred language.

    Leave an argument out to keep its value; pass ``None`` to clear it.
    Raises ``ValueError`` (``UnsupportedLanguageError`` for the language) on
    a bad value, before anything changes.
    """
    name = display_name if isinstance(display_name, _Unset) else clean_display_name(display_name)
    if isinstance(preferred_language, _Unset) or preferred_language is None:
        language = preferred_language
    else:
        language = normalize_language_tag(preferred_language)
    changed = []
    if not isinstance(name, _Unset) and name != user.display_name:
        user.display_name = name
        changed.append("display_name")
    if not isinstance(language, _Unset) and language != user.preferred_language:
        user.preferred_language = language
        changed.append("preferred_language")
    await db.flush()
    if changed:
        await record_audit(
            db,
            action="user.profile.update",
            actor=user,
            target_kind="user",
            target_id=user.id,
            details={"fields": changed},
        )
    return user


async def soft_delete_user(db: AsyncSession, user: User, *, actor: User | None = None) -> User:
    """Soft-delete *user*: keep the row, end every way in.

    Sets ``deleted_at``, ends all of the user's sessions and revokes any open
    invite sent to their email. Memberships, connections and everything else
    pointing at the user are kept. From then on no sign-in method opens a
    session for them (see :class:`sane_core.auth.service.AccountDeletedError`)
    and they can't be invited. Calling it again changes nothing. Records a
    ``user.delete`` audit event by *actor* (``None``: Sane itself).
    """
    if user.deleted_at is not None:
        return user
    now = datetime.now(UTC)
    user.deleted_at = now
    ended = await db.execute(delete(Session).where(Session.user_id == user.id))
    open_invites = await db.execute(
        select(Invite).where(
            func.lower(Invite.email) == user.email.lower(),
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
        )
    )
    revoked = 0
    for invite in open_invites.scalars():
        invite.revoked_at = now
        revoked += 1
    await db.flush()
    await record_audit(
        db,
        action="user.delete",
        actor=actor,
        target_kind="user",
        target_id=user.id,
        details={"sessions_ended": ended.rowcount, "invites_revoked": revoked},
    )
    # The bulk delete bypasses the ORM; drop stale Session objects from the
    # user's loaded collection so the identity map matches the database.
    await db.refresh(user, attribute_names=["sessions"])
    return user


async def delete_my_data(
    db: AsyncSession, user: User, *, registry: UserDataRegistry | None = None
) -> EraseResult:
    """A user deletes their own data: every registered eraser, then the account.

    Runs each registered source's eraser for *user* (Sane's and every app's,
    see :mod:`sane_core.users.data`), then soft-deletes the account with
    :func:`soft_delete_user` (sessions end, open invites are revoked). All of
    it happens in the caller's transaction, so a failing eraser deletes
    nothing. Records ``user.data.delete`` with what each source erased and
    which sources were kept.
    """
    result = await erase_user_data(db, user, registry=registry)
    await soft_delete_user(db, user, actor=user)
    await record_audit(
        db,
        action="user.data.delete",
        actor=user,
        target_kind="user",
        target_id=user.id,
        details={"erased": result.erased, "kept": list(result.kept)},
    )
    return result
