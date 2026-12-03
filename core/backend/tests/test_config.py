"""Tests for Settings validation and CORS parsing."""

from __future__ import annotations

import pytest

from sane_core.config import Settings, get_settings


def test_settings_loads_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Conftest sets ENV=test and a valid SECRET_KEY; Settings() should load cleanly."""
    settings = get_settings()
    assert settings.env == "test"
    assert settings.is_test is True
    assert settings.is_production is False
    assert len(settings.secret_key) >= 32


def test_cors_origins_parsed_from_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    """ALLOWED_ORIGINS parses into a clean list."""
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://a, http://b ,http://c")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.cors_origins == ["http://a", "http://b", "http://c"]


def test_cors_wildcard_rejected_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """ENV=production + '*' in ALLOWED_ORIGINS must fail startup."""
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "x" * 44)  # dummy-valid length

    with pytest.raises(Exception, match="wildcard"):
        Settings()  # type: ignore[call-arg]


def test_plugins_disabled_defaults_empty() -> None:
    """No SANE_PLUGINS_DISABLED / SANE_PYPROJECT_PATH → empty list / None."""
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.plugins_disabled == []
    assert settings.sane_pyproject_path is None


def test_plugins_disabled_parses_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    """SANE_PLUGINS_DISABLED parses comma-separated ids, trimming whitespace."""
    monkeypatch.setenv("SANE_PLUGINS_DISABLED", " design-agent , publish ,,")
    get_settings.cache_clear()
    assert get_settings().plugins_disabled == ["design-agent", "publish"]


def test_sane_pyproject_path_parses_to_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """SANE_PYPROJECT_PATH becomes a Path override for the pin-table search."""
    monkeypatch.setenv("SANE_PYPROJECT_PATH", "/srv/app/pyproject.toml")
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.sane_pyproject_path is not None
    assert str(settings.sane_pyproject_path) == "/srv/app/pyproject.toml"


def test_master_key_required_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """ENV=production without CONNECTIONS_MASTER_KEY must fail startup."""
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://sane.example")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "")

    with pytest.raises(Exception, match="CONNECTIONS_MASTER_KEY"):
        Settings()  # type: ignore[call-arg]


def test_empty_pyproject_path_means_unset(monkeypatch):
    """An empty SANE_PYPROJECT_PATH (copied from .env.example) is treated as unset."""
    monkeypatch.setenv("SANE_PYPROJECT_PATH", "")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    assert Settings(_env_file=None).sane_pyproject_path is None
