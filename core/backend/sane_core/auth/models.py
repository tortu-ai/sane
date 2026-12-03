# SPDX-License-Identifier: Apache-2.0
"""User + Session + ExternalIdentity + MagicLinkToken ORM models.

All primary keys are UUIDs (per KICKOFF §Database). All timestamps are
timezone-aware UTC. Session tokens are stored as SHA-256 hashes — the raw
token lives only in the cookie. Magic-link tokens are also stored as
SHA-256 hashes — the raw token lives only in the emailed URL.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.database import Base, timestamp_column

if TYPE_CHECKING:
    pass


def _new_uuid() -> str:
    """Return a fresh UUID4 as a hex string.

    Stored as CHAR(36) for SQLite compatibility; PostgreSQL would use a native
    UUID column type but cross-backend portability wins here.
    """
    return str(uuid.uuid4())


class User(Base):
    """An authenticated operator of this Sane instance.

    ``hashed_password`` is nullable because OAuth- and magic-link-born
    accounts have no password at all. A user with ``hashed_password IS
    NULL`` is refused on password login with the standard neutral 401 —
    no enumeration through the password surface.
    """

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # When an identity provider or a magic link last proved this user owns
    # ``email``. NULL for a password-only signup, which never proves it. A
    # verified login that lands on an unverified row wipes its password and
    # sessions first (see ``get_or_create_user_by_verified_email``).
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Sane admin role — gates the Developer Tools capability (ADR-0008). False
    # for every user by default; set via `python -m sane_core.cli admin grant`.
    # NOTE: post-Sane-rename, this will rename to `is_sane_admin` per ADR_S0010
    # (Accepted 2026-06-17 in sane-dev/adr/). Tracked as a separate cleanup PR.
    is_sane_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.false()
    )
    # The name shown for this user in the UI. NULL means "use the email".
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # A BCP-47 tag (``en``, ``es-MX``) whose language Sane ships; NULL means
    # "no preference" (the browser's language wins). Validated in
    # :mod:`sane_core.users.languages`.
    preferred_language: Mapped[str | None] = mapped_column(String(35), nullable=True)
    # Soft delete. A deleted user can't sign in by any method or be invited,
    # and has no sessions; the row and everything pointing at it are kept.
    # Set through :func:`sane_core.users.service.soft_delete_user`.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    sessions: Mapped[list[Session]] = relationship(
        "Session",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    identities: Mapped[list[ExternalIdentity]] = relationship(
        "ExternalIdentity",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def is_deleted(self) -> bool:
        """True once the user has been soft-deleted."""
        return self.deleted_at is not None

    def __repr__(self) -> str:
        return f"<User id={self.id!r} email={self.email!r}>"


class Session(Base):
    """Server-side session record.

    The ``token_hash`` column stores SHA-256 of the raw session token. The raw
    token lives only in the httpOnly cookie; even a database leak does not
    hand session cookies to an attacker.
    """

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Minimal audit trail for security review — intentionally lightweight.
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # IPv6 fits in 45

    # The group this session is working in (apps with groups). NULL until the
    # user picks one; the firewall still checks membership on every request.
    active_tenant_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = timestamp_column()

    user: Mapped[User] = relationship("User", back_populates="sessions", lazy="selectin")

    def is_expired(self, *, now: datetime | None = None) -> bool:
        """Return True if this session has passed its expiry."""
        reference = now or datetime.now(UTC)
        # SQLite stores timezone-naive datetimes for aware inputs; coerce on read.
        expires = self.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        return reference >= expires

    def __repr__(self) -> str:
        return f"<Session id={self.id!r} user_id={self.user_id!r} expired={self.is_expired()}>"


class ExternalIdentity(Base):
    """A link between a User and an outside identity provider (Google or Microsoft).

    Keyed by ``(provider, subject)`` — provider ``sub`` is the only stable
    identifier across email changes at the provider. Email is the cross-
    method join handled at the User level; here we only record the email
    seen at link time for audit/debug, never for lookup.

    State: created once at first provider sign-in; never mutated except
    ``updated_at`` / ``email_at_link`` refresh on subsequent logins.

    Microsoft-only: ``tenant_id`` stores the ID-token ``tid`` claim so we
    can enforce :setting:`AUTH_MICROSOFT_ACCOUNT_TYPES` deterministically
    on every callback. Nullable because Google identities don't carry it.
    """

    __tablename__ = "external_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_external_identities_provider_subject"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email_at_link: Mapped[str] = mapped_column(String(255), nullable=False)
    # Microsoft-only: ID-token `tid` claim (verified consumer vs work/school).
    # Nullable so Google rows (and any future identity-only providers) leave it empty.
    tenant_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    user: Mapped[User] = relationship("User", back_populates="identities", lazy="selectin")

    def __repr__(self) -> str:
        return (
            f"<ExternalIdentity id={self.id!r} provider={self.provider!r} user_id={self.user_id!r}>"
        )


class MagicLinkToken(Base):
    """A short-lived, single-use sign-in credential tied to an email address.

    ``token_hash`` stores SHA-256 of the raw token (Constitution III: never
    JWT for local auth; tokens at rest are hashes, not raw values).
    ``used_at`` is set exactly once on consumption via an atomic UPDATE
    (see :mod:`sane_core.plugins.builtin.oauth_connect.magic_link`). Issuing a new link invalidates all
    prior unexpired links for the same email (newest wins — Slack/Notion
    pattern, FR-006).

    Not a foreign key to users: the account may not exist yet at issue
    time. The user is created on consumption if needed.
    """

    __tablename__ = "magic_link_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    def __repr__(self) -> str:
        return (
            f"<MagicLinkToken id={self.id!r} email={self.email!r} used={self.used_at is not None}>"
        )
