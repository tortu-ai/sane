# SPDX-License-Identifier: Apache-2.0
"""The oauth-connect plugin is a default-on built-in that owns OAuth and
magic-link sign-in; password sign-in stays in core."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from sane_core.config import get_settings
from sane_core.plugins import loader, registry
from sane_core.plugins.builtin.oauth_connect.plugin import OAuthConnectPlugin
from sane_core.plugins.loader import PluginState


def test_oauth_connect_loads_by_default_from_sane_core() -> None:
    status = loader.get_status("oauth-connect")
    assert status is not None
    assert status.state is PluginState.LOADED
    assert status.distribution == "sane-core"
    assert registry.get("oauth-connect") is OAuthConnectPlugin


async def test_initialize_is_a_noop() -> None:
    assert await OAuthConnectPlugin().initialize() is None


async def test_providers_drop_plugin_methods_when_plugin_is_off(
    monkeypatch: pytest.MonkeyPatch, client: AsyncClient
) -> None:
    """With the plugin turned off (not registered), /providers offers
    password only, even when Google and magic link are configured."""
    monkeypatch.setenv("AUTH_GOOGLE_ENABLED", "true")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_ID", "gid")
    monkeypatch.setenv("AUTH_GOOGLE_CLIENT_SECRET", "gsecret")
    monkeypatch.setenv("AUTH_MAGIC_LINK_ENABLED", "true")
    monkeypatch.setenv("MAGIC_LINK_PROVIDER", "console")
    monkeypatch.setenv("EMAIL_FROM", "Sane <login@example.com>")
    get_settings.cache_clear()

    on = (await client.get("/api/v1/auth/providers")).json()
    assert on == {"password": True, "magic_link": True, "oauth": ["google"], "demo": None}

    monkeypatch.delitem(registry._REGISTRY, "oauth-connect")
    off = (await client.get("/api/v1/auth/providers")).json()
    assert off == {"password": True, "magic_link": False, "oauth": [], "demo": None}
