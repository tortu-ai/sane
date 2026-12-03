"""Content business logic — post CRUD, tag upsert, media CRUD."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.content.models import Media, Post, PostStatus, Tag
from sane_core.content.schemas import MediaCreate, PostCreate, PostUpdate

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tag upsert
# ---------------------------------------------------------------------------


async def upsert_tags(db: AsyncSession, *, owner: User, names: list[str]) -> list[Tag]:
    """Return Tag rows for each ``names`` entry, creating missing ones."""
    cleaned = {n.strip().lower() for n in names if n.strip()}
    if not cleaned:
        return []

    stmt = select(Tag).where(Tag.owner_id == owner.id, Tag.name.in_(cleaned))
    result = await db.execute(stmt)
    existing = {t.name: t for t in result.scalars().all()}

    tags: list[Tag] = []
    for name in cleaned:
        if name in existing:
            tags.append(existing[name])
        else:
            tag = Tag(owner_id=owner.id, name=name)
            db.add(tag)
            tags.append(tag)
    await db.flush()
    return tags


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


async def list_posts(db: AsyncSession, *, owner: User) -> list[Post]:
    stmt = select(Post).where(Post.owner_id == owner.id).order_by(Post.updated_at.desc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_post(db: AsyncSession, *, owner: User, post_id: str) -> Post | None:
    stmt = select(Post).where(Post.id == post_id, Post.owner_id == owner.id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_post_by_slug(db: AsyncSession, *, owner: User, slug: str) -> Post | None:
    stmt = select(Post).where(Post.owner_id == owner.id, Post.slug == slug)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_post(db: AsyncSession, *, owner: User, payload: PostCreate) -> Post:
    """Create a Post. Caller is responsible for checking slug uniqueness."""
    tags = await upsert_tags(db, owner=owner, names=payload.tags)
    now = datetime.now(UTC) if payload.status == PostStatus.PUBLISHED else None

    post = Post(
        owner_id=owner.id,
        slug=payload.slug,
        title=payload.title,
        summary=payload.summary,
        body_markdown=payload.body_markdown,
        body_html=payload.body_html,
        status=payload.status,
        published_at=now,
        tags=tags,
    )
    db.add(post)
    await db.flush()
    logger.info("content.post_created id=%s slug=%s owner=%s", post.id, post.slug, owner.id)
    return post


async def update_post(
    db: AsyncSession,
    *,
    owner: User,
    post: Post,
    payload: PostUpdate,
) -> Post:
    if payload.slug is not None:
        post.slug = payload.slug
    if payload.title is not None:
        post.title = payload.title
    if payload.summary is not None:
        post.summary = payload.summary
    if payload.body_markdown is not None:
        post.body_markdown = payload.body_markdown
    if payload.body_html is not None:
        post.body_html = payload.body_html
    if payload.status is not None:
        # Stamp published_at on the first transition into PUBLISHED.
        if (
            payload.status == PostStatus.PUBLISHED
            and post.status != PostStatus.PUBLISHED
            and post.published_at is None
        ):
            post.published_at = datetime.now(UTC)
        post.status = payload.status
    if payload.tags is not None:
        post.tags = await upsert_tags(db, owner=owner, names=payload.tags)

    await db.flush()
    logger.info("content.post_updated id=%s owner=%s", post.id, owner.id)
    return post


async def delete_post(db: AsyncSession, *, post: Post) -> None:
    logger.info("content.post_deleted id=%s owner=%s", post.id, post.owner_id)
    await db.delete(post)
    await db.flush()


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------


async def list_media(db: AsyncSession, *, owner: User) -> list[Media]:
    stmt = select(Media).where(Media.owner_id == owner.id).order_by(Media.created_at.desc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def create_media(db: AsyncSession, *, owner: User, payload: MediaCreate) -> Media:
    media = Media(
        owner_id=owner.id,
        filename=payload.filename,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        url=payload.url,
        alt_text=payload.alt_text,
    )
    db.add(media)
    await db.flush()
    return media


async def get_media(db: AsyncSession, *, owner: User, media_id: str) -> Media | None:
    stmt = select(Media).where(Media.id == media_id, Media.owner_id == owner.id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def delete_media(db: AsyncSession, *, media: Media) -> None:
    await db.delete(media)
    await db.flush()


# ---------------------------------------------------------------------------
# Tags
# ---------------------------------------------------------------------------


async def list_tags(db: AsyncSession, *, owner: User) -> list[Tag]:
    stmt = select(Tag).where(Tag.owner_id == owner.id).order_by(Tag.name)
    result = await db.execute(stmt)
    return list(result.scalars().all())
