# SPDX-License-Identifier: Apache-2.0
"""The admin account switch needs two-step sign-in while admins must have it."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from sane_core.auth.models import TotpAuthenticator, User
from sane_core.config import get_settings
from tests.tenancy.conftest import ADMIN_ALT_PERSONA, ADMIN_PERSONA, ADMIN_PREFIX, ADMIN_USER

pytestmark = pytest.mark.isolation


@pytest.fixture(autouse=True)
def _required(admins_need_two_step: None) -> None:
    """The suite turns the rule off; these tests need it on."""


async def _give_admin_two_step(maker) -> None:
    async with maker() as session:
        session.add(User(id=ADMIN_USER, email=f"{ADMIN_USER}@example.com", is_sane_admin=True))
        await session.flush()
        session.add(
            TotpAuthenticator(
                user_id=ADMIN_USER,
                encrypted_secret="not-read-here",
                key_version=1,
                confirmed_at=datetime.now(UTC),
            )
        )
        await session.commit()


async def test_admin_without_two_step_cant_switch(admin_client_factory):
    client = admin_client_factory()
    for method, path, body in [
        ("POST", "/switch", {"target_persona_id": ADMIN_ALT_PERSONA}),
        ("POST", "/switch/clear", None),
        ("GET", "/admin/personas", None),
    ]:
        resp = await client.request(method, f"{ADMIN_PREFIX}{path}", json=body)
        assert resp.status_code == 403, path
        assert resp.json()["error"] == "two_step_setup_required"
    # Reading their own identity isn't admin power.
    assert (await client.get(f"{ADMIN_PREFIX}/me")).status_code == 200


async def test_admin_with_two_step_can_switch(admin_client_factory, tenancy_sessionmaker):
    await _give_admin_two_step(tenancy_sessionmaker)
    client = admin_client_factory()
    resp = await client.post(
        f"{ADMIN_PREFIX}/switch", json={"target_persona_id": ADMIN_ALT_PERSONA}
    )
    assert resp.status_code == 200
    assert (await client.get(f"{ADMIN_PREFIX}/me")).json()["acting_as"] == ADMIN_ALT_PERSONA


async def test_switch_overlay_is_ignored_without_two_step(
    admin_client_factory, tenancy_sessionmaker, monkeypatch: pytest.MonkeyPatch
):
    """An overlay set earlier stops applying while the admin lacks two-step."""
    monkeypatch.setenv("TWO_STEP_REQUIRED_FOR_ADMINS", "false")
    get_settings.cache_clear()
    client = admin_client_factory()
    await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": ADMIN_ALT_PERSONA})
    assert (await client.get(f"{ADMIN_PREFIX}/me")).json()["acting_as"] == ADMIN_ALT_PERSONA

    monkeypatch.setenv("TWO_STEP_REQUIRED_FOR_ADMINS", "true")
    get_settings.cache_clear()
    me = (await client.get(f"{ADMIN_PREFIX}/me")).json()
    assert me["acting_as"] is None
    assert me["persona_id"] == ADMIN_PERSONA
