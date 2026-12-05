"""Pydantic schemas for the plugins router.

Extended additively by feature 002 (sane-core MINOR — ADR_S0001 §1):
``fulfills`` / ``targets`` / ``status`` join the existing fields; nothing
is removed or renamed. Wire contract:
specs/002-socket-registry-plugin-loader/contracts/plugins-api.md.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from sane_core.plugins.sockets import page_view as _pv


class PluginNavItemPublic(BaseModel):
    label: str
    path: str
    icon: str | None = None


class SocketBindingPublic(BaseModel):
    """One declared socket fulfillment, with its computed compat state.

    ``impl`` is a ``module:Class`` reference string — pure data, never a
    live object.
    """

    socket: str
    socket_version: str
    compat: Literal["bound", "incompatible", "invalid"]
    target_id: str | None = None
    impl: str
    # ROUTED bindings (core/page-view) carry the owned path prefix so the
    # frontend catch-all can resolve which plugin owns a route (feature 006,
    # FR-013). None for FANOUT/SINGLETON bindings — additive (sane-core MINOR).
    route_prefix: str | None = None


class TargetDescriptorPublic(BaseModel):
    """Declared target. Declared ≠ enabled — enablement is app config."""

    id: str
    label: str
    modality: str
    maturity: str
    value_prop: str
    connection_types: list[str]


class PluginStatusPublic(BaseModel):
    """Per-plugin boot outcome (ADR_S0013 §5).

    ``reason`` only for ``skipped``: ``not_pinned`` | ``disabled`` |
    ``switched_off`` (an admin switched it off in settings before this boot).
    ``error`` is a secret-free summary; full tracebacks stay in server logs.
    """

    state: Literal["loaded", "failed", "skipped", "incompatible"]
    reason: str | None = None
    error: str | None = None


class PluginSwitchPublic(BaseModel):
    """Whether a plugin is on, from the switch an admin sets in settings.

    ``on`` is what the plugin does now: off means its routes answer 404
    ``plugin_off``, its jobs do nothing and screens hide its pages.
    ``restart_needed`` says the running code doesn't match the switch yet:
    switched off while its code is still loaded (the code is unloaded at the
    next restart), or switched on after it was skipped at boot (it loads at
    the next restart). ``switchable`` is false for sane-core's built-ins.
    """

    on: bool = True
    switchable: bool = True
    restart_needed: bool = False


class PluginManifestPublic(BaseModel):
    """Public manifest returned by GET /api/v1/plugins.

    ``capabilities`` is Deprecated (removal at 1.0) — ``fulfills`` /
    ``targets`` supersede it.
    """

    id: str
    name: str
    version: str
    description: str
    required_connections: list[str]
    capabilities: list[str]
    nav: list[PluginNavItemPublic]
    fulfills: list[SocketBindingPublic] = []
    targets: list[TargetDescriptorPublic] = []
    status: PluginStatusPublic = PluginStatusPublic(state="loaded")
    # Additive (sane-core MINOR): screens show a plugin's pages only when
    # ``status.state == "loaded"`` and ``switch.on``.
    switch: PluginSwitchPublic = PluginSwitchPublic()


# ---------------------------------------------------------------------------
# core/page-view wire models (feature 006, ADR_S0016)
#
# Pydantic v2 mirror of the internal frozen-dataclass PageSchema tree
# (sane_core.plugins.sockets.page_view). Each block carries a snake_case ``type``
# discriminator the frontend <SchemaRenderer> switches on. Same "internal
# dataclass, Pydantic at the wire boundary" split every other socket uses.
# ---------------------------------------------------------------------------


class HeadingPublic(BaseModel):
    type: Literal["heading"] = "heading"
    text: str
    level: int = 2


class ProsePublic(BaseModel):
    type: Literal["prose"] = "prose"
    markdown: str


class StatusBadgePublic(BaseModel):
    type: Literal["status_badge"] = "status_badge"
    maturity: str


class ButtonPublic(BaseModel):
    type: Literal["button"] = "button"
    label: str
    href: str
    external: bool = False


class ButtonRowPublic(BaseModel):
    type: Literal["button_row"] = "button_row"
    buttons: list[ButtonPublic] = []


class ImagePublic(BaseModel):
    type: Literal["image"] = "image"
    src: str
    alt: str


class ListPublic(BaseModel):
    type: Literal["list"] = "list"
    items: list[str] = []
    ordered: bool = False


class DividerPublic(BaseModel):
    type: Literal["divider"] = "divider"


class EmbedRoutePublic(BaseModel):
    type: Literal["embed_route"] = "embed_route"
    route: str


class CalloutPublic(BaseModel):
    type: Literal["callout"] = "callout"
    tone: str
    blocks: list[BlockPublic] = []


class CardPublic(BaseModel):
    type: Literal["card"] = "card"
    title: str | None = None
    blocks: list[BlockPublic] = []


class GridPublic(BaseModel):
    type: Literal["grid"] = "grid"
    columns: int
    blocks: list[BlockPublic] = []


class SectionPublic(BaseModel):
    type: Literal["section"] = "section"
    blocks: list[BlockPublic] = []


BlockPublic = Annotated[
    SectionPublic
    | HeadingPublic
    | ProsePublic
    | CardPublic
    | CalloutPublic
    | StatusBadgePublic
    | GridPublic
    | ButtonPublic
    | ButtonRowPublic
    | ImagePublic
    | ListPublic
    | DividerPublic
    | EmbedRoutePublic,
    Field(discriminator="type"),
]


def _button_public(button: _pv.Button) -> ButtonPublic:
    return ButtonPublic(label=button.label, href=button.href, external=button.external)


def _block_public(block: object) -> BlockPublic:  # noqa: PLR0911, PLR0912
    """Translate one internal block dataclass to its wire model.

    Container blocks recurse. An unrecognized object is a programming error
    (the internal Block union is closed) — raised loudly rather than shipped
    as a silently-dropped block.
    """
    match block:
        case _pv.Heading(text=text, level=level):
            return HeadingPublic(text=text, level=level)
        case _pv.Prose(markdown=markdown):
            return ProsePublic(markdown=markdown)
        case _pv.StatusBadge(maturity=maturity):
            return StatusBadgePublic(maturity=maturity.value)
        case _pv.Button():
            return _button_public(block)
        case _pv.ButtonRow(buttons=buttons):
            return ButtonRowPublic(buttons=[_button_public(b) for b in buttons])
        case _pv.Image(src=src, alt=alt):
            return ImagePublic(src=src, alt=alt)
        case _pv.List(items=items, ordered=ordered):
            return ListPublic(items=list(items), ordered=ordered)
        case _pv.Divider():
            return DividerPublic()
        case _pv.EmbedRoute(route=route):
            return EmbedRoutePublic(route=route)
        case _pv.Callout(tone=tone, blocks=blocks):
            return CalloutPublic(tone=tone, blocks=[_block_public(b) for b in blocks])
        case _pv.Card(title=title, blocks=blocks):
            return CardPublic(title=title, blocks=[_block_public(b) for b in blocks])
        case _pv.Grid(columns=columns, blocks=blocks):
            return GridPublic(columns=columns, blocks=[_block_public(b) for b in blocks])
        case _pv.Section(blocks=blocks):
            return SectionPublic(blocks=[_block_public(b) for b in blocks])
        case _:
            msg = f"Unknown page-view block {type(block).__name__!r} (closed v1 vocabulary)"
            raise TypeError(msg)


class PageSchemaPublic(BaseModel):
    """Serialized ``core/page-view`` PageSchema — the wire shape returned by
    ``GET /api/v1/plugins/{id}/page`` (data-model.md 'Wire contract')."""

    schema_version: str
    title: str
    blocks: list[BlockPublic] = []

    @classmethod
    def from_internal(cls, schema: _pv.PageSchema) -> PageSchemaPublic:
        return cls(
            schema_version=schema.schema_version,
            title=schema.title,
            blocks=[_block_public(b) for b in schema.blocks],
        )


# Resolve forward refs on the recursive discriminated-union models.
for _model in (CalloutPublic, CardPublic, GridPublic, SectionPublic, PageSchemaPublic):
    _model.model_rebuild()
