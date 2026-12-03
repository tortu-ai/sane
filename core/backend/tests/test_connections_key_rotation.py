"""Connection keys from config, key versions, rotation, and owner kinds."""

from __future__ import annotations

import json

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.config import Settings, get_settings, parse_connection_keys
from sane_core.connections import crypto, service
from sane_core.connections.models import Connection, OwnerKind
from sane_core.connections.schemas import ConnectionCreate, ConnectionUpdate, GithubPatCredential
from sane_core.connections.service import ConnectionOwner, UnknownOwnerError
from sane_core.tenancy.models import Tenant

KEY1 = Fernet.generate_key().decode()
KEY2 = Fernet.generate_key().decode()
KEY3 = Fernet.generate_key().decode()


def _use_keys(monkeypatch: pytest.MonkeyPatch, master: str, extra: str = "") -> None:
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", master)
    monkeypatch.setenv("CONNECTIONS_KEYS", extra)
    get_settings.cache_clear()
    crypto.reset_cache()


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch):
    _use_keys(monkeypatch, KEY1)
    yield
    crypto.reset_cache()


def _payload(name: str = "gh", token: str = "ghp_secret_value") -> ConnectionCreate:  # noqa: S107
    return ConnectionCreate(name=name, credentials=GithubPatCredential(token=token))


# -- config --------------------------------------------------------------------


def test_parse_connection_keys() -> None:
    assert parse_connection_keys("") == {}
    assert parse_connection_keys(f" 2:{KEY2} , 3:{KEY3},") == {2: KEY2, 3: KEY3}


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (KEY2, "must look like"),
        (f"0:{KEY2}", "must look like"),
        (f"two:{KEY2}", "must look like"),
        (f"2:{KEY2},2:{KEY3}", "twice"),
        ("2:not-a-key", "not a valid Fernet key"),
    ],
)
def test_bad_connection_keys_are_refused(raw: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_connection_keys(raw)


def test_production_starts_with_only_connections_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    _use_keys(monkeypatch, "", f"2:{KEY2}")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.connection_keys == {2: KEY2}


def test_production_still_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    _use_keys(monkeypatch, "", "")
    with pytest.raises(Exception, match="CONNECTIONS_MASTER_KEY is required"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_version_one_is_the_master_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_keys(monkeypatch, KEY1, f"1:{KEY2}")
    with pytest.raises(Exception, match="Key version 1 is CONNECTIONS_MASTER_KEY"):
        Settings(_env_file=None)  # type: ignore[call-arg]
    _use_keys(monkeypatch, KEY1, f"2:{KEY2}")
    assert Settings(_env_file=None).connection_keys == {1: KEY1, 2: KEY2}  # type: ignore[call-arg]


def test_a_startup_error_never_prints_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_keys(monkeypatch, KEY1, f"2:{KEY2},3:{KEY3[:-4]}")
    with pytest.raises(Exception, match="version 3 is not a valid") as err:
        Settings(_env_file=None)  # type: ignore[call-arg]
    assert KEY2 not in str(err.value)
    assert KEY3[:-4] not in str(err.value)


# -- crypto --------------------------------------------------------------------


def test_the_highest_version_encrypts_and_each_version_decrypts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, old_version = crypto.encrypt_versioned("secret")
    assert (old_version, crypto.current_key_version()) == (1, 1)

    _use_keys(monkeypatch, KEY1, f"3:{KEY3},2:{KEY2}")
    new, new_version = crypto.encrypt_versioned("secret")
    assert new_version == crypto.current_key_version() == 3
    assert crypto.decrypt(old, 1) == crypto.decrypt(new, 3) == "secret"
    assert crypto.decrypt(old) == "secret"  # no version: any configured key
    with pytest.raises(crypto.CredentialTamperError):
        crypto.decrypt(old, 2)  # the wrong key for this secret

    rotated, version = crypto.reencrypt(old, 1)
    assert version == 3 and crypto.decrypt(rotated, 3) == "secret"


def test_a_removed_key_version_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    cipher = crypto.encrypt("secret")
    _use_keys(monkeypatch, "", f"2:{KEY2}")
    with pytest.raises(crypto.KeyVersionMissingError, match="key version 1"):
        crypto.decrypt(cipher, 1)


def test_no_key_at_all(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_keys(monkeypatch, "")
    assert crypto.is_configured() is False
    with pytest.raises(crypto.MasterKeyMissingError):
        crypto.current_key_version()


# -- owners --------------------------------------------------------------------


async def test_user_group_and_app_owners_each_see_their_own(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="ops@example.com", password="password123!")
    group = Tenant(slug="family")
    db_session.add(group)
    await db_session.flush()

    mine = await service.create_connection(db_session, owner=user, payload=_payload())
    ours = await service.create_connection(
        db_session, owner=ConnectionOwner.group(group.id), payload=_payload()
    )
    apps = await service.create_connection(
        db_session, owner=ConnectionOwner.app("bugout"), payload=_payload()
    )
    await db_session.commit()

    assert (mine.owner_kind, mine.owner_id) == (OwnerKind.USER, user.id)
    assert (ours.owner_kind, ours.owner_id) == (OwnerKind.GROUP, group.id)
    assert (apps.owner_kind, apps.owner_id) == (OwnerKind.APP, "bugout")
    assert [c.id for c in await service.list_connections(db_session, owner=user)] == [mine.id]
    assert [
        c.id
        for c in await service.list_connections(db_session, owner=ConnectionOwner.user(user.id))
    ] == [mine.id]
    assert await service.get_connection(
        db_session, owner=ConnectionOwner.group(group.id), connection_id=ours.id
    )
    assert (
        await service.get_connection(
            db_session, owner=ConnectionOwner.app("other"), connection_id=apps.id
        )
        is None
    )
    assert await service.get_connection(db_session, owner=user, connection_id=ours.id) is None

    await db_session.refresh(mine)
    await db_session.refresh(ours)
    assert mine.owner is not None and mine.owner.id == user.id
    assert ours.owner is None
    assert "group:" in repr(ours) and str(ConnectionOwner.app("x")) == "app:x"

    await service.update_connection(
        db_session,
        owner=ConnectionOwner.app("bugout"),
        connection=apps,
        payload=ConnectionUpdate(name="b"),
    )
    await service.delete_connection(
        db_session, owner=ConnectionOwner.app("bugout"), connection=apps
    )


@pytest.mark.parametrize(
    "owner",
    [ConnectionOwner.user("nobody"), ConnectionOwner.group("nowhere"), ConnectionOwner.app(" ")],
)
async def test_an_unknown_owner_is_refused(
    db_session: AsyncSession, owner: ConnectionOwner
) -> None:
    with pytest.raises(UnknownOwnerError):
        await service.create_connection(db_session, owner=owner, payload=_payload())


# -- rotation ------------------------------------------------------------------


async def test_rotation_re_encrypts_old_secrets(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_user(db_session, email="ops@example.com", password="password123!")
    old = [
        await service.create_connection(
            db_session, owner=user, payload=_payload(f"c{i}", f"token-value-{i}")
        )
        for i in range(3)
    ]
    await db_session.commit()
    assert {c.key_version for c in old} == {1}

    _use_keys(monkeypatch, KEY1, f"2:{KEY2}")
    newer = await service.create_connection(
        db_session, owner=user, payload=_payload("new", "token-value-new")
    )
    assert newer.key_version == 2
    # A row encrypted with a key nobody has any more can't be rotated.
    broken = Connection(
        owner_id=user.id,
        provider_type=newer.provider_type,
        name="broken",
        encrypted_credentials=Fernet(Fernet.generate_key()).encrypt(b"{}").decode(),
        key_version=1,
    )
    db_session.add(broken)
    await db_session.flush()

    result = await service.rotate_connection_keys(db_session, batch_size=2)
    assert (result.current_version, result.rotated, result.failed) == (2, 3, [broken.id])
    for i, connection in enumerate(old):
        assert connection.key_version == 2
        assert await service.reveal_credentials_for_delegation(connection) == {
            "type": "github-pat",
            "token": f"token-value-{i}",
        }

    # Once nothing uses version 1, its key can go.
    _use_keys(monkeypatch, "", f"2:{KEY2}")
    assert json.loads(crypto.decrypt(old[0].encrypted_credentials, 2))["token"] == "token-value-0"
    again = await service.rotate_connection_keys(db_session)
    assert (again.rotated, again.failed) == (0, [broken.id])


async def test_updating_credentials_uses_the_current_key(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await create_user(db_session, email="ops@example.com", password="password123!")
    connection = await service.create_connection(db_session, owner=user, payload=_payload())
    _use_keys(monkeypatch, KEY1, f"2:{KEY2}")
    await service.update_connection(
        db_session,
        owner=user,
        connection=connection,
        payload=ConnectionUpdate(credentials=GithubPatCredential(token="ghp_new_value_123")),
    )
    assert connection.key_version == 2
    assert (
        json.loads(crypto.decrypt(connection.encrypted_credentials, 2))["token"]
        == "ghp_new_value_123"
    )


# -- CLI -----------------------------------------------------------------------


async def test_cli_rotate_keys(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import argparse  # noqa: PLC0415

    from sane_core.cli.__main__ import main  # noqa: PLC0415
    from sane_core.cli.connections import _run_rotate  # noqa: PLC0415
    from sane_core.database import reset_engine  # noqa: PLC0415

    user = await create_user(db_session, email="ops@example.com", password="password123!")
    await service.create_connection(db_session, owner=user, payload=_payload())
    await db_session.commit()
    _use_keys(monkeypatch, KEY1, f"2:{KEY2}")
    try:
        assert await _run_rotate(argparse.Namespace()) == 0
        assert "Re-encrypted 1 connection(s) with key version 2." in capsys.readouterr().out

        _use_keys(monkeypatch, "", f"3:{KEY3}")  # version 2 dropped too early
        assert await _run_rotate(argparse.Namespace()) == 1
        assert "could not be decrypted" in capsys.readouterr().err
    finally:
        await reset_engine()
    with pytest.raises(SystemExit):
        main(["connections"])  # a subcommand is required
