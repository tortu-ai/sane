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
The ``tenant_id`` modelled here is **app-tenancy** — a plain, indexed string key
(a tenant *slug*), the isolation boundary an application draws around its own
rows. It is a DISTINCT concept from ``sane_core.auth.models.ExternalIdentity``'s
``tenant_id``, which stores the Microsoft ``tid`` IdP claim. The two are never
aliased. App-tenancy ``tenant_id`` is intentionally **NOT** a hard FK to the
optional :class:`Tenant` table (it stays a plain string, matching CF exactly),
so adopting tenancy never forces an FK migration on an app's existing rows.

These tables are inert unless an app opts into tenancy
(``create_sane_app(enable_tenancy=True)`` / ``settings.tenancy_enabled``).
"""

from __future__ import annotations

from datetime import UTC, datetime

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
    """OPTIONAL first-class tenant record (build spec D2).

    Apps that want a real tenant registry (display name, provisioning
    timestamps, uniqueness on a human ``slug``) can use this table. It is NOT
    required: scoped rows carry ``tenant_id`` as a plain string (the slug), so
    tenancy works with or without a populated ``tenants`` table. ``id`` is the
    surrogate UUID key (from :class:`~sane_core.database.UUIDMixin`); ``slug``
    is the value that appears as ``tenant_id`` on scoped rows.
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
    tenant_id: Mapped[str] = mapped_column(String(100), nullable=False)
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

    ``tenant_id`` is a plain indexed String key (the tenant slug), NOT an FK —
    see the module docstring.
    """

    tenant_id: Mapped[str] = mapped_column(String(100), nullable=False)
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
