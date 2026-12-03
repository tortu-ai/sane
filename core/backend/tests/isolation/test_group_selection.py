"""Group routes whose group isn't in the path: picking, listing, joining.

``PUT /api/v1/groups/active`` names the group in its body, so the generic
probe can't drive it; it is listed in ``routes.EXPLICIT_PROBES``. The others
here don't name a group id at all but are where a person reaches for one.
"""

from __future__ import annotations

import pytest

from .conftest import APP_MODES, World, leaked, send, spoof_headers

API = "/api/v1/groups"

#: Signed-in people outside bravo: alpha's admin, a pending requester, a
#: removed member, and alpha's removed member.
OUTSIDERS = ("ada", "dave", "kate", "frank")


@pytest.mark.parametrize("mode", APP_MODES)
async def test_active_group_cannot_point_elsewhere(
    mode: str, world: World, make_app, as_actor
) -> None:
    """The session's active group is server-side and only takes a group you're in."""
    app = make_app(mode)
    before = await world.snapshot(world.bravo.id)

    for actor in OUTSIDERS:
        client = as_actor(app, actor)
        for label, headers in spoof_headers(world).items():
            for target in (world.bravo.id, "no-such-group"):
                body = {"group_id": target}
                resp = await send(client, "PUT", f"{API}/active", json=body, headers=headers)
                where = f"{actor} -> {target} with {label} ({mode})"
                assert resp.status_code in (403, 404), f"{where}: {resp.text}"
                if label == "plain":
                    # A foreign group and a made-up id get the same answer.
                    assert resp.status_code == 404, where
                    assert resp.json()["error"] == "not_a_member", where
                assert not leaked(resp, world.bravo_markers(), sent=target), where
        assert await world.active_group(actor) is None, actor

    # The same request for one's own group works.
    resp = await send(
        as_actor(app, "ada"), "PUT", f"{API}/active", json={"group_id": world.alpha.id}
    )
    assert resp.status_code == 200, resp.text
    assert await world.active_group("ada") == world.alpha.id
    assert await world.snapshot(world.bravo.id) == before


@pytest.mark.parametrize("mode", APP_MODES)
async def test_my_groups_lists_only_approved_memberships(
    mode: str, world: World, make_app, as_actor
) -> None:
    app = make_app(mode)
    expected = {"ada": [world.alpha.id], "dave": [], "kate": [], "frank": []}
    for actor, groups in expected.items():
        client = as_actor(app, actor)
        for label, headers in spoof_headers(world).items():
            resp = await send(client, "GET", API, headers=headers)
            where = f"{actor} with {label} ({mode})"
            if label == "plain":
                assert resp.status_code == 200, where
                assert [g["id"] for g in resp.json()["groups"]] == groups, where
            own = {world.uid(actor), world.email(actor)}
            assert not leaked(resp, world.bravo_markers() - own), where


async def test_someone_elses_invite_does_not_let_you_in(world: World, make_app, as_actor) -> None:
    app = make_app("plain")
    before = await world.snapshot(world.bravo.id)
    client = as_actor(app, "ada")
    resp = await send(
        client, "POST", f"{API}/accept-invite", json={"token": world.bravo_invite_token}
    )
    assert resp.status_code in (403, 404), resp.text
    assert not leaked(resp, world.bravo_markers())
    assert await world.snapshot(world.bravo.id) == before
    assert (await send(client, "GET", f"{API}/{world.bravo.id}/members")).status_code == 404


async def test_asking_to_join_does_not_open_the_group(world: World, make_app, as_actor) -> None:
    """A join request is only a request: until approved it reads nothing."""
    client = as_actor(make_app("plain"), "ada")
    resp = await send(client, "POST", f"{API}/join-requests", json={"slug": "bravo"})
    assert resp.status_code == 201
    assert resp.json()["status"] == "pending"
    for path in ("", "/members", "/invites", "/join-requests"):
        refused = await send(client, "GET", f"{API}/{world.bravo.id}{path}")
        assert refused.status_code == 404, path
    resp = await send(client, "PUT", f"{API}/active", json={"group_id": world.bravo.id})
    assert resp.json()["error"] == "not_a_member"
