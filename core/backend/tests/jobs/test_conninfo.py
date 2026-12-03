"""DATABASE_URL (SQLAlchemy + asyncpg) becomes a psycopg / libpq conninfo."""

from __future__ import annotations

import pytest
from psycopg.conninfo import conninfo_to_dict

from sane_core.jobs import JOBS_SCHEMA, JobsConfigError, conninfo_from_database_url


def _parts(url: str, **kwargs) -> dict:
    return conninfo_to_dict(conninfo_from_database_url(url, **kwargs))


def test_basic_url_with_search_path() -> None:
    parts = _parts("postgresql+asyncpg://sane:secret@db.internal:5433/app")
    assert parts == {
        "host": "db.internal",
        "port": "5433",
        "dbname": "app",
        "user": "sane",
        "password": "secret",
        "options": f"-c search_path={JOBS_SCHEMA}",
    }


def test_password_is_decoded_and_quoted() -> None:
    parts = _parts("postgresql+asyncpg://sane:p%40ss%20w%27rd@localhost/app")
    assert parts["password"] == "p@ss w'rd"


def test_no_schema_leaves_options_out() -> None:
    parts = _parts("postgresql+asyncpg://localhost/app", schema=None)
    assert parts == {"host": "localhost", "dbname": "app"}


def test_plain_postgresql_url_works_too() -> None:
    assert _parts("postgresql://u@h/d", schema=None) == {"host": "h", "dbname": "d", "user": "u"}


def test_empty_password_is_kept() -> None:
    assert _parts("postgresql+asyncpg://u:@h/d", schema=None)["password"] == ""


@pytest.mark.parametrize(
    ("ssl", "mode"),
    [
        ("require", "require"),
        ("verify-full", "verify-full"),
        ("true", "require"),
        ("False", "disable"),
    ],
)
def test_asyncpg_ssl_becomes_sslmode(ssl: str, mode: str) -> None:
    assert _parts(f"postgresql+asyncpg://h/d?ssl={ssl}")["sslmode"] == mode


def test_libpq_params_pass_through_and_asyncpg_only_ones_are_dropped() -> None:
    parts = _parts(
        "postgresql+asyncpg://u@/d?host=/var/run/postgresql&application_name=sane"
        "&connect_timeout=5&prepared_statement_cache_size=0"
    )
    assert parts["host"] == "/var/run/postgresql"
    assert parts["application_name"] == "sane"
    assert parts["connect_timeout"] == "5"
    assert "prepared_statement_cache_size" not in parts


def test_existing_options_keep_and_gain_the_search_path() -> None:
    parts = _parts("postgresql+asyncpg://h/d?options=-c%20statement_timeout%3D5000")
    assert parts["options"] == f"-c statement_timeout=5000 -c search_path={JOBS_SCHEMA}"


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("not a url", "not a valid database URL"),
        ("sqlite+aiosqlite:///x.db", "need a Postgres DATABASE_URL"),
        ("postgresql+asyncpg://h/d?ssl=sometimes", "not a libpq sslmode"),
        ("postgresql+asyncpg://h/d?frobnicate=1", "does not understand"),
        ("postgresql+asyncpg://h/d?sslmode=require&sslmode=disable", "more than once"),
    ],
)
def test_refuses_what_it_cannot_carry(url: str, message: str) -> None:
    with pytest.raises(JobsConfigError, match=message):
        conninfo_from_database_url(url)


def test_error_never_shows_the_password() -> None:
    with pytest.raises(JobsConfigError) as caught:
        conninfo_from_database_url("postgresql+asyncpg://u:topsecret@h/d?frobnicate=1")
    assert "topsecret" not in str(caught.value)
