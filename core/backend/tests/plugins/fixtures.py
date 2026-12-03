"""Test doubles for the plugin host (research R1 — injectable enumeration seam).

``FakeEntryPoint`` / ``FakeDistribution`` stand in for
``importlib.metadata`` objects so loader tests never build/install wheel
fixtures. Fixture plugins cover the whole boot matrix: well-behaved,
raising-on-import, raising-in-register, duplicate-id, wrong-impl-shape,
incompatible-socket-version, and router-bearing plugins for the route
boundary + opt-out tests. A fixture SINGLETON socket exercises the
cardinality rules.
"""

from __future__ import annotations

from abc import ABCMeta
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Protocol, runtime_checkable

from fastapi import APIRouter
from pydantic import BaseModel, Field

from sane_core.plugins.base import BasePlugin
from sane_core.plugins.sockets.base import Cardinality, SocketBinding, SocketSpec

# ---------------------------------------------------------------------------
# Entry-point doubles
# ---------------------------------------------------------------------------

CORE_DIST_NAME = "sane-core"
EXTERNAL_DIST_NAME = "sane-plugin-fixture"
EXTERNAL_DIST_VERSION = "0.3.1"


@dataclass(frozen=True)
class FakeDistribution:
    name: str
    version: str


CORE_DIST = FakeDistribution(name=CORE_DIST_NAME, version="0.0.0-test")
EXTERNAL_DIST = FakeDistribution(name=EXTERNAL_DIST_NAME, version=EXTERNAL_DIST_VERSION)


class FakeEntryPoint:
    """Duck-typed ``importlib.metadata.EntryPoint`` double.

    ``obj`` is returned from :meth:`load`; ``load_exc`` raises instead
    (the raising-on-import case).
    """

    def __init__(
        self,
        name: str,
        obj: object = None,
        *,
        dist: FakeDistribution = CORE_DIST,
        load_exc: BaseException | None = None,
    ) -> None:
        self.name = name
        self.dist = dist
        self.value = f"tests.plugins.fixtures:{name}"
        self._obj = obj
        self._load_exc = load_exc

    def load(self) -> object:
        if self._load_exc is not None:
            _raise_with_secret_local(self._load_exc)
        return self._obj


def _raise_with_secret_local(exc: BaseException) -> None:
    """Raise ``exc`` from a frame holding a credential-shaped local.

    The loader's secret-free summary (class + message + last frame, no
    locals) must never leak this value.
    """
    leaked_credential_local = "hunter2-super-secret-credential"
    assert leaked_credential_local  # keep the local alive in the raising frame
    raise exc


# ---------------------------------------------------------------------------
# Fixture sockets (SINGLETON cardinality + FANOUT dispatch matrix)
# ---------------------------------------------------------------------------


@runtime_checkable
class PingSource(Protocol):
    """Minimal fixture protocol — one async method."""

    async def ping(self) -> str: ...


FIXTURE_FANOUT = SocketSpec(
    name="fixture/fanout",
    version="1.2.0",
    cardinality=Cardinality.FANOUT,
    protocol=PingSource,
)

FIXTURE_SINGLETON = SocketSpec(
    name="fixture/singleton",
    version="1.0.0",
    cardinality=Cardinality.SINGLETON,
    protocol=PingSource,
)


class GoodPing:
    """Well-behaved fulfiller matching the default factory convention."""

    def __init__(self, credentials: dict, http_client=None) -> None:
        self.credentials = credentials
        self.http_client = http_client

    async def ping(self) -> str:
        return "pong"


class OtherGoodPing(GoodPing):
    """Second well-behaved fulfiller (SINGLETON conflict / order tests)."""


class ExplodingCallPing(GoodPing):
    """Constructor fine; the dispatched call raises."""

    async def ping(self) -> str:
        _raise_with_secret_local(RuntimeError("ping blew up"))
        return "unreachable"  # pragma: no cover


class ExplodingCtorPing:
    """Raises in the factory-built constructor."""

    def __init__(self, credentials: dict, http_client=None) -> None:
        _raise_with_secret_local(RuntimeError("constructor blew up"))

    async def ping(self) -> str:  # pragma: no cover — never constructed
        return "unreachable"


class NoPingMethod:
    """Wrong impl shape — missing the protocol method entirely."""

    def __init__(self, credentials: dict, http_client=None) -> None:
        self.credentials = credentials


# ---------------------------------------------------------------------------
# Fixture plugins
# ---------------------------------------------------------------------------


class WellBehavedPlugin(BasePlugin):
    id: ClassVar[str] = "fixture-well-behaved"
    name: ClassVar[str] = "Fixture Well-Behaved"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = "Loads cleanly."

    async def initialize(self) -> None:
        return None


class SecondWellBehavedPlugin(BasePlugin):
    id: ClassVar[str] = "fixture-second"
    name: ClassVar[str] = "Fixture Second"
    version: ClassVar[str] = "0.1.0"

    async def initialize(self) -> None:
        return None


class _RaisingIdMeta(ABCMeta):
    """Metaclass whose ``id`` access raises — triggers inside register()."""

    @property
    def id(cls) -> str:  # mirrors BasePlugin's ClassVar name
        _raise_with_secret_local(RuntimeError("boom during registration"))
        return "unreachable"  # pragma: no cover


class RaisingInRegisterPlugin(BasePlugin, metaclass=_RaisingIdMeta):
    name: ClassVar[str] = "Fixture Raising In Register"
    version: ClassVar[str] = "0.1.0"

    async def initialize(self) -> None:  # pragma: no cover — never registered
        return None


class DuplicateIdPluginA(BasePlugin):
    id: ClassVar[str] = "fixture-dup"
    name: ClassVar[str] = "Fixture Dup A"
    version: ClassVar[str] = "0.1.0"

    async def initialize(self) -> None:
        return None


class DuplicateIdPluginB(BasePlugin):
    id: ClassVar[str] = "fixture-dup"
    name: ClassVar[str] = "Fixture Dup B"
    version: ClassVar[str] = "0.2.0"

    async def initialize(self) -> None:
        return None


class NotAPlugin:
    """Entry point resolving to a non-plugin object."""


class IncompatibleSocketVersionPlugin(BasePlugin):
    """Binding built against a future socket MAJOR — visibly incompatible."""

    id: ClassVar[str] = "fixture-incompatible"
    name: ClassVar[str] = "Fixture Incompatible"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(socket="core/publish", socket_version="9.0.0", impl=GoodPing),
    ]

    async def initialize(self) -> None:
        return None


class WrongImplShapePlugin(BasePlugin):
    """One invalid binding + one valid one — partial degradation."""

    id: ClassVar[str] = "fixture-wrong-shape"
    name: ClassVar[str] = "Fixture Wrong Shape"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=NoPingMethod),
        SocketBinding(socket="fixture/fanout", socket_version="1.0.0", impl=GoodPing),
    ]

    async def initialize(self) -> None:
        return None


# Router-bearing fixture plugins (route boundary + opt-out 404 tests).

fixture_routes_router = APIRouter()


@fixture_routes_router.get("/ok")
async def _fixture_ok() -> dict:
    return {"ok": True}


@fixture_routes_router.get("/boom")
async def _fixture_boom() -> dict:
    _raise_with_secret_local(RuntimeError("route blew up"))
    return {}  # pragma: no cover


class _EchoBody(BaseModel):
    """Body with a min-length field — exercises 422 passthrough (research R7)."""

    prompt: str = Field(min_length=1)


@fixture_routes_router.post("/echo")
async def _fixture_echo(body: _EchoBody) -> dict:
    return {"prompt": body.prompt}


class RouteBearingPlugin(BasePlugin):
    id: ClassVar[str] = "fixture-routes"
    name: ClassVar[str] = "Fixture Routes"
    version: ClassVar[str] = "0.1.0"
    api_router: ClassVar[APIRouter | None] = fixture_routes_router

    async def initialize(self) -> None:
        return None


class FailsWithRouterPlugin(BasePlugin):
    """Has a router but fails at load (manifest raises) — never mounted."""

    id: ClassVar[str] = "fixture-fails-with-router"
    name: ClassVar[str] = "Fixture Fails With Router"
    version: ClassVar[str] = "0.1.0"
    api_router: ClassVar[APIRouter | None] = fixture_routes_router

    @classmethod
    def manifest(cls):
        _raise_with_secret_local(RuntimeError("manifest blew up"))

    async def initialize(self) -> None:  # pragma: no cover — never loads
        return None


# ---------------------------------------------------------------------------
# pyproject writer (pin-table cases)
# ---------------------------------------------------------------------------


def write_pyproject(
    tmp_path: Path,
    pins: dict[str, str] | None = None,
    *,
    include_sane_table: bool = True,
    raw_plugins_toml: str | None = None,
) -> Path:
    """Write a minimal pyproject.toml into ``tmp_path`` and return its path.

    ``pins=None`` with ``include_sane_table=True`` writes ``[tool.sane]``
    without a plugins table; ``include_sane_table=False`` writes no
    ``[tool.sane]`` at all. ``raw_plugins_toml`` overrides the plugins
    table body verbatim (malformed-value cases).
    """
    lines = ["[project]", 'name = "fixture-app"', 'version = "0.0.0"', ""]
    if include_sane_table:
        lines += ["[tool.sane]", 'sane_core_version = "0.0.0"', ""]
        if raw_plugins_toml is not None:
            lines += ["[tool.sane.plugins]", raw_plugins_toml, ""]
        elif pins is not None:
            lines += ["[tool.sane.plugins]"]
            lines += [f'"{name}" = "{value}"' for name, value in pins.items()]
            lines += [""]
    path = tmp_path / "pyproject.toml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# core/page-view fixtures (feature 006) — ROUTED fulfillers + route_prefix
# ---------------------------------------------------------------------------

from sane_core.plugins.base import Maturity  # noqa: E402
from sane_core.plugins.sockets.page_view import (  # noqa: E402
    Button,
    Heading,
    PageContext,
    PageSchema,
    Prose,
    StatusBadge,
)


class GoodPageView:
    """Well-behaved core/page-view fulfiller — a two-block schema.

    Follows the default-factory constructor convention
    (``impl(credentials, http_client=...)``) so ``SocketBinding.build`` needs
    no per-binding factory. ROUTED impls ignore credentials.
    """

    def __init__(self, credentials: dict | None = None, http_client=None) -> None:
        self.credentials = credentials
        self.http_client = http_client

    async def render(self, ctx: PageContext) -> PageSchema:
        return PageSchema(
            schema_version="1.0",
            title="Fixture Page",
            blocks=[
                Heading(text=f"Fixture at {ctx.path}"),
                Prose(markdown="Hello **world**."),
                StatusBadge(maturity=Maturity.PLANNED),
                Button(label="Home", href="/dashboard"),
            ],
        )


class ExplodingPageView:
    """render() raises — exercises the endpoint's route error boundary."""

    def __init__(self, credentials: dict | None = None, http_client=None) -> None:
        self.credentials = credentials

    async def render(self, ctx: PageContext) -> PageSchema:
        _raise_with_secret_local(RuntimeError("page render blew up"))
        return PageSchema(schema_version="1.0", title="unreachable")  # pragma: no cover


class PageViewPlugin(BasePlugin):
    id: ClassVar[str] = "fixture-page-view"
    name: ClassVar[str] = "Fixture Page View"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=GoodPageView,
            route_prefix="/fixture",
        ),
    ]

    async def initialize(self) -> None:
        return None


class RaisingPageViewPlugin(BasePlugin):
    id: ClassVar[str] = "fixture-page-view-raising"
    name: ClassVar[str] = "Fixture Page View Raising"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=ExplodingPageView,
            route_prefix="/fixture-boom",
        ),
    ]

    async def initialize(self) -> None:
        return None


class OverlapPageViewPluginA(BasePlugin):
    """Claims ``/overlap`` — pairs with plugin B for the collision test."""

    id: ClassVar[str] = "fixture-overlap-a"
    name: ClassVar[str] = "Fixture Overlap A"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=GoodPageView,
            route_prefix="/overlap",
        ),
    ]

    async def initialize(self) -> None:
        return None


class OverlapPageViewPluginB(BasePlugin):
    """Claims ``/overlap/sub`` — nested under plugin A's prefix (collision)."""

    id: ClassVar[str] = "fixture-overlap-b"
    name: ClassVar[str] = "Fixture Overlap B"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=GoodPageView,
            route_prefix="/overlap/sub",
        ),
    ]

    async def initialize(self) -> None:
        return None


class ReservedPrefixPageViewPlugin(BasePlugin):
    """Claims a substrate-reserved prefix (``/workspace``) — startup error."""

    id: ClassVar[str] = "fixture-reserved-prefix"
    name: ClassVar[str] = "Fixture Reserved Prefix"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=GoodPageView,
            route_prefix="/workspace",
        ),
    ]

    async def initialize(self) -> None:
        return None


class NoPrefixPageViewPlugin(BasePlugin):
    """ROUTED binding with route_prefix=None — invalid, surfaced, excluded."""

    id: ClassVar[str] = "fixture-no-prefix"
    name: ClassVar[str] = "Fixture No Prefix"
    version: ClassVar[str] = "0.1.0"
    fulfills: ClassVar[list[SocketBinding]] = [
        SocketBinding(
            socket="core/page-view",
            socket_version="1.0.0",
            impl=GoodPageView,
        ),
    ]

    async def initialize(self) -> None:
        return None
