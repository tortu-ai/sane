"""Plugins router — /api/v1/plugins.

Lists **every discovered plugin** — loaded, failed, skipped, and
incompatible (ADR_S0013 §5). A failed plugin is visible, not silently
absent. Rows for plugins that never loaded far enough to produce a
manifest are backfilled from entry-point + distribution metadata so every
row is schema-complete.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from sane_core.auth.deps import CurrentUser
from sane_core.plugins import loader, registry, switches
from sane_core.plugins.base import PluginManifest
from sane_core.plugins.loader import PluginState, PluginStatus
from sane_core.plugins.schemas import (
    PageSchemaPublic,
    PluginManifestPublic,
    PluginNavItemPublic,
    PluginStatusPublic,
    PluginSwitchPublic,
    SocketBindingPublic,
    TargetDescriptorPublic,
)
from sane_core.plugins.sockets import host
from sane_core.plugins.sockets.base import FulfillerContext
from sane_core.plugins.sockets.page_view import PageContext

router = APIRouter()


def _bindings_public(plugin_id: str) -> list[SocketBindingPublic]:
    return [
        SocketBindingPublic(
            socket=record.binding.socket,
            socket_version=record.binding.socket_version,
            compat=record.compat,  # type: ignore[arg-type]
            target_id=record.binding.target_id,
            impl=record.impl_ref,
            route_prefix=record.binding.route_prefix,
        )
        for record in host.records_for_plugin(plugin_id)
    ]


def switch_view(status: PluginStatus, off_ids: frozenset[str]) -> PluginSwitchPublic:
    """The switch as the screens show it, for one discovered plugin."""
    if status.distribution == loader.CORE_DISTRIBUTION:
        return PluginSwitchPublic(on=True, switchable=False, restart_needed=False)
    on = status.plugin_id not in off_ids
    code_loaded = status.state in (PluginState.LOADED, PluginState.INCOMPATIBLE)
    skipped_by_switch = status.state is PluginState.SKIPPED and status.reason == "switched_off"
    return PluginSwitchPublic(
        on=on,
        switchable=True,
        restart_needed=(not on and code_loaded) or (on and skipped_by_switch),
    )


def _manifest_row(
    manifest: PluginManifest,
    status_public: PluginStatusPublic,
    switch: PluginSwitchPublic | None = None,
) -> PluginManifestPublic:
    return PluginManifestPublic(
        id=manifest.id,
        name=manifest.name,
        version=manifest.version,
        description=manifest.description,
        required_connections=[c.value for c in manifest.required_connections],
        capabilities=list(manifest.capabilities),
        nav=[PluginNavItemPublic(label=n.label, path=n.path, icon=n.icon) for n in manifest.nav],
        fulfills=_bindings_public(manifest.id),
        targets=[
            TargetDescriptorPublic(
                id=t.id,
                label=t.label,
                modality=t.modality.value,
                maturity=t.maturity.value,
                value_prop=t.value_prop,
                connection_types=[c.value for c in t.connection_types],
            )
            for t in manifest.targets
        ],
        status=status_public,
        switch=switch or PluginSwitchPublic(),
    )


def _status_row(status: PluginStatus, off_ids: frozenset[str]) -> PluginManifestPublic:
    status_public = PluginStatusPublic(
        state=status.state.value,  # type: ignore[arg-type]
        reason=status.reason,
        error=status.error,
    )
    switch = switch_view(status, off_ids)
    if status.manifest is not None:
        return _manifest_row(status.manifest, status_public, switch)
    # Backfilled identity for plugins that never produced a manifest —
    # id = entry-point name, version = distribution version or "0.0.0".
    return PluginManifestPublic(
        id=status.plugin_id,
        name=status.plugin_id,
        version=status.distribution_version,
        description="",
        required_connections=[],
        capabilities=[],
        nav=[],
        fulfills=[],
        targets=[],
        status=status_public,
        switch=switch,
    )


@router.get(
    "",
    response_model=list[PluginManifestPublic],
    summary="List discovered plugins",
)
async def list_plugins(_user: CurrentUser) -> list[PluginManifestPublic]:
    """Return one row per discovered plugin, in deterministic load order.

    Consumers that render nav entries MUST filter on
    ``status.state == "loaded"`` and ``switch.on`` — failed/skipped/
    incompatible and switched-off rows are present by design (visible
    degradation). The `_user` dependency
    enforces authentication; plugin visibility is not yet per-user scoped.
    """
    rows: list[PluginManifestPublic] = []
    seen: set[str] = set()
    off_ids = await switches.switched_off_ids()
    for status in loader.all_statuses():
        rows.append(_status_row(status, off_ids))
        seen.add(status.plugin_id)
    # Plugins registered directly through registry.register() without the
    # loader (embedders, tests) still appear, reported as loaded.
    for plugin_cls in registry.list_plugins():
        if plugin_cls.id in seen:
            continue
        rows.append(_manifest_row(plugin_cls.manifest(), PluginStatusPublic(state="loaded")))
    return rows


@router.get(
    "/{plugin_id}/page",
    response_model=PageSchemaPublic,
    summary="Render a plugin-owned page as a declarative PageSchema",
)
async def get_plugin_page(
    plugin_id: str,
    _user: CurrentUser,
    path: str = Query(..., description="The full matched route, e.g. /showroom/publish"),
) -> PageSchemaPublic:
    """Resolve the ``core/page-view`` fulfiller owning ``path`` and return its
    serialized :class:`PageSchema` (ADR_S0016 §4 / FR-012).

    ``render(ctx)`` runs inside the *existing* plugin-route error boundary
    (``loader.route_error_boundary``) — a raising ``render`` yields an
    attributed 500 with no stack trace, never a leaked traceback and never
    another plugin affected. Returns data only: no HTML, no markup, no plugin
    code executed anywhere but inside the host's own process.
    """
    entry = host.resolve_page_view(path)
    if entry is None or entry.plugin_id != plugin_id:
        raise HTTPException(status_code=404, detail="No page registered for this path")
    status = loader.get_status(plugin_id)
    switchable = status is None or status.distribution != loader.CORE_DISTRIBUTION
    if switchable and not await switches.is_on(plugin_id):
        raise HTTPException(status_code=404, detail=loader.PLUGIN_OFF_DETAIL)

    ctx = PageContext(plugin_id=plugin_id, path=path, principal=_user)
    # ROUTED impls take no credentials by default (unlike FANOUT publish
    # targets) — the default factory constructs impl(credentials, http_client).
    fulfiller = entry.binding.binding.build(FulfillerContext())
    async with loader.route_error_boundary(plugin_id):
        schema = await fulfiller.render(ctx)
    return PageSchemaPublic.from_internal(schema)
