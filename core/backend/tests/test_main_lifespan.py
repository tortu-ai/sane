"""Exercise the FastAPI lifespan: poller startup/shutdown + plugin shutdown hooks."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterator
from typing import ClassVar

import pytest

from sane_core import main as main_module
from sane_core.config import get_settings
from sane_core.main import lifespan
from sane_core.plugins import loader, registry
from sane_core.plugins.base import BasePlugin
from sane_core.plugins.loader import PluginState, PluginStatus


async def test_lifespan_skips_poller_when_interval_zero() -> None:
    """With REGISTRY_HEALTH_INTERVAL_SECONDS=0 (our test default), no task is spawned."""
    # Just verifies the lifespan enters + exits cleanly.
    async with lifespan(None):  # type: ignore[arg-type]
        pass


async def test_lifespan_spawns_and_cancels_poller(monkeypatch: pytest.MonkeyPatch) -> None:
    """With a positive interval, lifespan spawns the poller and cancels it on exit."""
    # Flip the interval on so the `if > 0` branch runs; use a high value so
    # the first iteration doesn't finish before we cancel.
    monkeypatch.setenv("REGISTRY_HEALTH_INTERVAL_SECONDS", "3600")
    get_settings.cache_clear()

    spawned: list = []
    real_create_task = asyncio.create_task

    def capturing_create_task(*args, **kwargs):
        task = real_create_task(*args, **kwargs)
        spawned.append(task)
        return task

    monkeypatch.setattr(main_module.asyncio, "create_task", capturing_create_task)

    async with lifespan(None):  # type: ignore[arg-type]
        assert len(spawned) == 1
        assert not spawned[0].done()

    # After exit, the task should be cancelled and awaited.
    assert spawned[0].cancelled() or spawned[0].done()

    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Plugin shutdown hooks (feature 002 — T018, ADR_S0013 §5)
# ---------------------------------------------------------------------------


@pytest.fixture
def _plugin_host_state() -> Iterator[None]:
    """Snapshot + restore loader statuses and the registry around a test."""
    saved_registry = dict(registry._REGISTRY)
    saved_statuses = list(loader._STATUSES)
    saved_loaded = loader._STATE["loaded"]
    yield
    registry._REGISTRY.clear()
    registry._REGISTRY.update(saved_registry)
    loader._STATUSES[:] = saved_statuses
    loader._STATE["loaded"] = saved_loaded


def _install_plugins(*plugin_classes: type[BasePlugin]) -> None:
    """Stage fixture plugins as loaded, in the given (load) order."""
    loader._STATUSES[:] = [
        PluginStatus(
            plugin_id=cls.id,
            distribution="sane-core",
            state=PluginState.LOADED,
            manifest=cls.manifest(),
        )
        for cls in plugin_classes
    ]
    for cls in plugin_classes:
        registry._REGISTRY[cls.id] = cls


def _recording_plugin(plugin_id: str, calls: list[str], *, raise_on_shutdown: bool = False):
    class _Recorder(BasePlugin):
        id: ClassVar[str] = plugin_id
        name: ClassVar[str] = plugin_id
        version: ClassVar[str] = "0.0.1"

        async def initialize(self) -> None:
            return None

        async def shutdown(self) -> None:
            calls.append(plugin_id)
            if raise_on_shutdown:
                raise RuntimeError("shutdown hook blew up")

    return _Recorder


async def test_shutdown_hooks_called_in_load_order(_plugin_host_state) -> None:
    calls: list[str] = []
    plugin_a = _recording_plugin("shutdown-a", calls)
    plugin_b = _recording_plugin("shutdown-b", calls)
    _install_plugins(plugin_a, plugin_b)

    await loader.shutdown_plugins()

    assert calls == ["shutdown-a", "shutdown-b"]


async def test_raising_shutdown_hook_logged_and_does_not_block(
    _plugin_host_state, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[str] = []
    raising = _recording_plugin("shutdown-raises", calls, raise_on_shutdown=True)
    healthy = _recording_plugin("shutdown-healthy", calls)
    _install_plugins(raising, healthy)

    with caplog.at_level(logging.ERROR, logger="sane_core.plugins.loader"):
        await loader.shutdown_plugins()  # must not raise

    assert calls == ["shutdown-raises", "shutdown-healthy"]
    assert "plugin.shutdown_failed id=shutdown-raises" in caplog.text


async def test_default_noop_shutdown_keeps_existing_plugins_unaffected(
    _plugin_host_state,
) -> None:
    class _NoOverride(BasePlugin):
        id: ClassVar[str] = "shutdown-default"
        name: ClassVar[str] = "Default"
        version: ClassVar[str] = "0.0.1"

        async def initialize(self) -> None:
            return None

    _install_plugins(_NoOverride)
    await loader.shutdown_plugins()  # default no-op — completes cleanly
    assert await _NoOverride().shutdown() is None


async def test_skipped_and_failed_plugins_get_no_shutdown_call(_plugin_host_state) -> None:
    calls: list[str] = []
    skipped_cls = _recording_plugin("shutdown-skipped", calls)
    loader._STATUSES[:] = [
        PluginStatus(
            plugin_id="shutdown-skipped",
            distribution="sane-core",
            state=PluginState.SKIPPED,
            reason="disabled",
        )
    ]
    registry._REGISTRY["shutdown-skipped"] = skipped_cls

    await loader.shutdown_plugins()
    assert calls == []


async def test_lifespan_teardown_invokes_plugin_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invoked: list[bool] = []

    async def _fake_shutdown() -> None:
        invoked.append(True)

    monkeypatch.setattr(main_module.plugin_loader, "shutdown_plugins", _fake_shutdown)

    async with lifespan(None):  # type: ignore[arg-type]
        assert invoked == []
    assert invoked == [True]
