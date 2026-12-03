"""Theme business logic — CRUD + activation + default seeding."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.models import User
from sane_core.themes.defaults import DEFAULT_THEMES
from sane_core.themes.models import Theme
from sane_core.themes.schemas import ThemeCreate, ThemeUpdate

logger = logging.getLogger(__name__)


async def ensure_defaults(db: AsyncSession, *, owner: User) -> list[Theme]:
    """Create the neutral + dark default themes if the operator has none.

    Called on first access to the themes listing and after auth registration
    (Phase 5 will integrate as a user-creation hook). Idempotent: existing
    themes are not touched.
    """
    stmt = select(Theme).where(Theme.owner_id == owner.id)
    result = await db.execute(stmt)
    if result.first() is not None:
        return []

    created: list[Theme] = []
    for entry in DEFAULT_THEMES:
        theme = Theme(
            owner_id=owner.id,
            name=entry["name"],
            description=entry["description"],
            tokens=dict(entry["tokens"]),
            is_active=entry["is_active"],
        )
        db.add(theme)
        created.append(theme)
    await db.flush()
    logger.info("themes.defaults_seeded owner=%s count=%d", owner.id, len(created))
    return created


async def list_themes(db: AsyncSession, *, owner: User) -> list[Theme]:
    await ensure_defaults(db, owner=owner)
    stmt = (
        select(Theme).where(Theme.owner_id == owner.id).order_by(Theme.is_active.desc(), Theme.name)
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_theme(db: AsyncSession, *, owner: User, theme_id: str) -> Theme | None:
    stmt = select(Theme).where(Theme.id == theme_id, Theme.owner_id == owner.id)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_theme_by_name(db: AsyncSession, *, owner: User, name: str) -> Theme | None:
    stmt = select(Theme).where(Theme.owner_id == owner.id, Theme.name == name)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_active_theme(db: AsyncSession, *, owner: User) -> Theme | None:
    await ensure_defaults(db, owner=owner)
    stmt = select(Theme).where(Theme.owner_id == owner.id, Theme.is_active.is_(True))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def create_theme(db: AsyncSession, *, owner: User, payload: ThemeCreate) -> Theme:
    theme = Theme(
        owner_id=owner.id,
        name=payload.name,
        description=payload.description,
        tokens=dict(payload.tokens),
        is_active=False,
    )
    db.add(theme)
    await db.flush()
    logger.info("themes.created id=%s owner=%s name=%s", theme.id, owner.id, theme.name)
    return theme


async def update_theme(
    db: AsyncSession, *, owner: User, theme: Theme, payload: ThemeUpdate
) -> Theme:
    if payload.name is not None:
        theme.name = payload.name
    if payload.description is not None:
        theme.description = payload.description
    if payload.tokens is not None:
        theme.tokens = dict(payload.tokens)
    await db.flush()
    return theme


async def delete_theme(db: AsyncSession, *, theme: Theme) -> None:
    await db.delete(theme)
    await db.flush()


async def activate_theme(db: AsyncSession, *, owner: User, theme: Theme) -> Theme:
    """Mark ``theme`` active and deactivate any other active theme for this user."""
    # Clear any existing actives
    stmt = select(Theme).where(
        Theme.owner_id == owner.id,
        Theme.is_active.is_(True),
        Theme.id != theme.id,
    )
    result = await db.execute(stmt)
    for other in result.scalars().all():
        other.is_active = False
    theme.is_active = True
    await db.flush()
    logger.info("themes.activated id=%s owner=%s name=%s", theme.id, owner.id, theme.name)
    return theme
