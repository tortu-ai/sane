# SPDX-License-Identifier: Apache-2.0
"""The ONE query-layer tenancy filter — the *enforcement* layer (build spec D3).

Two sibling strategies live here; an app picks ONE choke-point and routes every
scoped read through it. Both share the same invariant, promoted from mytheon's
security spine: **unauthorized rows are ABSENT, not 403'd.** A read for another
tenant/persona/world narrows to zero rows and returns normally. 403 is reserved
for the persona *firewall* (``TenancyMiddleware``), which fires before any read
when a caller tries to *borrow* a foreign-tenant persona — a distinct event from
simply not being able to see a row.

Strategy A — ``scope_to_tenant`` (CF model, the substrate default)
    Equality on ``(tenant_id, persona_id)``. Use with tables built on
    :class:`~sane_core.tenancy.models.TenantScopedMixin`. Soft-deleted rows
    (:class:`~sane_core.database.SoftDeleteMixin`) are left out by default.

Strategy B — ``scope_to_member_worlds`` / ``member_world_ids`` (mytheon model)
    Membership/ownership union subquery. Ported from mytheon
    ``kernel/authz/filter.py``; the *composition* is byte-for-byte identical.
    Because the substrate ships no ``World``/``WorldMembership`` model, the two
    model classes are injected (keyword-only) — mytheon adopts this shared
    choke-point by binding them once (e.g. ``functools.partial``) with zero
    behavior change.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import CompoundSelect, Select, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from sane_core.database import exclude_deleted

if TYPE_CHECKING:
    from sane_core.tenancy.scope import TenantScope


# ---------------------------------------------------------------------------
# Strategy A — tenant + persona equality (CF model; substrate default)
# ---------------------------------------------------------------------------


def scope_to_tenant(
    stmt: Select[Any],
    model: type,
    scope: TenantScope,
    *,
    include_deleted: bool = False,
) -> Select[Any]:
    """Compose a ``(tenant_id, persona_id)`` equality filter onto ``stmt``.

    ``model`` is the scoped ORM class (it must expose ``tenant_id`` and
    ``persona_id`` columns — i.e. inherit
    :class:`~sane_core.tenancy.models.TenantScopedMixin`). A caller querying a
    tenant/persona other than its own gets ZERO rows back — never a 403, per the
    absent-not-403 invariant. This is the one place a scoped read expresses its
    tenancy; hand-rolling ``tenant_id ==`` elsewhere defeats the choke-point.

    A table that follows the soft-delete rule
    (:class:`~sane_core.database.SoftDeleteMixin`) has its deleted rows left
    out too, so no screen can forget to. Pass ``include_deleted=True`` for the
    rare read that needs them (an undo screen, an export).
    """
    stmt = stmt.where(
        model.tenant_id == scope.tenant_id,
        model.persona_id == scope.persona_id,
    )
    if include_deleted:
        return stmt
    return exclude_deleted(stmt, model)


# ---------------------------------------------------------------------------
# Strategy B — world membership union (mytheon model), generalized
# ---------------------------------------------------------------------------


def member_world_ids(
    account_id: str,
    *,
    world_model: type,
    membership_model: type,
) -> CompoundSelect[tuple[str]]:
    """A subquery of every world id ``account_id`` may currently read.

    Verbatim port of mytheon ``kernel/authz/filter.py:member_world_ids`` — the
    union of (a) worlds where the account has an active (non-removed) membership
    row of ANY role, and (b) worlds the account owns directly. The only change
    from mytheon is that ``world_model`` / ``membership_model`` are injected
    (the substrate ships neither), so the union logic itself is unchanged.

    Assumes the mytheon membership convention on the injected models:
    ``membership_model.world_id`` / ``.account_id`` / ``.removed_at`` and
    ``world_model.id`` / ``.owner_account_id`` / ``.deleted_at``. Soft-deleted
    worlds are excluded from (b) but not (a) — a removed membership already
    excludes via ``removed_at``.
    """
    active_membership = select(membership_model.world_id).where(
        membership_model.account_id == account_id,
        membership_model.removed_at.is_(None),
    )
    owned = select(world_model.id).where(
        world_model.owner_account_id == account_id,
        world_model.deleted_at.is_(None),
    )
    return union(active_membership, owned)


def scope_to_member_worlds(
    stmt: Select[Any],
    world_id_column: InstrumentedAttribute[str] | InstrumentedAttribute[str | None],
    account_id: str,
    *,
    world_model: type,
    membership_model: type,
) -> Select[Any]:
    """Compose a membership tenancy filter onto ``stmt`` (mytheon strategy).

    Only rows whose ``world_id_column`` is in a world ``account_id`` may read
    survive. A non-member querying any surface (list, search, relation
    traversal, direct fetch, export) gets zero rows back — never a 403, the same
    absent-not-403 invariant as :func:`scope_to_tenant`. The composition is
    byte-for-byte mytheon's; ``world_model`` / ``membership_model`` are threaded
    through to :func:`member_world_ids`.
    """
    return stmt.where(
        world_id_column.in_(
            member_world_ids(
                account_id,
                world_model=world_model,
                membership_model=membership_model,
            )
        )
    )


async def is_member(
    session: AsyncSession,
    *,
    world_id: str,
    account_id: str,
    world_model: type,
    membership_model: type,
) -> bool:
    """True if ``account_id`` currently has read access to ``world_id``.

    Verbatim port of mytheon's ``is_member`` (active membership OR ownership) —
    a convenience wrapper around :func:`member_world_ids` for single-world
    membership checks (e.g. mutation-path guards), with the two model classes
    injected the same way as the ``scope_*`` helpers above.
    """
    stmt = (
        select(world_model.id)
        .where(world_model.id == world_id)
        .where(
            world_model.id.in_(
                member_world_ids(
                    account_id,
                    world_model=world_model,
                    membership_model=membership_model,
                )
            )
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None
