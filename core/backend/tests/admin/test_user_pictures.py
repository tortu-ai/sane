"""A Sane admin sees and removes a user's profile picture."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit import AuditEvent
from sane_core.config import get_settings
from tests.admin.conftest import ADMIN, World

PICTURE = "/api/v1/auth/me/picture"


@pytest.fixture(autouse=True)
def media_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "media"
    monkeypatch.setenv("MEDIA_STORE_DIR", str(folder))
    get_settings.cache_clear()
    return folder


def _blobs(folder: Path) -> list[Path]:
    return [p for p in folder.iterdir() if p.suffix != ".json"]


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (0, 120, 0)).save(out, "PNG")
    return out.getvalue()


async def test_admin_sees_and_removes_a_users_picture(
    world: World, db_session: AsyncSession, media_dir: Path
) -> None:
    upload = await world.bob.post(PICTURE, files={"file": ("bob.png", _png(), "image/png")})
    assert upload.status_code == 200

    detail = (await world.root.get(f"{ADMIN}/users/{world.bob_id}")).json()
    assert detail["picture_url"].startswith(f"{ADMIN}/users/{world.bob_id}/picture?v=")
    seen = await world.root.get(detail["picture_small_url"])
    assert seen.status_code == 200
    assert seen.headers["content-type"] == "image/webp"
    assert seen.headers["cache-control"] == "private, no-cache"
    assert Image.open(io.BytesIO(seen.content)).size == (128, 128)

    removed = await world.root.delete(f"{ADMIN}/users/{world.bob_id}/picture")

    assert removed.status_code == 200
    assert removed.json()["picture_url"] is None
    assert _blobs(media_dir) == []
    assert (await world.bob.get(PICTURE)).status_code == 404
    assert (await world.root.get(f"{ADMIN}/users/{world.bob_id}/picture")).status_code == 404
    event = (
        await db_session.execute(
            select(AuditEvent).where(AuditEvent.action == "user.picture.remove")
        )
    ).scalar_one()
    assert (event.actor_id, event.target_id) == (world.root_id, world.bob_id)


async def test_group_admins_and_members_cannot_use_the_admin_routes(world: World) -> None:
    await world.bob.post(PICTURE, files={"file": ("bob.png", _png(), "image/png")})
    for client in (world.ada, world.dee):
        url = f"{ADMIN}/users/{world.bob_id}/picture"
        assert (await client.get(url)).status_code == 403
        assert (await client.delete(url)).status_code == 403
    assert (await world.bob.get(PICTURE)).status_code == 200


async def test_unknown_user(world: World) -> None:
    resp = await world.root.get(f"{ADMIN}/users/nobody/picture")
    assert resp.status_code == 404
