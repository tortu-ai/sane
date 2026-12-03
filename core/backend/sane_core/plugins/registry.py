"""Plugin registry — module-level table of BasePlugin subclasses."""

from __future__ import annotations

from sane_core.plugins.base import BasePlugin, PluginManifest

_REGISTRY: dict[str, type[BasePlugin]] = {}


def register(plugin_cls: type[BasePlugin]) -> type[BasePlugin]:
    """Register a BasePlugin subclass. Use as a decorator or direct call.

    Duplicate ids raise ValueError rather than silently overwriting — the
    operator should see the conflict at startup.
    """
    plugin_id = plugin_cls.id
    if plugin_id in _REGISTRY:
        msg = f"Plugin id {plugin_id!r} is already registered"
        raise ValueError(msg)
    _REGISTRY[plugin_id] = plugin_cls
    return plugin_cls


def get(plugin_id: str) -> type[BasePlugin] | None:
    """Return the plugin class for this id, or None if not registered."""
    return _REGISTRY.get(plugin_id)


def list_plugins() -> list[type[BasePlugin]]:
    """Return all registered plugin classes."""
    return list(_REGISTRY.values())


def list_manifests() -> list[PluginManifest]:
    """Return one PluginManifest per registered plugin."""
    return [cls.manifest() for cls in _REGISTRY.values()]


def clear_for_testing() -> None:
    """Reset the whole plugin host — registry, loader statuses, socket bindings.

    Delegates to the host-wide reset (research R5) so tests never leave a
    half-cleared host: a wiped registry with stale statuses/bindings would
    lie on ``GET /api/v1/plugins``.
    """
    from sane_core.plugins import loader  # noqa: PLC0415 — local import; loader imports this module

    loader.reset_for_testing()
