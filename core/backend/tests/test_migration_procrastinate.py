"""The jobs migration creates procrastinate's schema, and drops it again."""

from __future__ import annotations

import os
import subprocess
import sys

from tests.test_migration_app_type import BACKEND, _alembic, _rows, _tables


async def _schemas(url: str) -> set[str]:
    return {name for (name,) in await _rows(url, "SELECT nspname FROM pg_namespace")}


async def test_procrastinate_schema_upgrade_and_downgrade(empty_database_url: str) -> None:
    db = empty_database_url
    _alembic(db, "upgrade", "d24ca4ea7cc2")
    assert "procrastinate" in await _schemas(db)
    # Sane's tables stay where they were; the search_path was put back.
    assert {"users", "audit_events", "alembic_version"} <= await _tables(db, "sane")
    functions = await _rows(
        db,
        "SELECT count(*) FROM pg_proc WHERE pronamespace = 'procrastinate'::regnamespace",
    )
    assert functions[0][0] > 0

    _alembic(db, "downgrade", "68c07f783a8b")
    assert "procrastinate" not in await _schemas(db)
    assert "audit_events" in await _tables(db, "sane")


def test_offline_sql_creates_the_schema() -> None:
    """``alembic upgrade --sql`` writes the same script for a DBA to run (no connection)."""
    env = {**os.environ, "ENV": "test", "SECRET_KEY": "a" * 64}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "68c07f783a8b:d24ca4ea7cc2", "--sql"],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    sql = result.stdout
    assert "CREATE SCHEMA procrastinate;" in sql
    assert sql.index("SET LOCAL search_path TO procrastinate;") < sql.index(
        "CREATE TABLE procrastinate_jobs"
    )
    assert "RESET search_path;" in sql
