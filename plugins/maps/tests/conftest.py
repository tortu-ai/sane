"""Shared fixtures for the maps plugin tests. No test touches the network."""

from __future__ import annotations

import os

# sane_core validates its settings on first use; give it test values before
# anything imports it (same defaults as sane-core's own test suite).
os.environ.setdefault("ENV", "test")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("SECRET_KEY", "a" * 64)
# Sane runs only on Postgres. These tests never open a database, so nothing
# needs to listen at this URL.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/sane_test"
)
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:3000")
os.environ.setdefault("AUTH_PASSWORD_ENABLED", "true")
os.environ.setdefault("AUTH_GOOGLE_ENABLED", "false")
os.environ.setdefault("AUTH_MICROSOFT_ENABLED", "false")
os.environ.setdefault("AUTH_MAGIC_LINK_ENABLED", "false")
# The SSRF guard stays ON in these tests: feed URLs use public IP literals so
# the guard passes them without DNS, and private ones are refused for real.
os.environ.pop("REGISTRY_ALLOW_PRIVATE_URLS", None)

from collections.abc import Callable, Iterator

import httpx
import pytest
from sane_core.config import get_settings

from sane_plugin_maps.cache import default_cache
from sane_plugin_maps.config import get_maps_settings
from sane_plugin_maps.feeds import FeedFetcher
from sane_plugin_maps.layers import clear_layers_for_testing


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    get_settings.cache_clear()
    get_maps_settings.cache_clear()
    clear_layers_for_testing()
    default_cache.clear()
    saved_factory = default_cache.fetcher_factory
    yield
    default_cache.fetcher_factory = saved_factory
    clear_layers_for_testing()
    default_cache.clear()
    get_settings.cache_clear()
    get_maps_settings.cache_clear()


Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def fetcher_for() -> Callable[[Handler], FeedFetcher]:
    """Build a FeedFetcher whose requests go to ``handler`` instead of the network."""

    def build(handler: Handler) -> FeedFetcher:
        return FeedFetcher(transport=httpx.MockTransport(handler))

    return build
