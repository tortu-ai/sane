"""A tiny app on its own schema and Alembic track, for the migration-track tests.

It shows the shape docs/DATA_MODEL.md asks of an app: a metadata from
``schema_metadata``, a group-owned table through ``TenantScopedMixin`` and a
real foreign key to Sane's users.
"""

from __future__ import annotations

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sane_core.auth.models import User
from sane_core.database import UUIDMixin
from sane_core.migrations import schema_metadata
from sane_core.tenancy.models import TenantScopedMixin

SCHEMA = "demo"
metadata = schema_metadata(SCHEMA)


class DemoBase(DeclarativeBase):
    metadata = metadata


class Note(DemoBase, UUIDMixin, TenantScopedMixin):
    __tablename__ = "notes"

    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey(User.id, ondelete="CASCADE"), nullable=False, index=True
    )
    body: Mapped[str] = mapped_column(String(200), nullable=False)
