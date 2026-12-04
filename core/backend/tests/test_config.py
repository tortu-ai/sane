"""Tests for Settings validation and CORS parsing."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from sane_core.config import Settings, asyncpg_url, get_settings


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


@pytest.mark.asvs("V3.4.2")
def test_cors_wildcard_rejected_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """ENV=production + '*' in ALLOWED_ORIGINS must fail startup."""
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())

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


def test_master_key_required_in_development(monkeypatch: pytest.MonkeyPatch) -> None:
    """Development refuses to start without CONNECTIONS_MASTER_KEY too."""
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "")

    with pytest.raises(Exception, match="CONNECTIONS_MASTER_KEY is required"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_master_key_may_be_empty_under_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """ENV=test is the one place an empty key is allowed."""
    monkeypatch.setenv("ENV", "test")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "")

    assert Settings(_env_file=None).connections_master_key == ""  # type: ignore[call-arg]


@pytest.mark.parametrize("env", ["development", "production", "test"])
def test_malformed_master_key_fails_at_startup(monkeypatch: pytest.MonkeyPatch, env: str) -> None:
    """A key that isn't a Fernet key fails at startup, not at the first encrypt."""
    monkeypatch.setenv("ENV", env)
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://sane.example")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", "not-a-fernet-key")

    with pytest.raises(Exception, match="not a valid Fernet key"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_valid_master_key_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "a" * 64)
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", key)

    assert Settings(_env_file=None).connections_master_key == key  # type: ignore[call-arg]


@pytest.mark.parametrize("env", ["development", "production", "test"])
@pytest.mark.parametrize(
    "url",
    [
        "sqlite+aiosqlite:///./sane.db",
        "sqlite+aiosqlite:////data/sane.db",
        "SQLite:///:memory:",
    ],
)
def test_sqlite_database_url_refused_in_every_env(
    monkeypatch: pytest.MonkeyPatch, env: str, url: str
) -> None:
    """Sane runs only on Postgres: a SQLite DATABASE_URL fails startup, whatever ENV says."""
    monkeypatch.setenv("ENV", env)
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("DATABASE_URL", url)
    with pytest.raises(ValueError, match="runs only on Postgres"):
        Settings()


def test_non_postgres_database_url_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql+aiomysql://u:p@localhost/sane")
    with pytest.raises(ValueError, match="must be a Postgres URL"):
        Settings()


def test_postgres_database_url_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    url = "postgresql+asyncpg://sane:pw@db:5432/sane"
    monkeypatch.setenv("DATABASE_URL", url)
    assert Settings().database_url == url


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "PostgreSQL"])
def test_driverless_postgres_url_gets_asyncpg(monkeypatch: pytest.MonkeyPatch, scheme: str) -> None:
    """Hosts hand out postgresql:// or postgres://; the engine and migrations need asyncpg."""
    monkeypatch.setenv("DATABASE_URL", f"{scheme}://sane:p%40ss@db:5432/sane?ssl=require")
    assert Settings().database_url == "postgresql+asyncpg://sane:p%40ss@db:5432/sane?ssl=require"


def test_explicit_driver_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    url = "postgresql+psycopg://sane:pw@db:5432/sane"
    monkeypatch.setenv("DATABASE_URL", url)
    assert Settings().database_url == url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgres://u@h/d", "postgresql+asyncpg://u@h/d"),
        ("postgresql://u@h/d", "postgresql+asyncpg://u@h/d"),
        ("postgresql+asyncpg://u@h/d", "postgresql+asyncpg://u@h/d"),
        ("postgresql+psycopg://u@h/d", "postgresql+psycopg://u@h/d"),
        ("mysql://u@h/d", "mysql://u@h/d"),
    ],
)
def test_asyncpg_url(url: str, expected: str) -> None:
    assert asyncpg_url(url) == expected
