"""H2 regression: the registry can't be used to read internal URLs.

Registration fetched any user-supplied URL (following redirects), echoed the
fetched body in validation errors, stored the manifest's own ``base_url``,
and the poller then fetched ``base_url + health`` every few minutes and kept
up to 500 characters of the response in ``last_error`` for the owner to read.
"""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.auth.service import create_user
from sane_core.net import UnsafeURLError, check_outbound_url
from sane_core.registry import poller, service
from sane_core.registry.models import AppStatus, AppType, RegisteredApp

from .test_registry_service import VALID_MANIFEST

pytestmark = pytest.mark.asvs("V5.3.2")

SECRET = "AKIA-not-a-real-key-but-pretend"


@pytest.fixture
def guard_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Turn the private-address check on (tests default it off)."""
    monkeypatch.setenv("REGISTRY_ALLOW_PRIVATE_URLS", "false")


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/",
        "http://localhost/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://0.0.0.0/",
        "file:///etc/passwd",
        "http://user:pw@93.184.215.14/",
    ],
)
async def test_guard_refuses_internal_and_odd_urls(guard_on, url: str) -> None:
    with pytest.raises(UnsafeURLError):
        await check_outbound_url(url)


async def test_guard_allows_public_ip(guard_on) -> None:
    await check_outbound_url("https://93.184.215.14/")


async def test_fetch_manifest_refuses_metadata_address(guard_on) -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("must not be fetched")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(service.ManifestFetchError):
            await service.fetch_manifest("http://169.254.169.254", client=client)


async def test_fetch_manifest_does_not_follow_redirects() -> None:
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(str(request.url))
        return httpx.Response(302, headers={"Location": "http://169.254.169.254/"})

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=True
    ) as client:
        with pytest.raises(service.ManifestFetchError, match="redirect"):
            await service.fetch_manifest("https://ok.example.com", client=client)
    assert len(hits) == 1


async def test_validation_error_does_not_echo_body() -> None:
    body = {**VALID_MANIFEST, "id": SECRET, "type": SECRET}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(service.ManifestFetchError) as info:
            await service.fetch_manifest("https://ok.example.com", client=client)
    assert SECRET not in str(info.value)


async def test_register_stores_the_url_the_user_gave(db_session: AsyncSession) -> None:
    user = await create_user(db_session, email="ops@example.com", password="password123!")
    manifest = {**VALID_MANIFEST, "base_url": "http://169.254.169.254"}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=manifest)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        app = await service.register_app(
            db_session, owner=user, base_url="https://ok.example.com/", http_client=client
        )
    assert app.base_url == "https://ok.example.com"


def _app(health: str, base: str = "https://ok.example.com") -> RegisteredApp:
    return RegisteredApp(
        owner_id="u",
        manifest_id="m",
        name="n",
        base_url=base,
        app_type=AppType.SANE_APP,
        manifest={"sane_api": {"health": health}},
        status=AppStatus.UNKNOWN,
    )


@pytest.mark.parametrize("health", ["@169.254.169.254/x", "//169.254.169.254/x", "x", ""])
def test_health_path_cannot_change_host(health: str) -> None:
    url = poller._health_url(_app(health))
    assert url == "https://ok.example.com/api/v1/health"


async def test_poller_never_stores_the_response_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "nope", "leak": SECRET})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok, error = await poller._poll_app(client, _app("/api/v1/health"))
    assert ok is False
    assert SECRET not in (error or "")


async def test_poller_refuses_internal_base_url(guard_on) -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("must not be fetched")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ok, _ = await poller._poll_app(
            client, _app("/latest/meta-data/", base="http://169.254.169.254")
        )
    assert ok is False
