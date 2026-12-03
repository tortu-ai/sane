"""Demo settings, the banner facts, fake values, and the seeder registry."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import ClassVar

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from sane_core.config import Settings
from sane_core.demo import (
    DemoConfigError,
    DemoContext,
    DemoSeeder,
    all_seeders,
    demo_info,
    plugin_seeders,
    register_demo_seeder,
    registered_seeders,
)
from sane_core.demo.factories import fake_people, fake_posts, slugify
from sane_core.plugins import loader, registry
from sane_core.plugins.base import BasePlugin
from tests.plugins.fixtures import FakeEntryPoint


def _settings(**values: object) -> Settings:
    return Settings(**values)  # type: ignore[arg-type]


# -- settings and banner --------------------------------------------------------


def test_demo_is_off_by_default() -> None:
    settings = _settings()
    assert settings.demo is False
    assert settings.demo_reset_cron == "0 */6 * * *"
    assert settings.demo_allow_production_reset is False
    assert demo_info(settings) is None


def test_reset_cron_is_checked_and_tidied() -> None:
    assert _settings(demo_reset_cron="  */30   * * * * ").demo_reset_cron == "*/30 * * * *"
    with pytest.raises(ValidationError, match="DEMO_RESET_CRON"):
        _settings(demo_reset_cron="every six hours")


@pytest.mark.parametrize(
    ("cron", "minutes"),
    [("0 */6 * * *", 360), ("*/30 * * * *", 30), ("0 3 * * *", 1440)],
)
def test_banner_reports_the_gap_between_resets(cron: str, minutes: int) -> None:
    now = datetime(2026, 12, 3, 10, 15, tzinfo=UTC)
    info = demo_info(_settings(demo=True, demo_reset_cron=cron), now=now)
    assert info is not None
    assert info.reset_every_minutes == minutes
    assert info.next_reset_at > now


def test_banner_next_reset_for_the_default_schedule() -> None:
    now = datetime(2026, 12, 3, 10, 15, tzinfo=UTC)
    info = demo_info(_settings(demo=True), now=now)
    assert info is not None
    assert info.next_reset_at == datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def test_banner_without_a_time_uses_now() -> None:
    info = demo_info(_settings(demo=True))
    assert info is not None
    assert info.next_reset_at > datetime.now(UTC)


# -- fake values ------------------------------------------------------------------


def test_fake_values_repeat_for_a_seed() -> None:
    assert fake_people(3, 2) == fake_people(3, 2)
    assert fake_posts(3, 2) == fake_posts(3, 2)
    assert fake_people(3, 2) != fake_people(4, 2)
    posts = fake_posts(5, 3)
    assert len({p.slug for p in posts}) == 3
    assert all(p.status == "published" and p.title and p.body_markdown for p in posts)


def test_slugify() -> None:
    assert slugify("Hi, there!") == "hi-there"
    assert slugify("!!!") == "post"


# -- seeder registry ---------------------------------------------------------------


async def _seed(db: AsyncSession, ctx: DemoContext) -> None:
    """A seeder that adds nothing."""


async def _other(db: AsyncSession, ctx: DemoContext) -> None:
    """Another seeder that adds nothing."""


def test_register_a_seeder_once() -> None:
    seeder = register_demo_seeder("bugout", _seed)
    assert seeder == DemoSeeder(seed=_seed)
    assert register_demo_seeder("bugout", _seed) == seeder  # same again is fine
    assert registered_seeders() == {"bugout": seeder}
    with pytest.raises(DemoConfigError, match="already registered"):
        register_demo_seeder("bugout", _other)


@pytest.mark.parametrize("namespace", ["", "  "])
def test_a_seeder_needs_a_namespace(namespace: str) -> None:
    with pytest.raises(DemoConfigError, match="non-empty namespace"):
        register_demo_seeder(namespace, _seed)


class SeedingPlugin(BasePlugin):
    id: ClassVar[str] = "chores"
    name: ClassVar[str] = "Chores"
    version: ClassVar[str] = "0.1.0"

    @classmethod
    def demo_seeder(cls) -> DemoSeeder | None:
        return DemoSeeder(seed=_seed)

    async def initialize(self) -> None:
        """Nothing to set up."""


class QuietPlugin(BasePlugin):
    id: ClassVar[str] = "quiet"
    name: ClassVar[str] = "Quiet"
    version: ClassVar[str] = "0.1.0"

    async def initialize(self) -> None:
        """Nothing to set up."""


def _load(*plugins: type[BasePlugin], disabled: tuple[str, ...] = ()) -> None:
    loader.reset_for_testing()
    loader.load_plugins(
        entry_points_provider=lambda: [FakeEntryPoint(p.id, p) for p in plugins],
        disabled=disabled,
    )


def test_loaded_plugins_bring_their_seeders_after_apps() -> None:
    _load(SeedingPlugin, QuietPlugin)
    register_demo_seeder("bugout", _other)
    assert set(plugin_seeders()) == {"chores"}
    assert list(all_seeders()) == ["bugout", "chores"]


def test_disabled_or_unregistered_plugins_bring_none() -> None:
    _load(SeedingPlugin, disabled=("chores",))
    assert plugin_seeders() == {}
    _load(SeedingPlugin)
    registry._REGISTRY.clear()
    assert plugin_seeders() == {}


def test_an_app_cannot_take_a_plugin_namespace() -> None:
    _load(SeedingPlugin)
    register_demo_seeder("chores", _other)
    with pytest.raises(DemoConfigError, match="an app and a plugin"):
        all_seeders()


def test_base_plugin_has_no_seeder() -> None:
    assert QuietPlugin.demo_seeder() is None
