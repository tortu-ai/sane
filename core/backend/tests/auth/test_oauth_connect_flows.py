# SPDX-License-Identifier: Apache-2.0
"""Tests for the oauth-connect plugin's shared Authlib flow helpers.

The sign-in tests replace ``oauth._exchange_code`` with a fake; these run
the real code exchange through Authlib's client against a mock transport,
and pin the redirect URI to configuration (never the Host header).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from authlib.integrations.httpx_client._compat import httpx2 as authlib_httpx
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from httpx import AsyncClient

from sane_core.config import Settings, get_settings
from sane_core.plugins.builtin.oauth_connect import flows
from sane_core.plugins.builtin.oauth_connect import oauth as oauth_mod
from sane_core.plugins.builtin.oauth_connect.oauth import _provider_for

TOKEN_URL = "https://idp.example/token"


def _use_transport(monkeypatch: pytest.MonkeyPatch, handler: Any) -> list[Any]:
    """Route Authlib's HTTP calls to ``handler``; return the captured requests."""
    seen: list[Any] = []

    def _record(request: Any) -> Any:
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(flows, "_transport", authlib_httpx.MockTransport(_record))
    return seen


async def _exchange(code: str = "the-code") -> dict[str, Any]:
    return await flows.exchange_code(
        token_url=TOKEN_URL,
        client_id="cid",
        client_secret="csecret",
        code=code,
        code_verifier="v" * 64,
        redirect="https://app.example/api/v1/auth/oauth/google/callback",
    )


async def test_exchange_code_posts_code_verifier_and_exact_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _use_transport(
        monkeypatch,
        lambda _r: authlib_httpx.Response(
            200, json={"access_token": "at", "token_type": "Bearer", "id_token": "it"}
        ),
    )
    token = await _exchange()
    assert token["id_token"] == "it"
    assert len(seen) == 1
    body = parse_qs(seen[0].content.decode())
    assert body["grant_type"] == ["authorization_code"]
    assert body["code"] == ["the-code"]
    assert body["code_verifier"] == ["v" * 64]
    assert body["redirect_uri"] == ["https://app.example/api/v1/auth/oauth/google/callback"]
    assert body["client_id"] == ["cid"]
    assert body["client_secret"] == ["csecret"]


async def test_exchange_code_provider_error_raises_token_exchange_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _use_transport(
        monkeypatch, lambda _r: authlib_httpx.Response(400, json={"error": "invalid_grant"})
    )
    with pytest.raises(flows.TokenExchangeError) as info:
        await _exchange()
    # The message names the failure kind only, never the code or verifier.
    assert "the-code" not in str(info.value)
    assert "v" * 64 not in str(info.value)


async def test_exchange_code_network_error_raises_token_exchange_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(request: Any) -> Any:
        raise authlib_httpx.ConnectError("down", request=request)

    _use_transport(monkeypatch, _boom)
    with pytest.raises(flows.TokenExchangeError):
        await _exchange()


async def test_oauth_exchange_seam_goes_through_authlib(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The sign-in module's ``_exchange_code`` uses the provider's token URL
    and credentials."""
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", "gsecret")
    get_settings.cache_clear()
    provider = _provider_for("google", get_settings())
    assert provider is not None
    seen = _use_transport(
        monkeypatch,
        lambda _r: authlib_httpx.Response(200, json={"access_token": "at", "token_type": "Bearer"}),
    )
    await oauth_mod._exchange_code(
        provider=provider, code="c", code_verifier="v" * 64, redirect_uri="https://x/cb"
    )
    assert str(seen[0].url) == provider.token_url
    assert parse_qs(seen[0].content.decode())["client_id"] == ["gid"]


def test_authorization_url_carries_state_and_s256_challenge() -> None:
    flow = flows.new_flow()
    url = flows.authorization_url(
        endpoint="https://idp.example/authorize",
        client_id="cid",
        scope="openid email",
        redirect="https://app.example/cb",
        flow=flow,
        prompt="select_account",
    )
    parts = urlparse(url)
    params = parse_qs(parts.query)
    assert parts.netloc == "idp.example"
    assert params["state"] == [flow.state]
    assert params["code_challenge"] == [create_s256_code_challenge(flow.code_verifier)]
    assert params["code_challenge_method"] == ["S256"]
    assert params["redirect_uri"] == ["https://app.example/cb"]
    assert params["prompt"] == ["select_account"]


def test_new_flow_is_fresh_each_time() -> None:
    first, second = flows.new_flow(), flows.new_flow()
    assert first.state != second.state
    assert first.code_verifier != second.code_verifier
    # RFC 7636: verifier is 43-128 characters.
    assert 43 <= len(first.code_verifier) <= 128


# ---------------------------------------------------------------------------
# Redirect URIs come from configuration
# ---------------------------------------------------------------------------


def _settings(**overrides: Any) -> Settings:
    base: dict[str, Any] = {"env": "test", "secret_key": "a" * 64}
    base.update(overrides)
    return Settings(**base)


def test_redirect_uri_uses_app_base_url() -> None:
    settings = _settings(app_base_url="https://app.example.com/")
    assert settings.app_base_url == "https://app.example.com"
    assert (
        flows.redirect_uri(settings, "/api/v1/auth/oauth/google/callback")
        == "https://app.example.com/api/v1/auth/oauth/google/callback"
    )


def test_redirect_uri_falls_back_to_first_allowed_origin() -> None:
    settings = _settings(allowed_origins="https://front.example, https://other.example")
    assert flows.redirect_uri(settings, "/cb") == "https://front.example/cb"


def test_redirect_uri_without_any_origin_raises() -> None:
    settings = _settings(allowed_origins="")
    with pytest.raises(RuntimeError, match="APP_BASE_URL"):
        flows.redirect_uri(settings, "/cb")


@pytest.mark.parametrize(
    "value",
    [
        "ftp://app.example.com",
        "app.example.com",
        "https://app.example.com/path",
        "https://app.example.com?x=1",
        "https://app.example.com#frag",
        "https://user@app.example.com",
    ],
)
def test_app_base_url_must_be_a_bare_origin(value: str) -> None:
    with pytest.raises(ValueError, match="APP_BASE_URL"):
        _settings(app_base_url=value)


async def test_authorize_redirect_uri_ignores_host_header(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    """A forged Host header can't move the redirect URI sent to the provider."""
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", "gsecret")
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.com")
    get_settings.cache_clear()
    resp = await client.get(
        "/api/v1/auth/oauth/google/authorize",
        headers={"Host": "evil.example", "X-Forwarded-Host": "evil.example"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    params = parse_qs(urlparse(resp.headers["location"]).query)
    assert params["redirect_uri"] == ["https://app.example.com/api/v1/auth/oauth/google/callback"]
