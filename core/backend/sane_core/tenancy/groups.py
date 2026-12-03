# SPDX-License-Identifier: Apache-2.0
"""Groups: creating them, inviting people, roles and leaving.

Plain async service functions over an :class:`AsyncSession`; they flush but
never commit, so the caller (a route's ``get_db``) owns the transaction.

Rules enforced here:

* A group always has at least one approved admin: the last admin can't be
  removed or given another role.
* An invite is accepted only by a signed-in user whose email matches the
  invite's, once, before it expires. The raw token is shown once and only its
  hash is stored.
* Roles must be registered in :mod:`sane_core.access`; :func:`sync_roles`
  copies the registry into the ``roles`` table so memberships can point at it.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access.registry import ADMIN_ROLE, AccessRegistry, get_access_registry
from sane_core.auth.models import Session, User
from sane_core.tenancy.models import (
    Invite,
    Membership,
    MembershipStatus,
    Role,
    Tenant,
)

INVITE_TTL = timedelta(days=7)


class GroupError(ValueError):
    """A group action that isn't allowed. ``code`` is a stable slug for the API."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class IssuedInvite:
    invite: Invite
    raw_token: str  # put this in the link; it is not stored


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime) -> datetime:
    # SQLite hands back naive datetimes for aware inputs.
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


# -- roles ---------------------------------------------------------------------


async def sync_roles(session: AsyncSession, registry: AccessRegistry | None = None) -> None:
    """Make the ``roles`` table match the registry (adds and relabels; never deletes)."""
    registry = registry or get_access_registry()
    existing = {r.key: r for r in (await session.execute(select(Role))).scalars()}
    for spec in registry.roles:
        row = existing.get(spec.key)
        if row is None:
            session.add(Role(key=spec.key, owner=spec.owner, label_key=spec.label_key))
        elif (row.owner, row.label_key) != (spec.owner, spec.label_key):
            row.owner = spec.owner
            row.label_key = spec.label_key
    await session.flush()


def _require_role(role_key: str) -> None:
    if not get_access_registry().has_role(role_key):
        raise GroupError("unknown_role", f"Role {role_key!r} isn't registered.")


# -- groups and memberships ----------------------------------------------------


async def create_group(
    session: AsyncSession, *, owner: User, slug: str, display_name: str | None = None
) -> Tenant:
    """Create a group; *owner* becomes its first admin."""
    slug = slug.strip().lower()
    taken = await session.execute(select(Tenant.id).where(Tenant.slug == slug))
    if taken.scalar_one_or_none() is not None:
        raise GroupError("group_slug_taken", f"A group called {slug!r} already exists.")
    await sync_roles(session)
    group = Tenant(slug=slug, display_name=display_name)
    session.add(group)
    await session.flush()
    session.add(
        Membership(
            user_id=owner.id,
            tenant_id=group.id,
            role_key=ADMIN_ROLE,
            status=MembershipStatus.APPROVED,
        )
    )
    await session.flush()
    return group


async def get_membership(
    session: AsyncSession, *, user_id: str, tenant_id: str
) -> Membership | None:
    result = await session.execute(
        select(Membership).where(Membership.user_id == user_id, Membership.tenant_id == tenant_id)
    )
    return result.scalar_one_or_none()


async def approved_group_ids(session: AsyncSession, user_id: str) -> list[str]:
    result = await session.execute(
        select(Membership.tenant_id)
        .where(Membership.user_id == user_id, Membership.status == MembershipStatus.APPROVED)
        .order_by(Membership.created_at)
    )
    return list(result.scalars())


async def list_members(session: AsyncSession, tenant_id: str) -> list[Membership]:
    result = await session.execute(
        select(Membership)
        .where(Membership.tenant_id == tenant_id, Membership.status != MembershipStatus.REMOVED)
        .order_by(Membership.created_at)
    )
    return list(result.scalars())


async def _approved_admin_count(session: AsyncSession, tenant_id: str) -> int:
    result = await session.execute(
        select(func.count())
        .select_from(Membership)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.role_key == ADMIN_ROLE,
            Membership.status == MembershipStatus.APPROVED,
        )
    )
    return int(result.scalar_one())


async def _require_member(session: AsyncSession, *, user_id: str, tenant_id: str) -> Membership:
    membership = await get_membership(session, user_id=user_id, tenant_id=tenant_id)
    if membership is None or membership.status == MembershipStatus.REMOVED:
        raise GroupError("not_a_member", "That person isn't a member of this group.")
    return membership


async def _guard_last_admin(session: AsyncSession, membership: Membership) -> None:
    if (
        membership.role_key == ADMIN_ROLE
        and membership.status == MembershipStatus.APPROVED
        and await _approved_admin_count(session, membership.tenant_id) <= 1
    ):
        raise GroupError("last_admin", "A group needs at least one admin.")


async def set_member_role(
    session: AsyncSession, *, tenant_id: str, user_id: str, role_key: str
) -> Membership:
    _require_role(role_key)
    membership = await _require_member(session, user_id=user_id, tenant_id=tenant_id)
    if role_key != membership.role_key:
        await _guard_last_admin(session, membership)
        membership.role_key = role_key
        await session.flush()
    return membership


async def remove_member(session: AsyncSession, *, tenant_id: str, user_id: str) -> Membership:
    """Mark the membership removed. The row (and the person's data) is kept."""
    membership = await _require_member(session, user_id=user_id, tenant_id=tenant_id)
    await _guard_last_admin(session, membership)
    membership.status = MembershipStatus.REMOVED
    await session.flush()
    return membership


async def set_active_group(
    session: AsyncSession, *, db_session: Session, user: User, tenant_id: str | None
) -> None:
    """Point a sign-in session at a group the user belongs to (``None`` clears it)."""
    if tenant_id is not None and not user.is_sane_admin:
        membership = await get_membership(session, user_id=user.id, tenant_id=tenant_id)
        if membership is None or membership.status != MembershipStatus.APPROVED:
            raise GroupError("not_a_member", "You aren't a member of that group.")
    db_session.active_tenant_id = tenant_id
    await session.flush()


# -- invites -------------------------------------------------------------------


async def create_invite(
    session: AsyncSession,
    *,
    tenant_id: str,
    email: str,
    role_key: str,
    invited_by: User,
    ttl: timedelta = INVITE_TTL,
) -> IssuedInvite:
    """Invite *email* to the group. Any earlier open invite for that email is revoked.

    Only an admin of the group (or a Sane super admin) can invite someone as
    admin, so a member allowed to invite can't hand out more than they have.
    """
    _require_role(role_key)
    if role_key == ADMIN_ROLE and not invited_by.is_sane_admin:
        inviter = await get_membership(session, user_id=invited_by.id, tenant_id=tenant_id)
        if (
            inviter is None
            or inviter.status != MembershipStatus.APPROVED
            or inviter.role_key != ADMIN_ROLE
        ):
            raise GroupError("admin_required", "Only a group admin can invite another admin.")
    email = _normalize_email(email)
    if "@" not in email:
        raise GroupError("invalid_email", "That isn't an email address.")

    member = await session.execute(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.status == MembershipStatus.APPROVED,
            func.lower(User.email) == email,
        )
    )
    if member.scalar_one_or_none() is not None:
        raise GroupError("already_member", "That person is already a member.")
    deleted = await session.execute(
        select(User.id).where(func.lower(User.email) == email, User.deleted_at.is_not(None))
    )
    if deleted.scalar_one_or_none() is not None:
        raise GroupError("account_deleted", "That account has been deleted and can't be invited.")

    now = _now()
    open_invites = await session.execute(
        select(Invite).where(
            Invite.tenant_id == tenant_id,
            Invite.email == email,
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
        )
    )
    for old in open_invites.scalars():
        old.revoked_at = now

    raw_token = secrets.token_urlsafe(32)
    invite = Invite(
        tenant_id=tenant_id,
        email=email,
        role_key=role_key,
        token_hash=hash_invite_token(raw_token),
        expires_at=now + ttl,
        invited_by_id=invited_by.id,
    )
    session.add(invite)
    await session.flush()
    return IssuedInvite(invite=invite, raw_token=raw_token)


async def revoke_invite(session: AsyncSession, *, tenant_id: str, invite_id: str) -> Invite:
    invite = await session.get(Invite, invite_id)
    if invite is None or invite.tenant_id != tenant_id:
        raise GroupError("invite_not_found", "That invite doesn't exist.")
    if invite.accepted_at is None and invite.revoked_at is None:
        invite.revoked_at = _now()
        await session.flush()
    return invite


async def list_open_invites(session: AsyncSession, tenant_id: str) -> list[Invite]:
    result = await session.execute(
        select(Invite)
        .where(
            Invite.tenant_id == tenant_id,
            Invite.accepted_at.is_(None),
            Invite.revoked_at.is_(None),
            Invite.expires_at > _now(),
        )
        .order_by(Invite.created_at)
    )
    return list(result.scalars())


async def accept_invite(session: AsyncSession, *, raw_token: str, user: User) -> Membership:
    """Accept an invite as *user*, whose email must match the invite's.

    Every way an invite can be unusable (unknown, revoked, already used,
    expired) gives the same ``invite_invalid`` error, so the answer reveals
    nothing about invites the caller doesn't hold.
    """
    result = await session.execute(
        select(Invite).where(Invite.token_hash == hash_invite_token(raw_token))
    )
    invite = result.scalar_one_or_none()
    if (
        invite is None
        or invite.revoked_at is not None
        or invite.accepted_at is not None
        or _aware(invite.expires_at) <= _now()
    ):
        raise GroupError("invite_invalid", "This invite link isn't valid any more.")
    if _normalize_email(user.email) != invite.email:
        raise GroupError(
            "invite_email_mismatch",
            "This invite was sent to a different email address. "
            "Sign in with that address to accept it.",
        )

    membership = await get_membership(session, user_id=user.id, tenant_id=invite.tenant_id)
    if membership is None:
        membership = Membership(
            user_id=user.id,
            tenant_id=invite.tenant_id,
            role_key=invite.role_key,
            status=MembershipStatus.APPROVED,
            invited_by_id=invite.invited_by_id,
        )
        session.add(membership)
    elif membership.status != MembershipStatus.APPROVED:
        membership.role_key = invite.role_key
        membership.status = MembershipStatus.APPROVED
        membership.invited_by_id = invite.invited_by_id
    # An existing approved member keeps their current role.

    invite.accepted_at = _now()
    invite.accepted_by_id = user.id
    await session.flush()
    return membership
