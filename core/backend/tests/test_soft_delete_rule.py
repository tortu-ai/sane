"""The one soft-delete rule: ``SoftDeleteMixin`` and the reads that leave deleted rows out."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import String, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.auth.models import User
from sane_core.database import (
    Base,
    SoftDeleteMixin,
    UUIDMixin,
    exclude_deleted,
    is_soft_deletable,
)
from sane_core.tenancy import TenantScope, TenantScopedMixin, scope_to_tenant
from sane_core.tenancy.models import Tenant


class SoftScopedThing(Base, UUIDMixin, TenantScopedMixin, SoftDeleteMixin):
    """A group-owned app table that follows the soft-delete rule (tests only)."""

    __tablename__ = "test_soft_scoped_things"

    name: Mapped[str] = mapped_column(String(100), nullable=False)


def test_soft_delete_marks_once() -> None:
    thing = SoftScopedThing(name="a")
    assert not thing.is_deleted
    assert thing.soft_delete() is True
    first = thing.deleted_at
    assert thing.is_deleted and first is not None
    assert thing.soft_delete() is False  # already deleted: nothing changes
    assert thing.deleted_at == first

    when = datetime(2026, 1, 2, tzinfo=UTC)
    other = SoftScopedThing(name="b")
    other.soft_delete(now=when)
    assert other.deleted_at == when


def test_which_tables_follow_the_rule() -> None:
    assert is_soft_deletable(SoftScopedThing)
    assert is_soft_deletable(User)  # Sane's users use the same mixin
    assert not is_soft_deletable(Tenant)
    stmt = select(Tenant)
    assert exclude_deleted(stmt, Tenant) is stmt  # no deleted_at: left alone


async def _seed(db: AsyncSession) -> TenantScope:
    db.add(Tenant(id="t1", slug="t1"))
    db.add(Tenant(id="t2", slug="t2"))
    await db.flush()
    db.add_all(
        [
            SoftScopedThing(tenant_id="t1", persona_id="p1", name="live"),
            SoftScopedThing(
                tenant_id="t1", persona_id="p1", name="gone", deleted_at=datetime.now(UTC)
            ),
            SoftScopedThing(tenant_id="t2", persona_id="p2", name="other group"),
        ]
    )
    await db.flush()
    return TenantScope(user_id="u1", tenant_id="t1", persona_id="p1")


async def test_scope_to_tenant_leaves_soft_deleted_rows_out(db_session: AsyncSession) -> None:
    scope = await _seed(db_session)

    rows = await db_session.execute(
        scope_to_tenant(select(SoftScopedThing.name), SoftScopedThing, scope)
    )
    assert sorted(rows.scalars()) == ["live"]

    rows = await db_session.execute(
        scope_to_tenant(select(SoftScopedThing.name), SoftScopedThing, scope, include_deleted=True)
    )
    assert sorted(rows.scalars()) == ["gone", "live"]  # still never the other group's


async def test_exclude_deleted_works_on_any_query(db_session: AsyncSession) -> None:
    await _seed(db_session)
    rows = await db_session.execute(exclude_deleted(select(SoftScopedThing.name), SoftScopedThing))
    assert sorted(rows.scalars()) == ["live", "other group"]
