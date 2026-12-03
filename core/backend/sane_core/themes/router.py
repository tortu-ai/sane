"""Themes router — /api/v1/themes/*."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from sane_core.auth.deps import CurrentUser
from sane_core.deps import DbSession
from sane_core.themes import service
from sane_core.themes.schemas import ThemeCreate, ThemePublic, ThemeUpdate

router = APIRouter()


@router.get("", response_model=list[ThemePublic], summary="List my themes")
async def list_themes(user: CurrentUser, db: DbSession) -> list[ThemePublic]:
    rows = await service.list_themes(db, owner=user)
    return [ThemePublic.model_validate(r) for r in rows]


@router.get(
    "/active",
    response_model=ThemePublic,
    summary="Return the currently-active theme (auto-seeds defaults on first call)",
)
async def get_active(user: CurrentUser, db: DbSession) -> ThemePublic:
    theme = await service.get_active_theme(db, owner=user)
    if theme is None:
        # Defaults were just seeded — neutral is marked active by default, so
        # this only fires if the operator explicitly deleted or deactivated every theme.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active theme. Activate one from GET /api/v1/themes.",
        )
    return ThemePublic.model_validate(theme)


@router.post(
    "",
    response_model=ThemePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new theme",
)
async def create_theme(payload: ThemeCreate, user: CurrentUser, db: DbSession) -> ThemePublic:
    existing = await service.get_theme_by_name(db, owner=user, name=payload.name)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A theme with this name already exists.",
        )
    try:
        theme = await service.create_theme(db, owner=user, payload=payload)
    except IntegrityError as exc:  # pragma: no cover — race condition defense
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A theme with this name already exists.",
        ) from exc
    return ThemePublic.model_validate(theme)


@router.get("/{theme_id}", response_model=ThemePublic, summary="Get one theme")
async def get_theme(theme_id: str, user: CurrentUser, db: DbSession) -> ThemePublic:
    theme = await service.get_theme(db, owner=user, theme_id=theme_id)
    if theme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")
    return ThemePublic.model_validate(theme)


@router.patch("/{theme_id}", response_model=ThemePublic, summary="Update a theme")
async def update_theme(
    theme_id: str, payload: ThemeUpdate, user: CurrentUser, db: DbSession
) -> ThemePublic:
    theme = await service.get_theme(db, owner=user, theme_id=theme_id)
    if theme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")
    if payload.name is not None and payload.name != theme.name:
        other = await service.get_theme_by_name(db, owner=user, name=payload.name)
        if other is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A theme with this name already exists.",
            )
    return ThemePublic.model_validate(
        await service.update_theme(db, owner=user, theme=theme, payload=payload)
    )


@router.delete(
    "/{theme_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a theme",
)
async def delete_theme(theme_id: str, user: CurrentUser, db: DbSession) -> None:
    theme = await service.get_theme(db, owner=user, theme_id=theme_id)
    if theme is None:
        return
    await service.delete_theme(db, theme=theme)


@router.post(
    "/{theme_id}/activate",
    response_model=ThemePublic,
    summary="Mark this theme as active (deactivates others)",
)
async def activate_theme(theme_id: str, user: CurrentUser, db: DbSession) -> ThemePublic:
    theme = await service.get_theme(db, owner=user, theme_id=theme_id)
    if theme is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme not found")
    activated = await service.activate_theme(db, owner=user, theme=theme)
    return ThemePublic.model_validate(activated)
