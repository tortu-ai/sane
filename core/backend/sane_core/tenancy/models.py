# SPDX-License-Identifier: Apache-2.0
"""Tenancy ORM models — the *model* layer of the tenancy keystone (#533).

Promoted from CareerForge's ``cf/cf/models.py`` (Persona / UserActivePersona /
per-row ``tenant_id`` + ``persona_id``), rebound onto ``sane_core.database.Base``
so the tables live under the shared metadata + NAMING_CONVENTION and autogenerate
cleanly alongside every other substrate table.

The column conventions (UUID PK, created/updated timestamps, provenance tag) are
sourced from the consolidated substrate mixins in ``sane_core.database``
(:class:`~sane_core.database.UUIDMixin`,
:class:`~sane_core.database.TimestampMixin`,
:class:`~sane_core.database.ProvenanceMixin`) — P6 folded the previously
hand-rolled per-model copies into one canonical definition; the emitted columns
are unchanged.

Name-collision guard (build spec D2)
------------------------------------
The ``tenant_id`` modelled here is **app-tenancy**: the group an app's rows
belong to. It is a DISTINCT concept from
``sane_core.auth.models.ExternalIdentity``'s ``tenant_id``, which stores the
Microsoft ``tid`` IdP claim. The two are never aliased.

Groups
------
A *group* is a :class:`Tenant` row. Every scoped row's ``tenant_id`` is a real
foreign key to ``tenants.id`` (it was a plain slug string before), so a row can
never point at a group that doesn't exist. People join a group through a
:class:`Membership`, which carries their :class:`Role` in that group; an
:class:`Invite` is how someone is asked to join. What a role may do is decided
in :mod:`sane_core.access`.

These tables are inert unless an app opts into tenancy
(``create_sane_app(enable_tenancy=True)`` / ``settings.tenancy_enabled``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from sane_core.database import (
    Base,
    ProvenanceMixin,
    TimestampMixin,
    UUIDMixin,
    new_uuid,
)

# Back-compat re-export: the isolation fixtures import ``_new_uuid`` from here.
_new_uuid = new_uuid


class Tenant(Base, UUIDMixin, TimestampMixin):
    """A group: the boundary an app draws around its rows.

    ``id`` (a UUID, from :class:`~sane_core.database.UUIDMixin`) is the value
    that appears as ``tenant_id`` on every scoped row, as a real foreign key.
    ``slug`` is a unique, human-readable handle for URLs and admin screens.
    """

    __tablename__ = "tenants"

    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)

    def __repr__(self) -> str:
        return f"<Tenant id={self.id!r} slug={self.slug!r}>"


class Persona(Base, ProvenanceMixin, TimestampMixin):
    """An identity a tenant operates under (promoted from CF ``Persona``).

    ``persona_id`` is the application-chosen primary key (String(100));
    ``tenant_id`` is the owning tenant slug and is UNIQUE together with
    ``persona_id`` so the same persona id can never span two tenants. The
    firewall (``TenancyMiddleware``) rejects any attempt to activate a persona
    whose ``tenant_id`` differs from the caller's tenant.
    """

    __tablename__ = "personas"
    __table_args__ = (
        UniqueConstraint("tenant_id", "persona_id", name="uq_personas_tenant_id"),
        Index("ix_personas_tenant_id", "tenant_id"),
    )

    persona_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.true()
    )

    def __repr__(self) -> str:
        return f"<Persona persona_id={self.persona_id!r} tenant_id={self.tenant_id!r}>"


class UserActivePersona(Base):
    """Which persona a user currently has active (promoted from CF).

    ``user_id`` is String(36) with no FK to substrate ``users`` — the active
    persona may be resolved for a header-shim principal that is not yet a real
    substrate user (mirrors CF's Phase-1 seam). The header configured on
    :class:`~sane_core.tenancy.middleware.TenancyMiddleware` takes precedence
    over this row when both are present.
    """

    __tablename__ = "user_active_persona"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    active_persona_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("personas.persona_id"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class AdminActingPersona(Base):
    """A sane-admin's active account-switch overlay (P4 — account-switching).

    Records, keyed by the admin's **real** ``user_id``, which persona they are
    currently *acting as*. The firewall applies this overlay only for a caller
    whose real identity ``is_sane_admin`` — the effective ``(tenant_id,
    persona_id)`` follows the acting persona while the real identity is
    preserved on ``request.state.real_*`` (so the admin banner keeps showing the
    real operator).

    Because the row is keyed on the **real** user id and the admin switch
    surface always rewrites it from the real identity, switches are
    *relative-to-real* and **never compound**: switching A->B then B->C leaves a
    single real->C overlay, not a chain. Clearing deletes the row (back to the
    real persona). Distinct from a raw ``X-Active-Persona`` header borrow, which
    the firewall still refuses across tenants — this overlay is the *sanctioned*
    switch path.
    """

    __tablename__ = "admin_acting_persona"

    real_user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    acting_persona_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("personas.persona_id"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class TenantScopedMixin:
    """Mixin contributing ``tenant_id`` + ``persona_id`` to a scoped table.

    Every application table whose rows belong to a single (tenant, persona)
    pair inherits this mixin and routes its reads through
    :func:`sane_core.tenancy.filter.scope_to_tenant`. The mixin contributes a
    composite ``(tenant_id, persona_id)`` index per concrete table (via a
    ``declared_attr`` ``__table_args__``), matching CF's per-table
    ``ix_<table>_tenant_id_persona_id`` index exactly.

    ``tenant_id`` is a real foreign key to ``sane.tenants.id``. Deleting a
    group that still owns rows is refused (``RESTRICT``): data is kept, and
    removing it is a separate, deliberate step. The key names the ``tenants``
    column itself, not a ``"tenants.id"`` string, so it resolves from an
    app's or plugin's own metadata (its own schema) as well as from Sane's.
    """

    @declared_attr
    def tenant_id(cls) -> Mapped[str]:
        # Built per class (not copied from the mixin, which would turn the
        # key back into a string that only resolves in Sane's own metadata).
        return mapped_column(
            String(36), ForeignKey(Tenant.__table__.c.id, ondelete="RESTRICT"), nullable=False
        )

    persona_id: Mapped[str] = mapped_column(String(100), nullable=False)

    @declared_attr.directive
    def __table_args__(cls) -> tuple:  # declared_attr receives the class, not an instance
        return (
            Index(
                f"ix_{cls.__tablename__}_tenant_id_persona_id",  # type: ignore[attr-defined]
                "tenant_id",
                "persona_id",
            ),
        )


# ---------------------------------------------------------------------------
# Groups: roles, memberships, invites
# ---------------------------------------------------------------------------


class MembershipStatus(StrEnum):
    """Where a person stands in a group."""

    PENDING = "pending"  # asked to join; not yet let in
    APPROVED = "approved"  # a member; the only status that grants access
    REMOVED = "removed"  # was a member; kept for the record


class Role(Base, UUIDMixin, TimestampMixin):
    """A role a member can hold in a group (``admin``, ``member``, ...).

    Rows mirror the roles registered in :mod:`sane_core.access`, so a
    membership's role is a real foreign key. ``owner`` is ``"sane"`` for Sane's
    own roles and the app's id for an app's roles (whose keys then start with
    ``"<app>."``). ``label_key`` is the UI string key for the role's name.
    """

    __tablename__ = "roles"

    key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    owner: Mapped[str] = mapped_column(String(100), nullable=False)
    label_key: Mapped[str] = mapped_column(String(200), nullable=False)

    def __repr__(self) -> str:
        return f"<Role key={self.key!r} owner={self.owner!r}>"


class Membership(Base, UUIDMixin, TimestampMixin):
    """One person in one group, with their role there.

    At most one row per (user, group): leaving and rejoining reuses the row.
    Only an ``approved`` membership grants access.
    """

    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "tenant_id", name="uq_memberships_user_id_tenant_id"),
        Index("ix_memberships_tenant_id", "tenant_id"),
    )

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    role_key: Mapped[str] = mapped_column(
        String(100), ForeignKey("roles.key", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    invited_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<Membership user_id={self.user_id!r} tenant_id={self.tenant_id!r} "
            f"role={self.role_key!r} status={self.status!r}>"
        )


class RolePermissionOverride(Base, UUIDMixin, TimestampMixin):
    """A group's change to what one role may do there.

    A role's permissions are set for the whole install in code
    (:mod:`sane_core.access`). Where the app allows it, a group can grant
    (``allowed=True``) or take away (``allowed=False``) one permission from one
    role, for that group only.
    """

    __tablename__ = "role_permission_overrides"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "role_key",
            "permission",
            name="uq_role_permission_overrides_tenant_id_role_key_permission",
        ),
    )

    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    role_key: Mapped[str] = mapped_column(
        String(100), ForeignKey("roles.key", ondelete="CASCADE"), nullable=False
    )
    permission: Mapped[str] = mapped_column(String(100), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)


class Invite(Base, UUIDMixin, TimestampMixin):
    """An invitation for an email address to join a group with a role.

    Only a SHA-256 hash of the invite token is stored; the raw token lives in
    the link sent to ``email``. An invite is used once: accepting it sets
    ``accepted_at`` / ``accepted_by_id``.
    """

    __tablename__ = "invites"
    __table_args__ = (Index("ix_invites_tenant_id_email", "tenant_id", "email"),)

    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    role_key: Mapped[str] = mapped_column(
        String(100), ForeignKey("roles.key", ondelete="RESTRICT"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    invited_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    accepted_by_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<Invite tenant_id={self.tenant_id!r} email={self.email!r}>"
