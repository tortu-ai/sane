"""Unit tests for sane_core.registry.service — fetch_manifest + CRUD."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.registry import service
from sane_core.registry.models import AppStatus, AppType, RegisteredApp

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

VALID_MANIFEST = {
    "id": "open-parcels",
    "name": "Open Parcels",
    "version": "1.0.0",
    "type": "sane-app",
    "base_url": "https://openparcels.example.com",
    "capabilities": ["content", "analytics"],
    "nav": [
        {"label": "Dashboard", "path": "/dashboard", "icon": "layout-dashboard"},
    ],
    "sane_api": {
        "base": "/api/v1/sane",
        "health": "/api/v1/health",
    },
    "required_connections": [],
    "auth": {
        "type": "sane-sso",
        "public_key_endpoint": "https://sane.example.com/.well-known/sane-public-key",
    },
}


def _mock_client(handler) -> httpx.AsyncClient:
    """Return an AsyncClient that routes all requests through the given handler."""
    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport, timeout=service.FETCH_TIMEOUT_SECONDS)


async def _make_user(db_session: AsyncSession, email: str = "ops@example.com"):
    user = await create_user(db_session, email=email, password="password123!")
    await db_session.commit()
    return user


# ---------------------------------------------------------------------------
# fetch_manifest — happy path + failure modes
# ---------------------------------------------------------------------------


async def test_fetch_manifest_parses_valid_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == service.MANIFEST_PATH
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        manifest = await service.fetch_manifest("https://openparcels.example.com", client=client)
    assert manifest.id == "open-parcels"
    assert manifest.type == AppType.SANE_APP
    assert str(manifest.base_url) == "https://openparcels.example.com/"
    assert manifest.auth.type == "sane-sso"


async def test_fetch_manifest_strips_trailing_slash() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        await service.fetch_manifest("https://openparcels.example.com/", client=client)
    assert calls[0] == "https://openparcels.example.com/.well-known/sane-manifest.json"


async def test_fetch_manifest_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="not found")

    async with _mock_client(handler) as client:
        with pytest.raises(service.ManifestFetchError, match="HTTP 404"):
            await service.fetch_manifest("https://gone.example.com", client=client)


async def test_fetch_manifest_raises_on_connection_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    async with _mock_client(handler) as client:
        with pytest.raises(service.ManifestFetchError, match="Could not reach"):
            await service.fetch_manifest("https://unreachable.example.com", client=client)


async def test_fetch_manifest_raises_on_non_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>oops</html>")

    async with _mock_client(handler) as client:
        with pytest.raises(service.ManifestFetchError, match="not valid JSON"):
            await service.fetch_manifest("https://bad.example.com", client=client)


async def test_fetch_manifest_raises_on_missing_required_field() -> None:
    incomplete = dict(VALID_MANIFEST)
    del incomplete["auth"]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=incomplete)

    async with _mock_client(handler) as client:
        with pytest.raises(service.ManifestFetchError, match="validation"):
            await service.fetch_manifest("https://missing.example.com", client=client)


async def test_fetch_manifest_raises_on_invalid_id_pattern() -> None:
    bad = dict(VALID_MANIFEST)
    bad["id"] = "Open Parcels"  # spaces + caps — not allowed

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=bad)

    async with _mock_client(handler) as client:
        with pytest.raises(service.ManifestFetchError, match="validation"):
            await service.fetch_manifest("https://x.example.com", client=client)


async def test_fetch_manifest_without_explicit_client_works() -> None:
    """Smoke: if called without a client, the service creates + disposes one.

    We can't easily assert on the real network here, so just verify the
    error path when pointed at a guaranteed-unreachable URL (RFC 2606).
    """
    with pytest.raises(service.ManifestFetchError):
        # .invalid is a reserved TLD — never resolves
        await service.fetch_manifest("https://never-resolves.invalid")


# ---------------------------------------------------------------------------
# register_app / list / get / remove
# ---------------------------------------------------------------------------


async def test_register_app_persists_normalized_record(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        app = await service.register_app(
            db_session,
            owner=user,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
    await db_session.commit()

    assert app.manifest_id == "open-parcels"
    assert app.base_url == "https://openparcels.example.com"  # stripped slash
    assert app.app_type == AppType.SANE_APP
    assert app.status == AppStatus.UNKNOWN
    assert app.manifest["name"] == "Open Parcels"
    assert app.owner_id == user.id


async def test_register_app_duplicate_manifest_id_raises(
    db_session: AsyncSession,
) -> None:
    """Re-registering the same manifest id triggers IntegrityError (unique)."""
    user = await _make_user(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        await service.register_app(
            db_session,
            owner=user,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
        await db_session.commit()

        with pytest.raises(IntegrityError):
            await service.register_app(
                db_session,
                owner=user,
                base_url="https://openparcels.example.com",
                http_client=client,
            )
            await db_session.commit()


async def test_list_apps_returns_only_owners(db_session: AsyncSession) -> None:
    alice = await _make_user(db_session, email="alice@example.com")
    bob = await _make_user(db_session, email="bob@example.com")

    def handler_alice(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    def handler_bob(request: httpx.Request) -> httpx.Response:
        m = dict(VALID_MANIFEST)
        m["id"] = "bobs-blog"
        m["base_url"] = "https://bob.example.com"
        return httpx.Response(200, json=m)

    async with _mock_client(handler_alice) as client:
        await service.register_app(
            db_session,
            owner=alice,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
    async with _mock_client(handler_bob) as client:
        await service.register_app(
            db_session, owner=bob, base_url="https://bob.example.com", http_client=client
        )
    await db_session.commit()

    alice_list = await service.list_apps(db_session, owner=alice)
    bob_list = await service.list_apps(db_session, owner=bob)
    assert len(alice_list) == 1
    assert len(bob_list) == 1
    assert alice_list[0].manifest_id == "open-parcels"
    assert bob_list[0].manifest_id == "bobs-blog"


async def test_get_app_returns_none_for_other_owner(db_session: AsyncSession) -> None:
    alice = await _make_user(db_session, email="alice@example.com")
    bob = await _make_user(db_session, email="bob@example.com")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        a = await service.register_app(
            db_session,
            owner=alice,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
    await db_session.commit()

    # Bob can't see Alice's app by id
    assert await service.get_app(db_session, owner=bob, app_id=a.id) is None
    # Alice can
    assert await service.get_app(db_session, owner=alice, app_id=a.id) is not None


async def test_remove_app_deletes_row(db_session: AsyncSession) -> None:
    user = await _make_user(db_session)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=VALID_MANIFEST)

    async with _mock_client(handler) as client:
        a = await service.register_app(
            db_session,
            owner=user,
            base_url="https://openparcels.example.com",
            http_client=client,
        )
    await db_session.commit()

    await service.remove_app(db_session, owner=user, app=a)
    await db_session.commit()
    assert await service.get_app(db_session, owner=user, app_id=a.id) is None


def test_normalize_base_url_strips_trailing_slashes() -> None:
    assert service._normalize_base_url("https://x.example.com/") == "https://x.example.com"
    assert service._normalize_base_url("https://x.example.com") == "https://x.example.com"
    assert service._normalize_base_url("https://x.example.com///") == "https://x.example.com"


def test_registered_app_repr_includes_identity() -> None:
    """__repr__ should be informative without leaking secrets (none here to leak)."""
    app = RegisteredApp(
        id="abc-123",
        owner_id="u-1",
        manifest_id="open-parcels",
        name="Open Parcels",
        base_url="https://op.example.com",
        app_type=AppType.SANE_APP,
        manifest={},
        status=AppStatus.HEALTHY,
    )
    text = repr(app)
    assert "open-parcels" in text
    assert "op.example.com" in text
    assert "healthy" in text
