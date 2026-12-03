"""core/page-view socket primitives — Cardinality.ROUTED, SocketBinding.route_prefix,
the v1 Block vocabulary, PageSchema, conformance, and the wire model (feature 006).

Foundational, in-process, no HTTP (tasks.md T003).
"""

from __future__ import annotations

import pytest

from sane_core.plugins import schemas
from sane_core.plugins.base import Maturity
from sane_core.plugins.schemas import HeadingPublic, PageSchemaPublic, StatusBadgePublic
from sane_core.plugins.sockets.base import Cardinality, SocketBinding
from sane_core.plugins.sockets.page_view import (
    PAGE_VIEW,
    Button,
    ButtonRow,
    Callout,
    Card,
    Divider,
    EmbedRoute,
    Grid,
    Heading,
    Image,
    List,
    PageContext,
    PageSchema,
    PageView,
    Prose,
    Section,
    StatusBadge,
)
from sane_core.plugins.sockets.testing import assert_fulfills

# ---------------------------------------------------------------------------
# Cardinality.ROUTED — additive, distinct (FR-007)
# ---------------------------------------------------------------------------


def test_routed_cardinality_exists_and_is_distinct() -> None:
    assert Cardinality.ROUTED.value == "routed"
    assert Cardinality.ROUTED not in (Cardinality.SINGLETON, Cardinality.FANOUT)
    # The additive value doesn't disturb the existing pair.
    assert {c.value for c in Cardinality} == {"singleton", "fanout", "routed"}


# ---------------------------------------------------------------------------
# SocketBinding.route_prefix — additive optional field (FR-008)
# ---------------------------------------------------------------------------


def test_route_prefix_defaults_none_and_leaves_existing_construction_intact() -> None:
    # A FANOUT/SINGLETON-style binding built the old way is unaffected.
    legacy = SocketBinding(socket="core/publish", socket_version="1.0.0", impl=object)
    assert legacy.route_prefix is None
    routed = SocketBinding(
        socket="core/page-view", socket_version="1.0.0", impl=object, route_prefix="/x"
    )
    assert routed.route_prefix == "/x"


# ---------------------------------------------------------------------------
# v1 block vocabulary — every dataclass constructs (FR-002)
# ---------------------------------------------------------------------------


def test_every_v1_block_constructs() -> None:
    blocks = [
        Section(blocks=[Heading(text="H")]),
        Heading(text="Title", level=1),
        Prose(markdown="**bold**"),
        Card(title="C", blocks=[Prose(markdown="x")]),
        Callout(tone="info", blocks=[Prose(markdown="note")]),
        StatusBadge(maturity=Maturity.REAL),
        Grid(columns=2, blocks=[Divider()]),
        Button(label="Go", href="/dashboard"),
        ButtonRow(buttons=[Button(label="A", href="/a")]),
        Image(src="/img.png", alt="alt"),
        List(items=["a", "b"], ordered=True),
        Divider(),
        EmbedRoute(route="/workspace"),
    ]
    schema = PageSchema(schema_version="1.0", title="All", blocks=blocks)
    assert schema.title == "All"
    assert len(schema.blocks) == 13
    # frozen: blocks are immutable value objects.
    with pytest.raises(Exception):  # noqa: B017 — FrozenInstanceError
        schema.blocks[1].text = "mutated"  # type: ignore[misc]


def test_heading_and_button_defaults() -> None:
    assert Heading(text="H").level == 2
    assert Button(label="L", href="/h").external is False


# ---------------------------------------------------------------------------
# PAGE_VIEW spec + Protocol conformance (FR-001)
# ---------------------------------------------------------------------------


def test_page_view_spec_shape() -> None:
    assert PAGE_VIEW.name == "core/page-view"
    assert PAGE_VIEW.version == "1.0.0"
    assert PAGE_VIEW.cardinality is Cardinality.ROUTED
    assert PAGE_VIEW.protocol is PageView


def test_conforming_impl_passes_assert_fulfills() -> None:
    class Impl:
        async def render(self, ctx: PageContext) -> PageSchema:
            return PageSchema(schema_version="1.0", title="ok")

    assert_fulfills(Impl, PAGE_VIEW)  # no raise


def test_nonconforming_impl_fails_assert_fulfills() -> None:
    class Bad:
        async def render(self, wrong_name: PageContext) -> PageSchema:  # param name drift
            return PageSchema(schema_version="1.0", title="bad")

    with pytest.raises(AssertionError):
        assert_fulfills(Bad, PAGE_VIEW)


# ---------------------------------------------------------------------------
# Wire model — PageSchemaPublic.from_internal (data-model.md 'Wire contract')
# ---------------------------------------------------------------------------


def test_wire_model_round_trips_every_block_with_type_discriminator() -> None:
    schema = PageSchema(
        schema_version="1.0",
        title="Wire",
        blocks=[
            Heading(text="H", level=3),
            Prose(markdown="p"),
            StatusBadge(maturity=Maturity.PLANNED),
            Card(title="c", blocks=[Prose(markdown="inner")]),
            Grid(columns=2, blocks=[Divider()]),
            ButtonRow(buttons=[Button(label="x", href="/x", external=True)]),
        ],
    )
    dumped = PageSchemaPublic.from_internal(schema).model_dump()
    assert dumped["schema_version"] == "1.0"
    types = [b["type"] for b in dumped["blocks"]]
    assert types == ["heading", "prose", "status_badge", "card", "grid", "button_row"]
    # Maturity serialized to its wire value; nested blocks preserved.
    assert dumped["blocks"][2]["maturity"] == "planned"
    assert dumped["blocks"][3]["blocks"][0]["type"] == "prose"
    assert dumped["blocks"][5]["buttons"][0]["external"] is True


def test_wire_model_serializes_all_thirteen_block_types() -> None:
    """Every v1 block translates through from_internal with its type tag —
    proves the closed vocabulary serializes end to end (SC-002 support)."""
    schema = PageSchema(
        schema_version="1.0",
        title="Everything",
        blocks=[
            Section(blocks=[Heading(text="s")]),
            Heading(text="H"),
            Prose(markdown="p"),
            Card(title="c", blocks=[Divider()]),
            Callout(tone="warn", blocks=[Prose(markdown="warned")]),
            StatusBadge(maturity=Maturity.STUB),
            Grid(columns=3, blocks=[Image(src="/i.png", alt="a")]),
            Button(label="b", href="/b"),
            ButtonRow(buttons=[Button(label="x", href="/x")]),
            Image(src="/img.png", alt="alt"),
            List(items=["one", "two"], ordered=False),
            Divider(),
            EmbedRoute(route="/workspace"),
        ],
    )
    dumped = PageSchemaPublic.from_internal(schema).model_dump()
    assert [b["type"] for b in dumped["blocks"]] == [
        "section",
        "heading",
        "prose",
        "card",
        "callout",
        "status_badge",
        "grid",
        "button",
        "button_row",
        "image",
        "list",
        "divider",
        "embed_route",
    ]
    assert dumped["blocks"][0]["blocks"][0]["type"] == "heading"
    assert dumped["blocks"][4]["tone"] == "warn"
    assert dumped["blocks"][10]["items"] == ["one", "two"]


def test_wire_model_block_type_defaults() -> None:
    assert HeadingPublic(text="H").type == "heading"
    assert StatusBadgePublic(maturity="real").type == "status_badge"


def test_wire_model_rejects_unknown_block() -> None:
    class Alien:
        pass

    with pytest.raises(TypeError, match="Unknown page-view block"):
        schemas._block_public(Alien())
