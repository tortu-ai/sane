"""An app's module that registers a demo seeder, as JOBS_MODULES would name it."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.demo import DemoContext, register_demo_seeder

SEEDED: list[int] = []


async def seed(db: AsyncSession, ctx: DemoContext) -> None:
    SEEDED.append(ctx.seed)


register_demo_seeder("cli-app", seed)
