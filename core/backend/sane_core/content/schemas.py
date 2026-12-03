"""Pydantic schemas for content CRUD + the Sane App Contract content shape."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from sane_core.content.models import PostStatus
from sane_core.render import SafeHtml, sanitize_html

# Authored HTML is sanitized on write (defense-in-depth) via this annotated
# alias, and again on read where PostPublic types it as ``SafeHtml`` (the
# structural render gate). See ``sane_core.render``.
_SanitizedHtmlInput = Annotated[str, AfterValidator(sanitize_html)]

# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class TagPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


class PostCreate(BaseModel):
    """POST /api/v1/sane/content body."""

    slug: str = Field(min_length=1, max_length=200, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1, max_length=500)
    summary: str | None = Field(default=None, max_length=2000)
    body_markdown: str = Field(default="", max_length=200_000)
    body_html: _SanitizedHtmlInput = Field(default="", max_length=400_000)
    status: PostStatus = PostStatus.DRAFT
    tags: list[str] = Field(default_factory=list)  # tag names; created on demand


class PostUpdate(BaseModel):
    """PATCH /api/v1/sane/content/{id}."""

    slug: str | None = Field(
        default=None, min_length=1, max_length=200, pattern=r"^[a-z0-9][a-z0-9_-]*$"
    )
    title: str | None = Field(default=None, min_length=1, max_length=500)
    summary: str | None = Field(default=None, max_length=2000)
    body_markdown: str | None = Field(default=None, max_length=200_000)
    body_html: _SanitizedHtmlInput | None = Field(default=None, max_length=400_000)
    status: PostStatus | None = None
    tags: list[str] | None = None


class PostPublic(BaseModel):
    """Public-facing Post shape — matches the Sane App Contract content schema."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    slug: str
    title: str
    summary: str | None
    body_markdown: str
    # Structural render gate: SafeHtml re-sanitizes on every model_validate,
    # so no content response can carry unsanitized body_html (audit F1).
    body_html: SafeHtml
    status: PostStatus
    published_at: datetime | None
    tags: list[TagPublic]
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------


class MediaCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=500)
    mime_type: str = Field(min_length=1, max_length=100)
    size_bytes: int | None = Field(default=None, ge=0)
    url: str = Field(min_length=1, max_length=2000)
    alt_text: str | None = Field(default=None, max_length=500)


class MediaPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    mime_type: str
    size_bytes: int | None
    url: str
    alt_text: str | None
    created_at: datetime
