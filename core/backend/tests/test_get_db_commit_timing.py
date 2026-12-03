"""H5 regression: a failed commit must reach the client as an error.

On FastAPI >= 0.118 the exit code of a ``yield`` dependency runs after the
response is sent unless the dependency is function-scoped, so a commit that
failed (IntegrityError, lost connection) was reported to the client as 2xx
and the write was silently lost.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sane_core.auth.models import User
from sane_core.database import get_db
from sane_core.deps import DbSession


async def test_commit_failure_is_not_reported_as_success(db_engine) -> None:
    maker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    committed: list[bool] = []

    async def _get_db() -> AsyncGenerator[AsyncSession, None]:
        async with maker() as session:
            try:
                yield session
                await session.commit()
                committed.append(True)
            except Exception:
                await session.rollback()
                raise

    app = FastAPI()

    @app.post("/dup")
    async def dup(db: DbSession) -> dict:
        # Two rows with the same unique email: nothing fails until commit.
        db.add(User(email="dup@example.com"))
        db.add(User(email="dup@example.com"))
        return {"ok": True}

    app.dependency_overrides[get_db] = _get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/dup")

    assert committed == []
    assert resp.status_code == 500
