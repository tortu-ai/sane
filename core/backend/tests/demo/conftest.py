"""Fixtures for the demo-mode tests: DEMO on, clean registries, an app's scoped table."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from sane_core.config import get_settings
from sane_core.database import Base, UUIDMixin
from sane_core.demo import reset_demo_seeders_for_testing
from sane_core.jobs import reset_jobs_for_testing
from sane_core.plugins import loader, registry
from sane_core.tenancy.models import TenantScopedMixin


class DemoWidget(Base, UUIDMixin, TenantScopedMixin):
    """An app's group-owned table (``tenant_id`` RESTRICT), as an app would declare one."""

    __tablename__ = "test_demo_widgets"

    name: Mapped[str] = mapped_column(String(100), nullable=False)


@pytest.fixture(autouse=True)
def _demo_state() -> Iterator[None]:
    """No registered seeders or job blueprints; plugin-host state restored afterwards."""
    reset_demo_seeders_for_testing()
    reset_jobs_for_testing()
    saved_registry = dict(registry._REGISTRY)
    saved_statuses = list(loader._STATUSES)
    saved_loaded = loader._STATE["loaded"]
    yield
    reset_demo_seeders_for_testing()
    reset_jobs_for_testing()
    registry._REGISTRY.clear()
    registry._REGISTRY.update(saved_registry)
    loader._STATUSES[:] = saved_statuses
    loader._STATE["loaded"] = saved_loaded


@pytest.fixture
def demo_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """DEMO=true for this test (ask for it before ``app`` / ``client``)."""
    monkeypatch.setenv("DEMO", "true")
    get_settings.cache_clear()


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch) -> None:
    """ENV=production with settings production accepts (https origin, a master key)."""
    from cryptography.fernet import Fernet  # noqa: PLC0415

    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://demo.example.com")
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
