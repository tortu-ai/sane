"""ASVS 5.0 Level 1 checks that need Sane's own source or settings.

The HTTP checks every app can run are in ``sane_core.testing.asvs.checks``
(collected by ``tests/test_asvs.py``). These stay here because they read
``sane_core``'s source, build a production app or migrate a fresh database,
none of which an app's test run can do for Sane.
"""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import asyncpg
import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.engine import make_url

import sane_core
from sane_core.config import get_settings
from sane_core.main import create_sane_app
from sane_core.migrations import upgrade_database
from sane_core.testing import asvs as asvs_plugin

PACKAGE = Path(sane_core.__file__).resolve().parent
ONE_YEAR = 31_536_000


def _sources() -> list[tuple[str, ast.Module]]:
    """Every module of sane_core except its migration scripts and test helpers."""
    skip = (PACKAGE / "alembic" / "versions", PACKAGE / "testing")
    return [
        (str(path.relative_to(PACKAGE)), ast.parse(path.read_text(), filename=str(path)))
        for path in sorted(PACKAGE.rglob("*.py"))
        if not any(path.is_relative_to(s) for s in skip)
    ]


def _calls(tree: ast.Module):
    return (node for node in ast.walk(tree) if isinstance(node, ast.Call))


def _name(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return f"{_name(func.value)}.{func.attr}"
    return ""


# The one SQL text built from a value: the schema name, which _own_schema
# checks against [a-z][a-z0-9_]* before any statement is built.
_CHECKED_SQL_SITES = {("migrations.py", "create_schema")}


@pytest.mark.asvs("V1.2.4")
def test_sql_text_is_never_built_from_input() -> None:
    """Raw SQL is a string literal (with bound parameters), never built at run time."""
    found = []
    for path, tree in _sources():
        for call in _calls(tree):
            name = _name(call.func)
            if name.endswith("exec_driver_sql"):
                found.append((path, call.lineno, name))
            if name not in {"text", "sqlalchemy.text", "sa.text"} or not call.args:
                continue
            arg = call.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                continue
            if isinstance(arg, ast.Name) and (path, arg.id) in _CHECKED_SQL_SITES:
                continue
            found.append((path, call.lineno, ast.unparse(arg)))
    assert not found


@pytest.mark.asvs("V1.3.2")
def test_no_dynamic_code_execution() -> None:
    """sane_core never calls eval, exec or compile on a string."""
    found = [
        (path, call.lineno, _name(call.func))
        for path, tree in _sources()
        for call in _calls(tree)
        if _name(call.func) in {"eval", "exec", "compile", "builtins.eval", "builtins.exec"}
    ]
    assert not found


@pytest.mark.asvs("V11.4.1")
def test_no_md5_or_sha1() -> None:
    """No hashlib MD5 or SHA-1, whether called by name or through hashlib.new."""
    weak = {"md5", "sha1"}
    found = []
    for path, tree in _sources():
        for call in _calls(tree):
            name = _name(call.func)
            if name.split(".")[-1] in weak and name.startswith("hashlib"):
                found.append((path, call.lineno, name))
            if name == "hashlib.new" and call.args:
                arg = call.args[0]
                if not (isinstance(arg, ast.Constant) and str(arg.value).lower() not in weak):
                    found.append((path, call.lineno, ast.unparse(arg)))
    assert not found


@pytest.mark.asvs("V3.4.1")
async def test_production_app_sends_hsts_for_at_least_a_year(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With ENV=production, every API answer carries HSTS with max-age of a year or more."""
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://app.example")
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    app = create_sane_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://test") as client:
        responses = [
            await client.get("/api/v1/health"),
            await client.get("/api/v1/auth/me"),
            await client.get("/api/v1/no-such-route"),
        ]
    for resp in responses:
        hsts = resp.headers["strict-transport-security"]
        max_age = dict(part.strip().split("=", 1) for part in hsts.split(";") if "=" in part)[
            "max-age"
        ]
        assert int(max_age) >= ONE_YEAR, hsts


@pytest.mark.asvs("V6.3.2")
async def test_migrations_create_no_accounts(
    empty_database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A freshly migrated database has no user to sign in as (no default admin)."""
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    get_settings.cache_clear()
    await asyncio.to_thread(upgrade_database)
    dsn = make_url(empty_database_url).set(drivername="postgresql")
    conn = await asyncpg.connect(dsn.render_as_string(hide_password=False))
    try:
        assert await conn.fetchval("SELECT count(*) FROM sane.users") == 0
    finally:
        await conn.close()


# ---------------------------------------------------------------------------
# The asvs marker itself (sane_core.testing.asvs)
# ---------------------------------------------------------------------------


class _Item:
    nodeid = "tests/test_x.py::test_x"

    def __init__(self, *args: object, **kwargs: object) -> None:
        self.mark = pytest.mark.asvs(*args, **kwargs).mark

    def iter_markers(self, name: str):
        return iter([self.mark] if name == "asvs" else [])


@pytest.mark.parametrize(
    ("args", "kwargs"),
    [((), {}), (("6.2.1",), {}), (("V6.2",), {}), (("V6.2.1", 3), {}), (("V6.2.1",), {"x": 1})],
)
def test_the_marker_needs_real_ids(args: tuple, kwargs: dict) -> None:
    with pytest.raises(pytest.UsageError, match="asvs marker needs ids"):
        asvs_plugin.pytest_collection_modifyitems([_Item(*args, **kwargs)])


def test_the_marker_takes_several_ids() -> None:
    asvs_plugin.pytest_collection_modifyitems([_Item("V6.2.1", "V15.3.1")])
