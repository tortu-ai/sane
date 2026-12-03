"""Connection ORM model.

A Connection is one external service credential stored for one user.
Provider type identifies which adapter knows how to use it (github, google,
wordpress, llm-anthropic, etc.). Credentials are stored as an encrypted
JSON blob — the exact shape is provider-specific and never visible in API
responses.
"""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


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


class HealthStatus(enum.StrEnum):
    """Last-known health of the connection.

    Set to ``UNKNOWN`` on creation and updated when the operator runs "Test"
    in the UI or an adapter successfully/unsuccessfully uses the credential.
    """

    UNKNOWN = "unknown"
    OK = "ok"
    DEGRADED = "degraded"
    FAILED = "failed"


class Connection(Base):
    """Encrypted credential for an external service.

    One user can own many Connections of the same provider type — they are
    distinguished by a friendly ``name``. The ``(owner_id, provider_type,
    name)`` tuple is unique.
    """

    __tablename__ = "connections"
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "provider_type",
            "name",
            name="uq_connections_owner_provider_name",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)

    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    provider_type: Mapped[ConnectionType] = mapped_column(
        Enum(ConnectionType, native_enum=False, length=32),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    # Fernet ciphertext of a JSON document. Shape is provider-specific.
    # Stored as TEXT because Fernet tokens are 100-400 chars typically but
    # can grow with longer secrets.
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)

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

    owner: Mapped[User] = relationship("User", lazy="joined")

    def __repr__(self) -> str:
        # Deliberately does NOT include encrypted_credentials — even ciphertext
        # shouldn't land in log lines by accident.
        return (
            f"<Connection id={self.id!r} owner={self.owner_id!r} "
            f"type={self.provider_type.value!r} name={self.name!r}>"
        )
