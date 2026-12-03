"""The audit log: append-only rows, secret-free details, and who wrote them."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.access import AccessRegistry, reset_access_registry
from sane_core.audit import (
    MAX_DETAILS_CHARS,
    AuditDetailsTooLargeError,
    AuditEvent,
    AuditLogIsAppendOnlyError,
    clean_details,
    record_audit,
    request_id_var,
)
from sane_core.auth.service import create_user
from sane_core.config import get_settings
from sane_core.connections import crypto, service
from sane_core.connections.schemas import ConnectionCreate, ConnectionUpdate, GithubPatCredential
from sane_core.connections.service import ConnectionOwner
from sane_core.service_keys import (
    ServiceKeyOwner,
    check_service_permission,
    issue_service_key,
    revoke_service_key,
)
from sane_core.tenancy.models import Tenant
from sane_core.users import soft_delete_user, update_profile


@pytest.fixture(autouse=True)
def _setup(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()
    registry = AccessRegistry.with_sane_defaults()
    registry.add_permission("helm.sync", owner="helm")
    reset_access_registry(registry)
    yield
    reset_access_registry()
    crypto.reset_cache()


async def _events(db: AsyncSession) -> list[AuditEvent]:
    return list((await db.execute(select(AuditEvent).order_by(AuditEvent.occurred_at))).scalars())


def test_clean_details_drops_secret_looking_keys() -> None:
    assert clean_details(None) is None
    assert clean_details({}) is None
    cleaned = clean_details(
        {
            "name": "gh",
            "password": "p",
            "nested": {"api_key": "k", "Token": "t", "kept": [1, {"secret": "s"}]},
            "key": "k",
            "key_version": 2,
            "tags": {"b", "a"},
            "when": object.__new__(object),
        }
    )
    assert cleaned is not None
    assert cleaned["name"] == "gh" and cleaned["key_version"] == 2
    assert cleaned["nested"] == {"kept": [1, {}]}
    assert cleaned["tags"] == ["a", "b"]
    assert isinstance(cleaned["when"], str)
    assert cleaned["redacted"] == ["Token", "api_key", "key", "password", "secret"]


def test_clean_details_refuses_big_details() -> None:
    with pytest.raises(AuditDetailsTooLargeError):
        clean_details({"blob": "x" * MAX_DETAILS_CHARS})


async def test_record_audit_writes_who_what_where_and_when(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="a@example.com", password="x" * 12)
    token = request_id_var.set("req-123")
    try:
        event = await record_audit(
            db_session,
            action="thing.do",
            actor=user,
            acting_as=("persona", "p-1"),
            tenant_id="t-1",
            target_kind="thing",
            target_id="th-1",
            details={"size": 3},
        )
    finally:
        request_id_var.reset(token)
    assert (event.actor_kind, event.actor_id) == ("user", user.id)
    assert (event.acting_as_kind, event.acting_as_id) == ("persona", "p-1")
    assert (event.tenant_id, event.target_kind, event.target_id) == ("t-1", "thing", "th-1")
    assert (event.request_id, event.details) == ("req-123", {"size": 3})
    assert event.occurred_at is not None
    assert "thing.do" in repr(event)

    system = await record_audit(db_session, action="sweep.run", request_id="explicit")
    assert (system.actor_kind, system.actor_id, system.request_id) == ("system", None, "explicit")


async def test_audit_rows_cannot_be_changed_or_deleted(db_session: AsyncSession) -> None:
    event = await record_audit(db_session, action="thing.do")
    event.action = "thing.undo"
    with pytest.raises(AuditLogIsAppendOnlyError, match="can't be changed"):
        await db_session.flush()
    await db_session.rollback()

    event = await record_audit(db_session, action="thing.do")
    await db_session.delete(event)
    with pytest.raises(AuditLogIsAppendOnlyError, match="can't be deleted"):
        await db_session.flush()


async def test_user_changes_are_audited(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="a@example.com", password="x" * 12)
    admin = await create_user(db_session, email="root@example.com", password="x" * 12)
    await update_profile(db_session, user, display_name="Pat", preferred_language="fr")
    await update_profile(db_session, user, display_name="Pat")  # no change, no event
    await soft_delete_user(db_session, user, actor=admin)

    profile, deleted = await _events(db_session)
    assert (profile.action, profile.actor_id, profile.target_id) == (
        "user.profile.update",
        user.id,
        user.id,
    )
    assert profile.details == {"fields": ["display_name", "preferred_language"]}
    assert (deleted.action, deleted.actor_id) == ("user.delete", admin.id)
    assert deleted.details == {"sessions_ended": 0, "invites_revoked": 0}


async def test_connection_changes_are_audited_without_secrets(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="a@example.com", password="x" * 12)
    group = Tenant(slug="family")
    db_session.add(group)
    await db_session.flush()
    secret = "ghp_super_secret_value"
    payload = ConnectionCreate(name="gh", credentials=GithubPatCredential(token=secret))

    mine = await service.create_connection(db_session, owner=user, payload=payload)
    ours = await service.create_connection(
        db_session, owner=ConnectionOwner.group(group.id), payload=payload, actor=user
    )
    await service.update_connection(
        db_session,
        owner=user,
        connection=mine,
        payload=ConnectionUpdate(
            name="gh2", credentials=GithubPatCredential(token="ghp_another_secret")
        ),
    )
    await service.delete_connection(db_session, owner=user, connection=mine)
    await service.rotate_connection_keys(db_session)

    events = await _events(db_session)
    assert [e.action for e in events] == [
        "connection.create",
        "connection.create",
        "connection.update",
        "connection.delete",
        "connections.rotate_keys",
    ]
    created, group_created, updated, _deleted, rotated = events
    assert (created.actor_id, created.tenant_id, created.target_id) == (user.id, None, mine.id)
    assert created.details == {
        "owner": f"user:{user.id}",
        "provider_type": "github-pat",
        "name": "gh",
    }
    assert (group_created.actor_id, group_created.tenant_id) == (user.id, group.id)
    assert group_created.target_id == ours.id
    assert updated.details["fields"] == ["name", "credentials"]
    assert rotated.actor_kind == "system"
    assert rotated.details == {"key_version": 1, "rotated": 0, "failed": 0}
    for event in events:
        assert secret not in repr(event.details)
        assert "ghp_another_secret" not in repr(event.details)


async def test_service_key_changes_and_key_actors_are_audited(db_session: AsyncSession) -> None:
    admin = await create_user(db_session, email="root@example.com", password="x" * 12)
    group = Tenant(slug="family")
    db_session.add(group)
    await db_session.flush()
    helm = ServiceKeyOwner.app("helm")

    issued = await issue_service_key(
        db_session, owner=helm, name="sync", permissions=["helm.sync"], created_by=admin
    )
    group_key = await issue_service_key(
        db_session, owner=ServiceKeyOwner.group(group.id), name="g", permissions=["group.view"]
    )
    await revoke_service_key(db_session, owner=helm, key_id=issued.key.id, revoked_by=admin)
    await revoke_service_key(db_session, owner=helm, key_id=issued.key.id)  # already: no event

    principal = check_service_permission(group_key.key, permission="group.view", tenant_id=None)
    by_key = await record_audit(db_session, action="thing.sync", actor=principal)

    issue, group_issue, revoke, used = await _events(db_session)
    assert (issue.action, issue.actor_id, issue.target_id) == (
        "service_key.issue",
        admin.id,
        issued.key.id,
    )
    assert issue.details["permissions"] == ["helm.sync"]
    assert issue.details["prefix"] == issued.key.prefix
    assert issued.raw_key not in repr(issue.details)
    assert (group_issue.actor_kind, group_issue.tenant_id) == ("system", group.id)
    assert (revoke.action, revoke.actor_id) == ("service_key.revoke", admin.id)
    assert used is by_key
    assert (used.actor_kind, used.actor_id) == ("service_key", group_key.key.id)
    assert (used.acting_as_kind, used.acting_as_id, used.tenant_id) == ("group", group.id, group.id)
