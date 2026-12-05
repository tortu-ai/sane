"""Connection ORM model.

A Connection is one external service credential. It is owned by a user, a
group or the app itself (``owner_kind`` + ``owner_id``). Provider type
identifies which adapter knows how to use it (github, google, wordpress,
llm-anthropic, etc.). Credentials are stored as an encrypted JSON blob — the
exact shape is provider-specific and never visible in API responses — and
``key_version`` records which configured key encrypted it, so keys can be
rotated (see :mod:`sane_core.connections.crypto`).
"""

from __future__ import annotations

import enum
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, new_uuid, timestamp_column


class ConnectionType(enum.StrEnum):
    """Registered provider types.

    Adding a new type: (1) extend this enum, (2) add a provider module under
    ``app/connections/providers/``, (3) write the credential-payload schema
    for the type in ``schemas.py``.
    """

    GOOGLE_OAUTH = "google-oauth"
    GITHUB_PAT = "github-pat"
    WORDPRESS_API = "wordpress-api"
    LLM_ANTHROPIC = "llm-anthropic"
    LLM_OPENAI = "llm-openai"
    LLM_OLLAMA = "llm-ollama"
    STORAGE_S3 = "storage-s3"
    CUSTOM_API_KEY = "custom-api-key"
    # Tier 3 publishing platforms (Phase 3)
    PLATFORM_GHOST = "platform-ghost"
    PLATFORM_SUBSTACK = "platform-substack"
    PLATFORM_MEDIUM = "platform-medium"
    # Outgoing email (sane_core.email)
    SMTP = "smtp"
    RESEND = "resend"
    # Reading a mailbox (apps that read mail, when OAuth isn't available)
    IMAP = "imap"


class HealthStatus(enum.StrEnum):
    """Last-known health of the connection.

    Set to ``UNKNOWN`` on creation and updated when the operator runs "Test"
    in the UI or an adapter successfully/unsuccessfully uses the credential.
    """

    UNKNOWN = "unknown"
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"


class OwnerKind(enum.StrEnum):
    """Who a connection belongs to; ``owner_id`` holds that owner's id."""

    USER = "user"  # owner_id is a users.id
    GROUP = "group"  # owner_id is a tenants.id
    APP = "app"  # owner_id is the app's id (its prefix, e.g. "bugout")


class Connection(Base):
    """Encrypted credential for an external service.

    An owner can hold many Connections of the same provider type — they are
    distinguished by a friendly ``name``. The ``(owner_kind, owner_id,
    provider_type, name)`` tuple is unique.

    ``owner_id`` points at a different table for each ``owner_kind``, so it
    has no foreign key; the service layer checks the owner exists when a
    connection is created. Users are soft-deleted, so a user's connections
    are kept with them.
    """

    __tablename__ = "connections"
    __table_args__ = (
        UniqueConstraint(
            "owner_kind",
            "owner_id",
            "provider_type",
            "name",
            name="uq_connections_owner_provider_name",
        ),
        CheckConstraint("owner_kind IN ('user', 'group', 'app')", name="owner_kind"),
        CheckConstraint("key_version >= 1", name="key_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)

    owner_kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default=OwnerKind.USER, server_default=OwnerKind.USER.value
    )
    owner_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    provider_type: Mapped[ConnectionType] = mapped_column(
        Enum(ConnectionType, native_enum=False, length=32),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    # Fernet ciphertext of a JSON document. Shape is provider-specific.
    # Stored as TEXT because Fernet tokens are 100-400 chars typically but
    # can grow with longer secrets.
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)
    # Which configured key encrypted ``encrypted_credentials``
    # (CONNECTIONS_MASTER_KEY is 1).
    key_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=sa.text("1")
    )

    # Scope is a comma-separated list of app IDs (or * for unrestricted).
    # Phase 2 treats this as informational; Phase 4 plugin delegation
    # enforces it at token-issue time.
    scope: Mapped[str] = mapped_column(String(500), nullable=False, default="*")

    health_status: Mapped[HealthStatus] = mapped_column(
        Enum(HealthStatus, native_enum=False, length=16),
        nullable=False,
        default=HealthStatus.UNKNOWN,
    )

    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    # The owning user, for user-owned connections only (None otherwise).
    owner: Mapped[User | None] = relationship(
        "User",
        primaryjoin=lambda: and_(
            Connection.owner_kind == OwnerKind.USER.value,
            foreign(Connection.owner_id) == User.id,
        ),
        lazy="joined",
        viewonly=True,
    )

    def __repr__(self) -> str:
        # Deliberately does NOT include encrypted_credentials — even ciphertext
        # shouldn't land in log lines by accident.
        return (
            f"<Connection id={self.id!r} owner={self.owner_kind}:{self.owner_id} "
            f"type={self.provider_type.value!r} name={self.name!r}>"
        )
