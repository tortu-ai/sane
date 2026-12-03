"""H4 regression: the helm->sane rename must rewrite app_type by member NAME.

``registered_apps.app_type`` is a non-native Enum, which stores member names
(``'HELM_APP'``). The 0.3.0 migration once updated by value (``'helm-app'``),
so upgraded rows kept ``'HELM_APP'`` and failed to load.
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]


def _alembic(db: Path, *args: str) -> None:
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{db}",
        "ENV": "test",
        "SECRET_KEY": "a" * 64,
    }
    subprocess.run(  # noqa: S603 - fixed argv, test-only
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
    )


def _insert_filled(conn: sqlite3.Connection, table: str, values: dict) -> None:
    """Insert a row, filling any other NOT NULL column with a dummy value."""
    row = dict(values)
    for _cid, name, ctype, notnull, default, _pk in conn.execute(f"PRAGMA table_info({table})"):
        if name in row or not notnull or default is not None:
            continue
        t = (ctype or "").upper()
        if "BOOL" in t or "INT" in t:
            row[name] = 0
        elif "JSON" in t:
            row[name] = "{}"
        elif "DATE" in t or "TIME" in t:
            row[name] = "2026-01-01 00:00:00"
        else:
            row[name] = f"x-{name}"
    cols = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    sql = f"INSERT INTO {table} ({cols}) VALUES ({marks})"  # noqa: S608 - test fixture
    conn.execute(sql, list(row.values()))


@pytest.mark.parametrize("stuck", [False, True])
def test_upgrade_rewrites_helm_app_type(tmp_path: Path, stuck: bool) -> None:
    db = tmp_path / "m.db"
    # Stop just before the rename (or just after it, to model a database that
    # ran the old broken version and needs the repair migration).
    _alembic(db, "upgrade", "fee5648aabcb")
    conn = sqlite3.connect(db)
    _insert_filled(conn, "users", {"id": "u1", "email": "a@example.com"})
    _insert_filled(
        conn,
        "registered_apps",
        {
            "id": "a1",
            "owner_id": "u1",
            "manifest_id": "m1",
            "name": "app",
            "base_url": "https://app.example.com",
            "app_type": "HELM_APP",
            "status": "UNKNOWN",
            "manifest": "{}",
        },
    )
    conn.commit()
    if stuck:
        # Model the old broken rename: schema moved on, row kept HELM_APP.
        conn.close()
        _alembic(db, "upgrade", "d2e3f4a5b6c7")
        conn = sqlite3.connect(db)
        conn.execute("UPDATE registered_apps SET app_type='HELM_APP'")
        conn.commit()
    conn.close()

    _alembic(db, "upgrade", "head")

    conn = sqlite3.connect(db)
    (app_type,) = conn.execute("SELECT app_type FROM registered_apps").fetchone()
    conn.close()
    assert app_type == "SANE_APP"
