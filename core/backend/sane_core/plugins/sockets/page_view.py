"""Socket ``core/page-view`` v1.0.0 — ROUTED (ADR_S0016).

A pure-Python plugin delivers a page as declarative data (a versioned
:class:`PageSchema` of typed blocks) instead of shipping React. The
substrate renders it with its own component vocabulary, so plugin-authored
code never reaches the operator's browser (ADR_S0016 §5).

Changing :class:`PageView`'s signature, removing/renaming a v1 block, or
changing ROUTED's resolution semantics is sane-core MAJOR (pre-1.0: 0.x
minor + CHANGELOG ``BREAKING`` + upgrade note). Adding an optional block or
an optional field is socket MINOR (ADR_S0001 §1, ADR_S0016 §3).

Everything here is stdlib-only (Constitution V): frozen dataclasses, enums,
a ``typing.Protocol``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from sane_core.plugins.sockets.base import Cardinality, SocketSpec

if TYPE_CHECKING:
    # Annotation-only: importing Maturity at runtime would cycle through
    # sane_core.plugins.base -> sane_core.plugins.sockets (this package) -> page_view.
    # `from __future__ import annotations` keeps the StatusBadge.maturity
    # annotation a string, so the runtime import is unnecessary.
    from sane_core.plugins.base import Maturity

# Bump when the block vocabulary / PageSchema shape gains an optional field
# (socket MINOR); independent of the socket's own SemVer (PAGE_VIEW.version).
SCHEMA_VERSION = "1.0"


# ---------------------------------------------------------------------------
# Request context
# ---------------------------------------------------------------------------


@dataclass
class PageContext:
    """Per-request resolution context.

    Never logged wholesale — may carry a request-scoped ``principal`` (no
    decrypted credentials, unlike ``FulfillerContext``). ``path`` is the
    full matched request path (e.g. ``/showroom/publish``), not just the
    owning prefix.
    """

    plugin_id: str
    path: str
    query: dict[str, str] = field(default_factory=dict)
    principal: object | None = None


# ---------------------------------------------------------------------------
# v1 block vocabulary — closed allow-list (FR-002, data-model.md)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Heading:
    text: str
    level: int = 2


@dataclass(frozen=True)
class Prose:
    """Sanitized on render (FR-004) — carries *source* Markdown; the
    renderer strips raw HTML/script, never the plugin (trusting a plugin's
    own sanitization would defeat the point)."""

    markdown: str


@dataclass(frozen=True)
class StatusBadge:
    """Renders the existing ``Maturity`` enum (sane_core.plugins.base) — no new
    vocabulary (ADR_S0004 §3)."""

    maturity: Maturity


@dataclass(frozen=True)
class Button:
    label: str
    href: str
    external: bool = False  # externally-labeled, never auto-navigated (FR-005)


@dataclass(frozen=True)
class ButtonRow:
    buttons: list[Button] = field(default_factory=list)


@dataclass(frozen=True)
class Image:
    src: str
    alt: str


@dataclass(frozen=True)
class List:
    items: list[str] = field(default_factory=list)
    ordered: bool = False


@dataclass(frozen=True)
class Divider:
    pass


@dataclass(frozen=True)
class EmbedRoute:
    """Mounts an existing SUBSTRATE route inline (ADR_S0016 §3 escape
    hatch). Never a plugin-served page — an unresolvable route degrades
    like an unknown block (FR-006)."""

    route: str


@dataclass(frozen=True)
class Callout:
    tone: Literal["info", "warn", "success", "error"]
    blocks: list[Block] = field(default_factory=list)


@dataclass(frozen=True)
class Card:
    title: str | None = None
    blocks: list[Block] = field(default_factory=list)


@dataclass(frozen=True)
class Grid:
    columns: int
    blocks: list[Block] = field(default_factory=list)


@dataclass(frozen=True)
class Section:
    blocks: list[Block] = field(default_factory=list)


Block = (
    Section
    | Heading
    | Prose
    | Card
    | Callout
    | StatusBadge
    | Grid
    | Button
    | ButtonRow
    | Image
    | List
    | Divider
    | EmbedRoute
)


# ---------------------------------------------------------------------------
# The page itself
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PageSchema:
    """Superset data shape (ADR_S0003 §1) — new fields land
    optional-with-default (socket MINOR); narrowing/removing a field is
    socket MAJOR."""

    schema_version: str
    title: str
    blocks: list[Block] = field(default_factory=list)


@runtime_checkable
class PageView(Protocol):
    """Renders one plugin-owned route to a declarative PageSchema. Returns
    data, never markup — the property that keeps plugin code out of the
    browser (ADR_S0016 §5)."""

    async def render(self, ctx: PageContext) -> PageSchema: ...


PAGE_VIEW = SocketSpec(
    name="core/page-view",
    version="1.0.0",
    cardinality=Cardinality.ROUTED,
    protocol=PageView,
)
