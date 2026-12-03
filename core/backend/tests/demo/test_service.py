"""Seeding, wiping and resetting the demo data, and the guards around them."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.audit.models import AuditEvent
from sane_core.auth.models import Session, User
from sane_core.auth.service import create_session, create_user
from sane_core.config import get_settings
from sane_core.connections import crypto
from sane_core.connections.models import Connection
from sane_core.connections.schemas import ConnectionCreate, GithubPatCredential
from sane_core.connections.service import ConnectionOwner, create_connection
from sane_core.content.models import Post
from sane_core.demo import (
    DEMO_GROUP_SLUG,
    DEMO_SIGN_IN_EMAIL,
    DEMO_USER_EMAILS,
    DemoContext,
    DemoMark,
    DemoOffError,
    DemoResetRefusedError,
    DemoScope,
    check_demo_reset_allowed,
    demo_scope,
    get_demo_group_id,
    get_demo_sign_in_user,
    is_demo_seeded,
    register_demo_seeder,
    reset_demo,
    seed_demo,
    wipe_demo,
)
from sane_core.service_keys.models import ServiceKey
from sane_core.service_keys.service import ServiceKeyOwner, issue_service_key
from sane_core.tenancy.groups import create_group, request_to_join
from sane_core.tenancy.models import (
    Membership,
    MembershipStatus,
    Persona,
    Tenant,
    UserActivePersona,
)
from tests.demo.conftest import DemoWidget


async def _count(db: AsyncSession, model) -> int:
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def _users(db: AsyncSession) -> list[User]:
    return list((await db.execute(select(User).order_by(User.email))).scalars())


# -- guards --------------------------------------------------------------------


async def test_seed_refuses_with_demo_off(db_session: AsyncSession) -> None:
    with pytest.raises(DemoOffError) as caught:
        await seed_demo(db_session)
    assert caught.value.status == 409
    assert await _count(db_session, User) == 0


async def test_wipe_and_reset_refuse_with_demo_off(db_session: AsyncSession) -> None:
    with pytest.raises(DemoOffError):
        await wipe_demo(db_session)
    with pytest.raises(DemoOffError):
        await reset_demo(db_session)


async def test_reset_refuses_in_production_without_the_explicit_setting(
    demo_on: None, production: None, db_session: AsyncSession
) -> None:
    with pytest.raises(DemoResetRefusedError) as caught:
        await reset_demo(db_session)
    assert caught.value.status == 403
    assert "DEMO_ALLOW_PRODUCTION_RESET" in (caught.value.hint or "")
    with pytest.raises(DemoResetRefusedError):
        await wipe_demo(db_session)


async def test_production_reset_runs_with_the_explicit_setting(
    demo_on: None, production: None, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEMO_ALLOW_PRODUCTION_RESET", "true")
    get_settings.cache_clear()
    check_demo_reset_allowed()
    result = await reset_demo(db_session)
    assert result.created is True


def test_allow_production_reset_alone_does_not_turn_demo_on(
    production: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DEMO_ALLOW_PRODUCTION_RESET", "true")
    get_settings.cache_clear()
    with pytest.raises(DemoOffError):
        check_demo_reset_allowed()


async def test_seeding_production_needs_only_demo_on(
    demo_on: None, production: None, db_session: AsyncSession
) -> None:
    result = await seed_demo(db_session)
    assert result.created is True


# -- seed ----------------------------------------------------------------------


async def test_seed_makes_users_group_and_posts(demo_on: None, db_session: AsyncSession) -> None:
    result = await seed_demo(db_session)
    await db_session.commit()
    assert result.created is True
    assert result.users == len(DEMO_USER_EMAILS)
    assert result.posts == 2 * len(DEMO_USER_EMAILS)
    assert result.seeders == ()

    users = await _users(db_session)
    assert sorted(u.email for u in users) == sorted(DEMO_USER_EMAILS)
    assert all(u.email.endswith("@example.com") for u in users)
    assert all(u.hashed_password is None and u.email_verified_at is not None for u in users)
    assert all(u.display_name for u in users)
    assert not any(u.is_sane_admin for u in users)

    group = (await db_session.execute(select(Tenant))).scalar_one()
    assert group.slug == DEMO_GROUP_SLUG
    memberships = list((await db_session.execute(select(Membership))).scalars())
    assert {m.status for m in memberships} == {MembershipStatus.APPROVED}
    by_user = {m.user_id: m.role_key for m in memberships}
    sign_in = await get_demo_sign_in_user(db_session)
    assert sign_in is not None
    assert sign_in.email == DEMO_SIGN_IN_EMAIL
    assert by_user[sign_in.id] == "admin"
    assert sorted(by_user.values()) == ["admin", "member", "member"]
    assert await get_demo_group_id(db_session, sign_in) == group.id

    assert await _count(db_session, Post) == 6
    assert await _count(db_session, DemoMark) == len(DEMO_USER_EMAILS) + 1
    actions = set((await db_session.execute(select(AuditEvent.action))).scalars())
    assert "demo.seed" in actions


async def test_seed_twice_changes_nothing(demo_on: None, db_session: AsyncSession) -> None:
    await seed_demo(db_session)
    again = await seed_demo(db_session)
    assert again.created is False
    assert await _count(db_session, User) == len(DEMO_USER_EMAILS)
    assert await is_demo_seeded(db_session) is True


async def test_same_seed_same_data(demo_on: None, db_session: AsyncSession) -> None:
    await seed_demo(db_session, seed=7)
    names = [u.display_name for u in await _users(db_session)]
    titles = sorted((await db_session.execute(select(Post.title))).scalars())
    await reset_demo(db_session, seed=7)
    assert [u.display_name for u in await _users(db_session)] == names
    assert sorted((await db_session.execute(select(Post.title))).scalars()) == titles
    await reset_demo(db_session, seed=8)
    assert [u.display_name for u in await _users(db_session)] != names


async def test_sign_in_user_must_be_marked(demo_on: None, db_session: AsyncSession) -> None:
    """Someone who registered demo@example.com on an unseeded site is not the demo user."""
    await create_user(db_session, email=DEMO_SIGN_IN_EMAIL, password="password123!")
    assert await get_demo_sign_in_user(db_session) is None


async def test_demo_group_id_is_none_outside_the_group(
    demo_on: None, db_session: AsyncSession
) -> None:
    await seed_demo(db_session)
    outsider = await create_user(db_session, email="real@sane.test")
    assert await get_demo_group_id(db_session, outsider) is None


# -- wipe ----------------------------------------------------------------------


async def test_wipe_deletes_demo_data_and_nothing_else(
    demo_on: None, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()

    await seed_demo(db_session)
    demo = await get_demo_sign_in_user(db_session)
    assert demo is not None
    demo_group_id = await get_demo_group_id(db_session, demo)
    assert demo_group_id is not None

    # Someone real, with a group, a post and a session of their own.
    real = await create_user(db_session, email="real@sane.test", password="password123!")
    real_group = await create_group(db_session, owner=real, slug="real-home")
    await create_session(db_session, user=real)

    # A visitor signed in as the demo user makes a group of their own...
    visitor_group = await create_group(db_session, owner=demo, slug="visitor-made")
    # ...and one a real person asks to join (so it isn't only demo users').
    shared = await create_group(db_session, owner=demo, slug="shared")
    await request_to_join(db_session, user=real, tenant_id=shared.id)
    # The real person asks to join the demo group too: it's still demo data.
    await request_to_join(db_session, user=real, tenant_id=demo_group_id)
    await create_session(db_session, user=demo)

    # Rows that hang off demo users and groups.
    github = GithubPatCredential(token="ghp_example_1234567890")
    await create_connection(
        db_session, owner=demo, payload=ConnectionCreate(name="mine", credentials=github)
    )
    await create_connection(
        db_session,
        owner=ConnectionOwner.group(visitor_group.id),
        payload=ConnectionCreate(name="group's", credentials=github),
        actor=demo,
    )
    await create_connection(
        db_session, owner=real, payload=ConnectionCreate(name="real one", credentials=github)
    )
    await issue_service_key(
        db_session,
        owner=ServiceKeyOwner.group(visitor_group.id),
        name="k",
        permissions=["group.view"],
    )
    await issue_service_key(
        db_session, owner=ServiceKeyOwner.group(real_group.id), name="k", permissions=["group.view"]
    )
    db_session.add(DemoWidget(tenant_id=visitor_group.id, persona_id="p", name="demo"))
    db_session.add(DemoWidget(tenant_id=real_group.id, persona_id="p", name="real"))
    db_session.add(
        Persona(persona_id="demo-p", tenant_id=demo_group_id, display_name="D", provenance="test")
    )
    await db_session.flush()
    db_session.add(UserActivePersona(user_id=real.id, active_persona_id="demo-p"))
    await db_session.commit()

    scope = await wipe_demo(db_session)
    await db_session.commit()

    assert len(scope.user_ids) == len(DEMO_USER_EMAILS)
    assert scope.group_ids == {demo_group_id, visitor_group.id}

    assert [u.email for u in await _users(db_session)] == ["real@sane.test"]
    slugs = set((await db_session.execute(select(Tenant.slug))).scalars())
    assert slugs == {"real-home", "shared"}
    assert await _count(db_session, Post) == 0
    assert set((await db_session.execute(select(Connection.name))).scalars()) == {"real one"}
    assert set((await db_session.execute(select(ServiceKey.owner_id))).scalars()) == {real_group.id}
    assert set((await db_session.execute(select(DemoWidget.name))).scalars()) == {"real"}
    assert await _count(db_session, Persona) == 0
    assert await _count(db_session, UserActivePersona) == 0
    assert await _count(db_session, DemoMark) == 0
    sessions = list((await db_session.execute(select(Session))).scalars())
    assert [s.user_id for s in sessions] == [real.id]
    # The shared group keeps the real person's (pending) membership only.
    remaining = list((await db_session.execute(select(Membership.user_id))).scalars())
    assert sorted(remaining) == sorted([real.id, real.id])
    assert await is_demo_seeded(db_session) is False
    actions = list((await db_session.execute(select(AuditEvent.action))).scalars())
    assert "demo.wipe" in actions
    crypto.reset_cache()


async def test_wipe_with_nothing_seeded_is_harmless(
    demo_on: None, db_session: AsyncSession
) -> None:
    real = await create_user(db_session, email="real@sane.test")
    await create_group(db_session, owner=real, slug="real-home")
    scope = await wipe_demo(db_session)
    assert scope == DemoScope(user_ids=frozenset(), group_ids=frozenset())
    assert await _count(db_session, User) == 1
    assert await _count(db_session, Tenant) == 1


async def test_scope_without_demo_users_is_only_marked_groups(
    demo_on: None, db_session: AsyncSession
) -> None:
    real = await create_user(db_session, email="real@sane.test")
    group = await create_group(db_session, owner=real, slug="marked")
    db_session.add(DemoMark(kind="group", target_id=group.id))
    await db_session.flush()
    assert await demo_scope(db_session) == DemoScope(
        user_ids=frozenset(), group_ids=frozenset({group.id})
    )


async def test_reset_wipes_then_reseeds(demo_on: None, db_session: AsyncSession) -> None:
    await seed_demo(db_session)
    first = await get_demo_sign_in_user(db_session)
    assert first is not None
    first_id = first.id
    result = await reset_demo(db_session)
    assert result.created is True
    again = await get_demo_sign_in_user(db_session)
    assert again is not None
    assert again.id != first_id
    assert await _count(db_session, User) == len(DEMO_USER_EMAILS)
    assert await _count(db_session, Tenant) == 1


# -- app seeders -----------------------------------------------------------------


async def test_app_seeders_seed_in_order_and_wipe_in_reverse(
    demo_on: None, db_session: AsyncSession
) -> None:
    calls: list[str] = []
    contexts: list[DemoContext] = []
    scopes: list[DemoScope] = []

    def seeder(name: str):
        async def seed(db: AsyncSession, ctx: DemoContext) -> None:
            calls.append(f"seed:{name}")
            contexts.append(ctx)
            db.add(DemoWidget(tenant_id=ctx.group.id, persona_id=ctx.owner.id, name=name))

        async def wipe(db: AsyncSession, scope: DemoScope) -> None:
            calls.append(f"wipe:{name}")
            scopes.append(scope)

        return seed, wipe

    seed_a, wipe_a = seeder("a")
    seed_b, _ = seeder("b")
    register_demo_seeder("app-a", seed_a, wipe=wipe_a)
    register_demo_seeder("app-b", seed_b)
    second, _ = seeder("c")
    register_demo_seeder("app-c", second, wipe=wipe_a)

    result = await seed_demo(db_session, seed=11)
    assert result.seeders == ("app-a", "app-b", "app-c")
    assert calls == ["seed:a", "seed:b", "seed:c"]
    ctx = contexts[0]
    assert ctx.seed == 11
    assert ctx.owner.email == DEMO_SIGN_IN_EMAIL
    assert len(ctx.users) == len(DEMO_USER_EMAILS)
    assert ctx.group.slug == DEMO_GROUP_SLUG
    assert await _count(db_session, DemoWidget) == 3

    calls.clear()
    await wipe_demo(db_session)
    assert calls == ["wipe:a", "wipe:a"]  # app-c then app-a; app-b has no wipe
    assert scopes[0].group_ids == {ctx.group.id}
    assert len(scopes[0].user_ids) == len(DEMO_USER_EMAILS)
    # Group-owned rows on Sane's metadata go without an app wipe.
    assert await _count(db_session, DemoWidget) == 0


def test_mark_repr() -> None:
    assert repr(DemoMark(kind="user", target_id="u1")) == "<DemoMark user:u1>"
