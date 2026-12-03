"""The admin API: the audit log and service keys, install-wide and per group."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.models import AuditEvent
from sane_core.audit.service import record_audit
from sane_core.service_keys import ServiceKey, authenticate_service_key

from .conftest import ADMIN, GROUPS, World, add_member, create_group


def _future(days: int = 30) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


async def _actions(client: AsyncClient, url: str, **params: object) -> list[str]:
    resp = await client.get(url, params=params)
    assert resp.status_code == 200, resp.text
    return [e["action"] for e in resp.json()["items"]]


# -- the install-wide audit log --------------------------------------------------


async def test_audit_needs_a_super_admin(client: AsyncClient, world: World) -> None:
    assert (await client.get(f"{ADMIN}/audit")).status_code == 401
    resp = await world.ada.get(f"{ADMIN}/audit")
    assert resp.status_code == 403
    assert resp.json()["error"] == "admin_required"


async def test_audit_all_rows_and_filters(world: World, db_session: AsyncSession) -> None:
    # The world has one join request and its approval in "home".
    body = (await world.root.get(f"{ADMIN}/audit")).json()
    assert [e["action"] for e in body["items"]] == ["membership.approve", "membership.request"]
    approve = body["items"][0]
    assert approve["actor_kind"] == "user"
    assert approve["actor_email"] == "ada@example.com"
    assert approve["tenant_id"] == world.home
    assert approve["details"] == {"role": "member"}

    await world.root.delete(f"{ADMIN}/users/{world.dee_id}")
    url = f"{ADMIN}/audit"
    assert await _actions(world.root, url, action="user.delete") == ["user.delete"]
    assert await _actions(world.root, url, action="membership.") == [
        "membership.approve",
        "membership.request",
    ]
    assert await _actions(world.root, url, action="membership") == []
    assert await _actions(world.root, url, actor="ADA@example.com") == ["membership.approve"]
    assert await _actions(world.root, url, actor=world.bob_id) == ["membership.request"]
    assert await _actions(world.root, url, group_id=world.home) == [
        "membership.approve",
        "membership.request",
    ]
    assert await _actions(world.root, url, group_id=world.away) == []

    # A system row has no actor email.
    await record_audit(db_session, action="system.tick")
    await db_session.commit()
    first = (await world.root.get(url, params={"action": "system.tick"})).json()["items"][0]
    assert (first["actor_kind"], first["actor_id"], first["actor_email"]) == ("system", None, None)

    # Paging: newest first, total before paging.
    page = (await world.root.get(url, params={"limit": 1, "offset": 1})).json()
    assert page["total"] == 4
    assert [e["action"] for e in page["items"]] == ["user.delete"]


async def test_audit_time_range(world: World) -> None:
    url = f"{ADMIN}/audit"
    now = datetime.now(UTC)
    later = (now + timedelta(hours=1)).isoformat()
    earlier = (now - timedelta(hours=1)).isoformat()
    assert len(await _actions(world.root, url, since=earlier)) == 2
    assert await _actions(world.root, url, since=later) == []
    assert await _actions(world.root, url, until=earlier) == []
    # A time with no zone is taken as UTC.
    naive = (now - timedelta(hours=1)).replace(tzinfo=None).isoformat()
    assert len(await _actions(world.root, url, since=naive, until=later)) == 2


# -- a group's audit log ---------------------------------------------------------


async def test_group_audit_is_scoped_to_the_group(world: World) -> None:
    # Something happens in "away" too (sign-ups are rate limited, so reuse Dee).
    await add_member(world.cy, world.dee, world.away, "away")

    home = f"{GROUPS}/{world.home}/audit"
    away = f"{GROUPS}/{world.away}/audit"
    assert await _actions(world.ada, home) == ["membership.approve", "membership.request"]
    assert await _actions(world.cy, away) == ["membership.approve", "membership.request"]
    home_ids = {e["id"] for e in (await world.ada.get(home)).json()["items"]}
    away_ids = {e["id"] for e in (await world.cy.get(away)).json()["items"]}
    assert home_ids.isdisjoint(away_ids)

    # Ada can't read "away" (not a member: same answer as no such group).
    resp = await world.ada.get(away)
    assert resp.status_code == 404
    assert resp.json()["error"] == "group_not_found"
    # Bob is a member of "home" but doesn't hold audit.view.
    assert (await world.bob.get(home)).status_code == 403
    assert (await world.dee.get(home)).status_code == 404
    # A super admin may read any group's.
    assert len(await _actions(world.root, away)) == 2
    # Filters work here too.
    assert await _actions(world.ada, home, action="membership.request") == ["membership.request"]


async def test_group_audit_excludes_install_wide_rows(world: World) -> None:
    await world.root.delete(f"{ADMIN}/users/{world.dee_id}")
    assert "user.delete" not in await _actions(world.ada, f"{GROUPS}/{world.home}/audit")


# -- the app's service keys ------------------------------------------------------


async def test_app_keys_need_a_super_admin(client: AsyncClient, world: World) -> None:
    assert (await client.get(f"{ADMIN}/service-keys")).status_code == 401
    body = {"app_id": "helm", "name": "Helm", "permissions": ["helm.sync"]}
    for who in (world.ada, world.bob):
        assert (await who.get(f"{ADMIN}/service-keys")).status_code == 403
        assert (await who.post(f"{ADMIN}/service-keys", json=body)).status_code == 403
        assert (await who.post(f"{ADMIN}/service-keys/x/revoke")).status_code == 403


async def test_app_key_issue_list_revoke(world: World, db_session: AsyncSession) -> None:
    resp = await world.root.post(
        f"{ADMIN}/service-keys",
        json={
            "app_id": "helm",
            "name": " Helm sync ",
            "permissions": ["helm.sync", "helm.sync"],
            "expires_at": _future(),
        },
    )
    assert resp.status_code == 201, resp.text
    issued = resp.json()
    raw = issued["key"]
    assert raw.startswith(f"sane_{issued['prefix']}_")
    assert issued["name"] == "Helm sync"
    assert issued["permissions"] == ["helm.sync"]
    assert (issued["owner_kind"], issued["owner_id"], issued["status"]) == (
        "app",
        "helm",
        "active",
    )
    assert await authenticate_service_key(db_session, raw) is not None
    # Using the key stamps last_used_at; commit so this test's session lets go
    # of the row before the API revokes it (Postgres holds the row lock).
    await db_session.commit()

    listed = (await world.root.get(f"{ADMIN}/service-keys")).json()
    assert listed["total"] == 1
    assert "key" not in listed["items"][0]
    assert listed["items"][0]["prefix"] == issued["prefix"]

    resp = await world.root.post(f"{ADMIN}/service-keys/{issued['id']}/revoke")
    assert resp.status_code == 200
    assert resp.json()["status"] == "revoked"
    assert resp.json()["revoked_at"] is not None
    # Revoking twice is fine.
    assert (await world.root.post(f"{ADMIN}/service-keys/{issued['id']}/revoke")).status_code == 200

    rows = await db_session.execute(
        select(AuditEvent.action, AuditEvent.actor_id)
        .where(AuditEvent.action.startswith("service_key."))
        .order_by(AuditEvent.occurred_at)
    )
    assert list(rows) == [
        ("service_key.issue", world.root_id),
        ("service_key.revoke", world.root_id),
    ]


async def test_app_key_refusals(world: World) -> None:
    url = f"{ADMIN}/service-keys"
    base = {"app_id": "helm", "name": "Helm", "permissions": ["helm.sync"]}
    resp = await world.root.post(url, json={**base, "permissions": ["helm.nope"]})
    assert resp.status_code == 422
    assert resp.json()["error"] == "validation_error"
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    resp = await world.root.post(url, json={**base, "expires_at": past})
    assert resp.status_code == 422
    assert (await world.root.post(url, json={**base, "permissions": []})).status_code == 422
    assert (await world.root.post(url, json={**base, "app_id": "Not An Id"})).status_code == 422
    assert (await world.root.post(url, json={**base, "name": "   "})).status_code == 422
    # A naive expiry is taken as UTC.
    naive = (datetime.now(UTC) + timedelta(days=1)).replace(tzinfo=None).isoformat()
    assert (await world.root.post(url, json={**base, "expires_at": naive})).status_code == 201

    assert (await world.root.post(f"{url}/nope/revoke")).status_code == 404
    # A group's key isn't revoked through the app route.
    group_key = await world.ada.post(
        f"{GROUPS}/{world.home}/service-keys", json={"name": "Home", "permissions": ["group.view"]}
    )
    resp = await world.root.post(f"{url}/{group_key.json()['id']}/revoke")
    assert resp.status_code == 404
    # ...and isn't listed with the app's keys.
    assert (await world.root.get(url)).json()["total"] == 1


# -- a group's service keys ------------------------------------------------------


async def test_group_keys_issue_list_revoke(world: World) -> None:
    url = f"{GROUPS}/{world.home}/service-keys"
    resp = await world.ada.post(
        url, json={"name": "Home sensor", "permissions": ["group.view", "members.view"]}
    )
    assert resp.status_code == 201, resp.text
    key = resp.json()
    assert (key["owner_kind"], key["owner_id"]) == ("group", world.home)
    assert key["key"].startswith("sane_")

    listed = (await world.ada.get(url)).json()
    assert [k["id"] for k in listed["items"]] == [key["id"]]

    resp = await world.ada.post(f"{url}/{key['id']}/revoke")
    assert resp.status_code == 200
    assert resp.json()["status"] == "revoked"

    # The issue and revoke are in the group's audit log, by Ada.
    events = (await world.ada.get(f"{GROUPS}/{world.home}/audit")).json()["items"]
    assert [(e["action"], e["actor_email"]) for e in events[:2]] == [
        ("service_key.revoke", "ada@example.com"),
        ("service_key.issue", "ada@example.com"),
    ]


async def test_group_keys_are_isolated(world: World) -> None:
    home = f"{GROUPS}/{world.home}/service-keys"
    away = f"{GROUPS}/{world.away}/service-keys"
    away_key = (
        await world.cy.post(away, json={"name": "Away", "permissions": ["group.view"]})
    ).json()
    await world.ada.post(home, json={"name": "Home", "permissions": ["group.view"]})

    # Ada sees only home's key and can't reach away's, by either path.
    assert [k["name"] for k in (await world.ada.get(home)).json()["items"]] == ["Home"]
    resp = await world.ada.get(away)
    assert resp.status_code == 404
    assert resp.json()["error"] == "group_not_found"
    assert (await world.ada.post(f"{home}/{away_key['id']}/revoke")).status_code == 404
    assert (await world.ada.post(f"{away}/{away_key['id']}/revoke")).status_code == 404
    assert (await world.cy.get(away)).json()["items"][0]["status"] == "active"

    # Bob is a member without service_keys.manage; Dee isn't a member.
    assert (await world.bob.get(home)).status_code == 403
    resp = await world.bob.post(home, json={"name": "x", "permissions": ["group.view"]})
    assert resp.status_code == 403
    assert (await world.dee.get(home)).status_code == 404


async def test_group_key_permissions_are_capped_by_the_issuer(world: World) -> None:
    url = f"{GROUPS}/{world.home}/service-keys"
    # helm.sync is registered, but no Sane role carries it.
    resp = await world.ada.post(url, json={"name": "x", "permissions": ["helm.sync"]})
    assert resp.status_code == 403
    assert resp.json()["error"] == "not_allowed"
    # Unregistered: a validation error, not a 500.
    resp = await world.ada.post(url, json={"name": "x", "permissions": ["nope.nope"]})
    assert resp.status_code == 422
    # A super admin holds everything in every group.
    resp = await world.root.post(url, json={"name": "x", "permissions": ["helm.sync"]})
    assert resp.status_code == 201


async def test_keys_listing_pages(world: World) -> None:
    gid = await create_group(world.ada, "big")
    url = f"{GROUPS}/{gid}/service-keys"
    for n in range(3):
        await world.ada.post(url, json={"name": f"k{n}", "permissions": ["group.view"]})
    page = (await world.ada.get(url, params={"limit": 2})).json()
    assert page["total"] == 3
    assert len(page["items"]) == 2
    assert (await world.ada.get(url, params={"limit": 500})).status_code == 422


async def test_expired_key_shows_as_expired(world: World, db_session: AsyncSession) -> None:
    url = f"{GROUPS}/{world.home}/service-keys"
    key = (
        await world.ada.post(
            url, json={"name": "soon", "permissions": ["group.view"], "expires_at": _future(1)}
        )
    ).json()
    row = await db_session.get(ServiceKey, key["id"])
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()
    assert (await world.ada.get(url)).json()["items"][0]["status"] == "expired"
