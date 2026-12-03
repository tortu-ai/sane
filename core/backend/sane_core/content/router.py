"""Content router — /api/v1/sane/content/* per the Sane App Contract.

Also exposes /api/v1/sane/content/tags and /api/v1/sane/content/media for
operator CRUD convenience. The canonical path lives under /api/v1/sane/
(see ``SANE_CONTRACT_PREFIX`` in ``sane_core.api.v1.router``) so sane-core
satisfies its own manifest (content capability).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from sane_core.auth.deps import CurrentUser
from sane_core.content import service
from sane_core.content.schemas import (
    MediaCreate,
    MediaPublic,
    PostCreate,
    PostPublic,
    PostUpdate,
    TagPublic,
)
from sane_core.deps import DbSession

router = APIRouter()


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------


@router.get("", response_model=list[PostPublic], summary="List my posts")
async def list_posts(user: CurrentUser, db: DbSession) -> list[PostPublic]:
    rows = await service.list_posts(db, owner=user)
    return [PostPublic.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=PostPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a post",
)
async def create_post(payload: PostCreate, user: CurrentUser, db: DbSession) -> PostPublic:
    existing = await service.get_post_by_slug(db, owner=user, slug=payload.slug)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A post with this slug already exists.",
        )
    post = await service.create_post(db, owner=user, payload=payload)
    return PostPublic.model_validate(post)


@router.get("/{post_id}", response_model=PostPublic, summary="Get one post")
async def get_post(post_id: str, user: CurrentUser, db: DbSession) -> PostPublic:
    post = await service.get_post(db, owner=user, post_id=post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
    return PostPublic.model_validate(post)


@router.patch("/{post_id}", response_model=PostPublic, summary="Update a post")
async def update_post(
    post_id: str, payload: PostUpdate, user: CurrentUser, db: DbSession
) -> PostPublic:
    post = await service.get_post(db, owner=user, post_id=post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

    # Slug collision check on rename
    if payload.slug is not None and payload.slug != post.slug:
        other = await service.get_post_by_slug(db, owner=user, slug=payload.slug)
        if other is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A post with this slug already exists.",
            )

    updated = await service.update_post(db, owner=user, post=post, payload=payload)
    return PostPublic.model_validate(updated)


@router.delete(
    "/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a post",
)
async def delete_post(post_id: str, user: CurrentUser, db: DbSession) -> None:
    post = await service.get_post(db, owner=user, post_id=post_id)
    if post is None:
        return
    await service.delete_post(db, post=post)


# ---------------------------------------------------------------------------
# Tags (nested under /tags to keep /{post_id} unambiguous)
# ---------------------------------------------------------------------------

tags_router = APIRouter()


@tags_router.get("", response_model=list[TagPublic], summary="List my tags")
async def list_tags(user: CurrentUser, db: DbSession) -> list[TagPublic]:
    rows = await service.list_tags(db, owner=user)
    return [TagPublic.model_validate(r) for r in rows]


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------

media_router = APIRouter()


@media_router.get("", response_model=list[MediaPublic], summary="List my media")
async def list_media(user: CurrentUser, db: DbSession) -> list[MediaPublic]:
    rows = await service.list_media(db, owner=user)
    return [MediaPublic.model_validate(r) for r in rows]


@media_router.post(
    "",
    response_model=MediaPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Register a media asset",
)
async def create_media(payload: MediaCreate, user: CurrentUser, db: DbSession) -> MediaPublic:
    media = await service.create_media(db, owner=user, payload=payload)
    return MediaPublic.model_validate(media)


@media_router.delete(
    "/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a media asset",
)
async def delete_media(media_id: str, user: CurrentUser, db: DbSession) -> None:
    media = await service.get_media(db, owner=user, media_id=media_id)
    if media is None:
        return
    await service.delete_media(db, media=media)
