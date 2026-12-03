"""Secure defaults: CSRF origin check, security headers, production origin rules."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from sane_core.config import Settings, get_settings
from sane_core.render import STRICT_CSP, SecurityHeadersMiddleware
from sane_core.security import OriginCheckMiddleware

LOGIN = "/api/v1/auth/login"
BAD_LOGIN = {"email": "nobody@example.com", "password": "wrong-password-123"}
FRONTEND = "http://localhost:3000"  # ALLOWED_ORIGINS in the test env


# ---------------------------------------------------------------------------
# CSRF origin check
# ---------------------------------------------------------------------------


async def _post(client: AsyncClient, headers: dict[str, str]):
    return await client.post(LOGIN, json=BAD_LOGIN, headers=headers)


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "garbage"},
        {"Origin": "http://localhost:3001"},
        {"Referer": "https://evil.example/page?x=1"},
        {"Referer": "not a url"},
    ],
)
async def test_unsafe_request_from_another_origin_is_refused(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    resp = await _post(client, headers)
    assert resp.status_code == 403
    body = resp.json()
    assert body["error"] == "csrf_failed"
    assert body["trace_id"]
    assert resp.headers["content-security-policy"] == STRICT_CSP


@pytest.mark.parametrize(
    "headers",
    [
        {},  # non-browser client
        {"Origin": FRONTEND},
        {"Origin": FRONTEND.upper()},
        {"Referer": f"{FRONTEND}/login"},
        {"Origin": "http://test"},  # the backend's own origin (docs page)
    ],
)
async def test_unsafe_request_from_an_allowed_origin_passes(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    resp = await _post(client, headers)
    assert resp.status_code == 401  # reached the route


async def test_safe_methods_are_not_checked(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert resp.status_code == 200


async def test_origin_wins_over_referer(client: AsyncClient) -> None:
    resp = await _post(client, {"Origin": "https://evil.example", "Referer": f"{FRONTEND}/"})
    assert resp.status_code == 403


async def _plain_app(scope, receive, send) -> None:
    await PlainTextResponse("ok")(scope, receive, send)


async def test_request_without_host_header_still_checked() -> None:
    mw = OriginCheckMiddleware(_plain_app, allowed_origins=[FRONTEND, " "])
    sent: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b""}

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [(b"origin", b"https://evil.example")],
        "query_string": b"",
    }
    await mw(scope, receive, send)
    assert sent[0]["status"] == 403


async def test_non_http_scopes_pass_through() -> None:
    seen: list[str] = []

    async def inner(scope, receive, send) -> None:
        seen.append(scope["type"])

    await OriginCheckMiddleware(inner, allowed_origins=[])({"type": "lifespan"}, None, None)
    await SecurityHeadersMiddleware(inner)({"type": "lifespan"}, None, None)
    assert seen == ["lifespan", "lifespan"]


# ---------------------------------------------------------------------------
# Security headers (secure)
# ---------------------------------------------------------------------------


async def test_hardening_headers_on_every_response(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert resp.headers["cross-origin-opener-policy"] == "same-origin"
    assert "camera=()" in resp.headers["permissions-policy"]
    assert resp.headers["x-permitted-cross-domain-policies"] == "none"
    # No HSTS outside production: it would pin plain-http localhost to https.
    assert "strict-transport-security" not in resp.headers


def _starlette(*, hsts: bool) -> Starlette:
    async def framed(_request) -> PlainTextResponse:
        return PlainTextResponse("ok", headers={"X-Frame-Options": "SAMEORIGIN"})

    app = Starlette(routes=[Route("/framed", framed)])
    app.add_middleware(SecurityHeadersMiddleware, hsts=hsts)
    return app


async def test_hsts_when_asked_and_handler_headers_win() -> None:
    transport = ASGITransport(app=_starlette(hsts=True))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/framed")
    assert resp.headers["strict-transport-security"] == "max-age=31536000"
    assert resp.headers["x-frame-options"] == "SAMEORIGIN"
    assert resp.headers["content-security-policy"] == STRICT_CSP


# ---------------------------------------------------------------------------
# Production settings
# ---------------------------------------------------------------------------


def _prod(monkeypatch: pytest.MonkeyPatch, origins: str) -> Settings:
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", origins)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    return Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "origins",
    ["http://app.example", "https://app.example,http://evil.example", "null", "ftp://x"],
)
def test_production_refuses_non_https_origins(
    monkeypatch: pytest.MonkeyPatch, origins: str
) -> None:
    with pytest.raises(Exception, match="https"):
        _prod(monkeypatch, origins)


def test_production_accepts_https_and_localhost(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _prod(monkeypatch, "https://app.example, http://localhost:3000,,http://127.0.0.1")
    assert settings.cors_origins[0] == "https://app.example"


def test_development_allows_http_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://dev.example")
    get_settings.cache_clear()
    assert get_settings().cors_origins == ["http://dev.example"]


def test_trusted_proxies_parse(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", " 10.0.0.0/8 , 192.0.2.1,,::1")
    get_settings.cache_clear()
    nets = get_settings().trusted_proxy_networks
    assert [str(n) for n in nets] == ["10.0.0.0/8", "192.0.2.1/32", "::1/128"]


def test_bad_trusted_proxy_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "proxy.internal")
    with pytest.raises(Exception, match="TRUSTED_PROXIES"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_bad_rate_limit_fails_at_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "lots")
    with pytest.raises(Exception, match="not a rate limit"):
        Settings(_env_file=None)  # type: ignore[call-arg]
