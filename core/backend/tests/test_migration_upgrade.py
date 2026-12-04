"""Running Sane's track from the package: ``upgrade_database`` and ``db upgrade``.

Sane's migrations ship inside ``sane_core`` (``sane_core/alembic``), so an app
that installs sane-core runs Sane's track with no checkout and no ini file,
then its own track.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util import CommandError

from sane_core import migrations
from sane_core.cli import db as db_cli
from sane_core.cli.__main__ import main
from sane_core.config import get_settings
from sane_core.migrations import SANE_SCRIPT_LOCATION, sane_config, upgrade_database
from tests.test_migration_app_type import BACKEND, _tables
from tests.test_migration_tracks import _version

SANE_HEAD = ScriptDirectory.from_config(sane_config()).get_current_head()

_APP_INI = """\
[alembic]
script_location = alembic
prepend_sys_path = .
path_separator = os
"""

_APP_ENV = """\
from sane_core.migrations import run_track
from tests.fakes.demo_app import SCHEMA

run_track(schema=SCHEMA, target_metadata=None)
"""

_APP_REVISION = """\
revision = "d0001"
down_revision = None


def upgrade():
    pass


def downgrade():
    pass
"""


@pytest.fixture
def use_database(monkeypatch: pytest.MonkeyPatch):
    def use(url: str) -> None:
        monkeypatch.setenv("DATABASE_URL", url)
        get_settings.cache_clear()

    return use


def _app_folder(root: Path) -> Path:
    """An app's backend folder: alembic.ini with a relative script_location."""
    (root / "alembic" / "versions").mkdir(parents=True)
    (root / "alembic.ini").write_text(_APP_INI)
    (root / "alembic" / "env.py").write_text(_APP_ENV)
    (root / "alembic" / "versions" / "d0001_start.py").write_text(_APP_REVISION)
    return root


def test_sanes_track_ships_inside_the_package() -> None:
    assert SANE_SCRIPT_LOCATION.parent == Path(migrations.__file__).resolve().parent
    assert (SANE_SCRIPT_LOCATION / "env.py").is_file()
    assert (SANE_SCRIPT_LOCATION / "script.py.mako").is_file()
    # The development alembic.ini points at the same folder.
    ini = Config(str(BACKEND / "alembic.ini"))
    assert Path(ScriptDirectory.from_config(ini).dir).resolve() == SANE_SCRIPT_LOCATION


async def test_fresh_database_gets_sanes_schema_and_head(
    empty_database_url: str, use_database
) -> None:
    db = empty_database_url
    use_database(db)
    await asyncio.to_thread(upgrade_database)

    assert {"users", "tenants", "alembic_version"} <= await _tables(db, "sane")
    assert await _version(db, "sane") == [(SANE_HEAD,)]
    assert await _tables(db) == set()  # nothing in public


async def test_then_the_apps_track_runs_from_its_own_folder(
    empty_database_url: str, use_database, tmp_path: Path
) -> None:
    db = empty_database_url
    use_database(db)
    app = _app_folder(tmp_path / "app")
    before = Path.cwd()

    await asyncio.to_thread(upgrade_database, app / "alembic.ini")

    assert await _version(db, "sane") == [(SANE_HEAD,)]
    assert await _version(db, "demo") == [("d0001",)]
    assert Path.cwd() == before  # the folder change is undone


def test_sanes_own_ini_is_not_run_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        migrations.command,
        "upgrade",
        lambda config, revision: calls.append(config.get_main_option("script_location")),
    )
    upgrade_database(BACKEND / "alembic.ini")
    assert calls == [str(SANE_SCRIPT_LOCATION)]


# ---------------------------------------------------------------------------
# python -m sane_core.cli db upgrade
# ---------------------------------------------------------------------------


@pytest.fixture
def upgrades(monkeypatch: pytest.MonkeyPatch) -> list[Path | None]:
    seen: list[Path | None] = []
    monkeypatch.setattr(db_cli, "upgrade_database", seen.append)
    return seen


def test_cli_runs_only_sanes_track_without_an_app_ini(
    upgrades, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["db", "upgrade"]) == 0
    assert upgrades == [None]
    assert "no app alembic.ini" in capsys.readouterr().out


def test_cli_finds_the_apps_ini_in_the_current_folder(
    upgrades, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys
) -> None:
    app = _app_folder(tmp_path)
    monkeypatch.chdir(app)
    assert main(["db", "upgrade"]) == 0
    assert upgrades == [Path("alembic.ini")]
    assert "then ran the track in alembic.ini" in capsys.readouterr().out


def test_cli_takes_the_apps_ini(upgrades, tmp_path: Path) -> None:
    app = _app_folder(tmp_path)
    assert main(["db", "upgrade", "--app-config", str(app / "alembic.ini")]) == 0
    assert upgrades == [app / "alembic.ini"]


def test_cli_refuses_a_missing_ini(upgrades, tmp_path: Path, capsys) -> None:
    assert main(["db", "upgrade", "--app-config", str(tmp_path / "nope.ini")]) == 1
    assert upgrades == []
    assert "No such file" in capsys.readouterr().err


def test_cli_reports_a_failed_migration(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    def fail(_app_config: Path | None) -> None:
        raise CommandError("Can't locate revision identified by 'x'")

    monkeypatch.setattr(db_cli, "upgrade_database", fail)
    monkeypatch.chdir(BACKEND.parent)
    assert main(["db", "upgrade"]) == 1
    assert "Migration failed: Can't locate revision" in capsys.readouterr().err


def test_cli_shows_alembics_progress_when_logging_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, alembic_log = logging.getLogger(), logging.getLogger("alembic")
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(alembic_log, "level", alembic_log.level)
    db_cli._show_progress()
    assert root.handlers
    assert alembic_log.level == logging.INFO


@pytest.mark.parametrize("scheme", ["postgresql+asyncpg", "postgresql", "postgres"])
async def test_cli_upgrades_a_fresh_database_from_any_folder(
    empty_database_url: str, tmp_path: Path, scheme: str
) -> None:
    """The real command, run where no Sane checkout or ini is in sight.

    A driverless postgresql:// or postgres:// URL works too: Sane sets the
    asyncpg driver, so the migrations never open it with psycopg.
    """
    url = empty_database_url.replace("postgresql+asyncpg://", f"{scheme}://", 1)
    assert url.startswith(f"{scheme}://")
    env = {**os.environ, "DATABASE_URL": url, "ENV": "test", "SECRET_KEY": "a" * 64}
    done = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "sane_core.cli", "db", "upgrade"],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert f"-> {SANE_HEAD}" in done.stderr
    assert "Sane's track is at head" in done.stdout
    assert await _version(empty_database_url, "sane") == [(SANE_HEAD,)]
