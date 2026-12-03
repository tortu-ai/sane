"""Every route with a group in its path, probed from outside that group.

The routes come from the app itself (:func:`group_scoped_routes`), so a new
``/{group_id}`` route is probed the day it is added. If it needs something
this file doesn't know (a request body, a new path parameter), the test fails
and says what to add.

For each route, in both app modes (tenancy off, and behind the firewall):

* **Outsiders** (alpha's admin, a pending requester, a removed member, a
  removed member of the other group, a soft-deleted member, alpha's service
  key, nobody) aim at bravo, with and without spoofed headers. Every request
  is refused, nothing of bravo's comes back, and bravo's rows don't change.
* **Own group, foreign rows**: alpha's admin names alpha in the path but one
  of bravo's members, requests or invites after it. Refused, same checks.
* **Own group**: alpha's admin uses alpha's routes. Nothing of bravo's comes
  back, and alpha's removed, revoked and declined rows stay hidden.
"""

from __future__ import annotations

import json
import re

import pytest

from sane_core.main import create_app

from .conftest import APP_MODES, World, leaked, send, spoof_headers
from .routes import GROUP_FIELDS, GroupRoute, group_scoped_routes

pytestmark = pytest.mark.asvs("V8.2.2")

ROUTES = [r for r in group_scoped_routes(create_app()) if r.group_in_path]

#: A valid body for each route that takes one, so a refusal can't be a 422.
SAMPLE_BODIES: dict[str, dict[str, object]] = {
    "PATCH /api/v1/groups/{group_id}": {"display_name": "Taken over"},
    "POST /api/v1/groups/{group_id}/invites": {"email": "mallory@example.com", "role": "admin"},
    "PATCH /api/v1/groups/{group_id}/members/{user_id}": {"role": "admin"},
    "POST /api/v1/groups/{group_id}/join-requests/{user_id}/approve": {"role": "admin"},
    "POST /api/v1/groups/{group_id}/service-keys": {
        "name": "taken over",
        "permissions": ["group.view"],
    },
}

#: Routes that answer with the group's history. The audit log rightly names
#: alpha's removed member and declined requester, so only bravo's rows count
#: as a leak there.
HISTORY_ROUTES = frozenset({"GET /api/v1/groups/{group_id}/audit"})

#: People (and keys) outside bravo. ``None`` is a request with no credentials.
OUTSIDERS = ("ada", "dave", "kate", "frank", "liam", "alpha-key", None)


def _here(route: GroupRoute) -> str:
    return f"{route.id}: teach tests/isolation/test_group_routes.py"


def _value(world: World, route: GroupRoute, param: str, *, group: str) -> str:
    """The id to put in *param*: *group* for the group, bravo's rows for the rest."""
    if param in GROUP_FIELDS:
        return group
    if param == "user_id":
        return world.uid("dave") if "/join-requests/" in route.path else world.uid("carol")
    if param == "invite_id":
        return world.bravo_invite.id
    if param == "key_id":
        return world.bravo_key.id
    pytest.fail(f"{_here(route)} what {{{param}}} is (a row of bravo's to aim at)")


def _url(world: World, route: GroupRoute, *, group: str) -> str:
    def _fill(match: re.Match[str]) -> str:
        return _value(world, route, match.group(1), group=group)

    return re.sub(r"{(\w+)(?::\w+)?}", _fill, route.path)


def _body(route: GroupRoute) -> dict[str, object] | None:
    if not route.has_body:
        return None
    if route.id not in SAMPLE_BODIES:
        pytest.fail(f"{_here(route)} a valid body for it (SAMPLE_BODIES)")
    return SAMPLE_BODIES[route.id]


def _own(world: World, actor: str | None) -> set[str]:
    if actor in world.users:
        return {world.uid(actor), world.email(actor)}
    return set()


def test_routes_were_found() -> None:
    """Guard: if this list is empty, the probes below would pass by testing nothing."""
    assert len(ROUTES) >= 10, [r.id for r in ROUTES]


@pytest.mark.parametrize("mode", APP_MODES)
@pytest.mark.parametrize("route", ROUTES, ids=lambda r: r.id)
async def test_outsiders_cannot_reach_another_groups_rows(
    route: GroupRoute, mode: str, world: World, make_app, as_actor
) -> None:
    app = make_app(mode)
    before = await world.snapshot(world.bravo.id)
    url = _url(world, route, group=world.bravo.id)
    body = _body(route)
    sent = url + json.dumps(body)

    for actor in OUTSIDERS:
        client = as_actor(app, actor)
        for label, headers in spoof_headers(world).items():
            resp = await send(client, route.method, url, json=body, headers=headers)
            where = f"{route.id} as {actor} with {label} ({mode})"
            assert resp.status_code in (401, 403, 404), f"{where}: {resp.status_code} {resp.text}"
            if actor == "ada" and label == "plain":
                # Not a member reads exactly like no such group.
                assert resp.status_code == 404, where
                assert resp.json()["error"] == "group_not_found", where
            assert not leaked(resp, world.bravo_markers() - _own(world, actor), sent=sent), where

    assert await world.snapshot(world.bravo.id) == before, route.id


@pytest.mark.parametrize("mode", APP_MODES)
@pytest.mark.parametrize("route", [r for r in ROUTES if len(r.path_params) > 1], ids=lambda r: r.id)
async def test_own_group_path_cannot_reach_another_groups_rows(
    route: GroupRoute, mode: str, world: World, make_app, as_actor
) -> None:
    app = make_app(mode)
    before = await world.snapshot(world.bravo.id)
    url = _url(world, route, group=world.alpha.id)
    body = _body(route)
    sent = url + json.dumps(body)
    client = as_actor(app, "ada")

    for label, headers in spoof_headers(world).items():
        resp = await send(client, route.method, url, json=body, headers=headers)
        where = f"{route.id} in alpha with {label} ({mode})"
        assert resp.status_code in (403, 404), f"{where}: {resp.status_code} {resp.text}"
        if label == "plain":
            assert resp.status_code == 404, where
        assert not leaked(resp, world.bravo_markers(), sent=sent), where

    assert await world.snapshot(world.bravo.id) == before, route.id


@pytest.mark.parametrize("mode", APP_MODES)
@pytest.mark.parametrize(
    "route", [r for r in ROUTES if len(r.path_params) == 1], ids=lambda r: r.id
)
async def test_own_group_answers_show_nothing_else(
    route: GroupRoute, mode: str, world: World, make_app, as_actor
) -> None:
    app = make_app(mode)
    before = await world.snapshot(world.bravo.id)
    url = _url(world, route, group=world.alpha.id)
    body = _body(route)
    client = as_actor(app, "ada")
    hidden = world.bravo_markers()
    if route.id not in HISTORY_ROUTES:
        hidden |= world.alpha_hidden_markers()

    for label, headers in spoof_headers(world).items():
        resp = await send(client, route.method, url, json=body, headers=headers)
        where = f"{route.id} in alpha with {label} ({mode})"
        if label == "plain":
            assert resp.status_code < 300, f"{where}: {resp.status_code} {resp.text}"
        assert not leaked(resp, hidden), where

    assert await world.snapshot(world.bravo.id) == before, route.id


@pytest.mark.parametrize("route", [r for r in ROUTES if r.method == "GET"], ids=lambda r: r.id)
async def test_the_leak_check_would_see_a_leak(
    route: GroupRoute, world: World, make_app, as_actor
) -> None:
    """bravo's own admin does see bravo's rows, so ``leaked`` isn't blind."""
    client = as_actor(make_app("plain"), "bob")
    resp = await send(client, "GET", _url(world, route, group=world.bravo.id))
    assert resp.status_code == 200, resp.text
    assert leaked(resp, world.bravo_markers() - _own(world, "bob"))
