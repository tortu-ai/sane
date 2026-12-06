"""The permission and role registry refuses clashes and says who owns the name."""

from __future__ import annotations

import pytest

from sane_core.access import (
    SANE_PERMISSIONS,
    AccessClashError,
    AccessRegistry,
    get_access_registry,
    reset_access_registry,
)


def test_sane_defaults() -> None:
    registry = AccessRegistry.with_sane_defaults()
    assert {r.key for r in registry.roles} == {"admin", "member", "viewer"}
    assert registry.role_permissions("admin") == frozenset(SANE_PERMISSIONS)
    assert registry.role_permissions("viewer") == frozenset({"group.view"})
    assert registry.role("member").label_key == "sane.role.member"
    assert {p.key for p in registry.permissions} == set(SANE_PERMISSIONS)
    assert registry.allow_group_overrides is False


def test_app_roles_use_their_prefix() -> None:
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("bugout.landmarks.edit", owner="bugout")
    registry.add_role(
        "bugout.responder", owner="bugout", permissions=("group.view", "bugout.landmarks.edit")
    )
    assert registry.role_permissions("bugout.responder") == {
        "group.view",
        "bugout.landmarks.edit",
    }
    assert registry.role("bugout.responder").label_key == "bugout.role.bugout.responder"


def test_registering_the_same_thing_twice_is_fine() -> None:
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("bugout.x", owner="bugout")
    registry.add_permission("bugout.x", owner="bugout")
    registry.add_role("bugout.r", owner="bugout", permissions=["bugout.x"])
    registry.add_role("bugout.r", owner="bugout", permissions=["bugout.x"])
    assert registry.has_role("bugout.r")


def test_clash_names_the_owner() -> None:
    registry = AccessRegistry.with_sane_defaults()
    with pytest.raises(AccessClashError, match="already defined by 'sane'"):
        registry.add_role("admin", owner="sane", permissions=["group.view"])
    with pytest.raises(AccessClashError, match="already defined by 'sane'"):
        registry.add_permission("group.view", owner="sane", label_key="other")


def test_app_cannot_take_a_plain_or_foreign_name() -> None:
    registry = AccessRegistry.with_sane_defaults()
    with pytest.raises(AccessClashError, match=r"must start with 'bugout\.'"):
        registry.add_role("admin", owner="bugout", permissions=[])
    with pytest.raises(AccessClashError, match=r"must start with 'bugout\.'"):
        registry.add_permission("stax.pay", owner="bugout")


@pytest.mark.parametrize("bad", ["", " admin", "two words"])
def test_bad_names(bad: str) -> None:
    with pytest.raises(AccessClashError, match="not a valid name"):
        AccessRegistry().add_permission(bad, owner="sane")


def test_role_needs_registered_permissions() -> None:
    registry = AccessRegistry.with_sane_defaults()
    with pytest.raises(AccessClashError, match=r"aren't registered: bugout\.nope"):
        registry.add_role("bugout.r", owner="bugout", permissions=["bugout.nope"])


def test_unknown_role() -> None:
    with pytest.raises(AccessClashError, match="isn't registered"):
        AccessRegistry().role("ghost")


def test_install_registry_is_shared_and_resettable() -> None:
    reset_access_registry()
    first = get_access_registry()
    assert get_access_registry() is first
    mine = AccessRegistry.with_sane_defaults(allow_group_overrides=True)
    reset_access_registry(mine)
    assert get_access_registry() is mine
    reset_access_registry()


def test_plugin_grants_its_own_permissions_to_sane_roles() -> None:
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("mail.read", owner="mail")
    registry.add_permission("mail.manage", owner="mail")
    registry.grant("admin", ["mail.read", "mail.manage"], owner="mail")
    registry.grant("member", ["mail.read"], owner="mail")
    registry.grant("member", ["mail.read"], owner="mail")  # again: no-op
    assert {"mail.read", "mail.manage"} <= registry.role_permissions("admin")
    assert "group.edit" in registry.role_permissions("admin")
    assert registry.role_permissions("member") == frozenset(
        {"group.view", "members.view", "mail.read"}
    )
    assert registry.role("member").owner == "sane"


def test_grant_refuses_someone_elses_or_unknown_permissions() -> None:
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("mail.read", owner="mail")
    with pytest.raises(AccessClashError, match="belongs to 'mail'"):
        registry.grant("member", ["mail.read"], owner="costs")
    with pytest.raises(AccessClashError, match="belongs to 'sane'"):
        registry.grant("viewer", ["members.manage"], owner="mail")
    with pytest.raises(AccessClashError, match="isn't registered"):
        registry.grant("member", ["mail.send"], owner="mail")
    with pytest.raises(AccessClashError, match="isn't registered"):
        registry.grant("owner", ["mail.read"], owner="mail")
    assert registry.role_permissions("member") == frozenset({"group.view", "members.view"})
