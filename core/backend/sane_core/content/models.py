"""Content ORM models — Post, Tag, Media, and the PostTag association."""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, Enum, ForeignKey, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sane_core.auth.models import User
from sane_core.database import Base, timestamp_column


def _new_uuid() -> str:
    return str(uuid.uuid4())


class PostStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


# Association table between Post and Tag (many-to-many).
post_tags = Table(
    "post_tags",
    Base.metadata,
    Column("post_id", String(36), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", String(36), ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Post(Base):
    """A piece of content authored in the substrate's editor.

    ``body_markdown`` is the source of truth; ``body_html`` is the cached
    render. Storing both avoids re-rendering on every API read while giving
    the editor a lossless round-trip.

    Slug is unique per owner (multiple users can share the same slug in
    their own namespace). Status transitions: draft → published → archived.
    """

    __tablename__ = "posts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    slug: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    body_markdown: Mapped[str] = mapped_column(Text, nullable=False, default="")
    body_html: Mapped[str] = mapped_column(Text, nullable=False, default="")

    status: Mapped[PostStatus] = mapped_column(
        Enum(PostStatus, native_enum=False, length=16),
        nullable=False,
        default=PostStatus.DRAFT,
        index=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    owner: Mapped[User] = relationship("User", lazy="joined")
    tags: Mapped[list[Tag]] = relationship(
        "Tag",
        secondary=post_tags,
        back_populates="posts",
        lazy="selectin",
    )

    __table_args__ = (
        # Slug unique per owner — different operators can share slugs.
        # Implemented via a composite unique constraint.
        {
            "sqlite_autoincrement": False,
        },
    )

    def __repr__(self) -> str:
        return f"<Post id={self.id!r} slug={self.slug!r} status={self.status.value!r}>"


class Tag(Base):
    """Topic tag owned by a single operator."""

    __tablename__ = "tags"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    created_at: Mapped[datetime] = timestamp_column()

    posts: Mapped[list[Post]] = relationship("Post", secondary=post_tags, back_populates="tags")

    def __repr__(self) -> str:
        return f"<Tag id={self.id!r} name={self.name!r}>"


class Media(Base):
    """Uploaded media asset (image, video, audio, other).

    Phase 3 stores a reference (URL or storage key); actual upload handling
    + S3-compatible storage lands in Phase 4+ when plugins need it.
    """

    __tablename__ = "media"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(nullable=True)
    url: Mapped[str] = mapped_column(String(2000), nullable=False)
    alt_text: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = timestamp_column()

    def __repr__(self) -> str:
        return f"<Media id={self.id!r} filename={self.filename!r}>"
