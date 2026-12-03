"""Database migrations: ``python -m sane_core.cli db upgrade``.

Runs Sane's own migration track from the installed package, then the app's
track when the app's ``alembic.ini`` is given (``--app-config``) or sits in
the current folder. See ``sane_core.migrations.upgrade_database``.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from alembic.util import CommandError

from sane_core.migrations import upgrade_database

# Looked for in the current folder when --app-config is not given.
APP_CONFIG_NAME = "alembic.ini"


def add_db_subparser(subparsers: argparse._SubParsersAction) -> None:
    db = subparsers.add_parser("db", help="Database migrations")
    db_sub = db.add_subparsers(dest="db_command", required=True)

    upgrade = db_sub.add_parser(
        "upgrade",
        help="Run Sane's migration track, then the app's",
        description=(
            "Bring Sane's tables (the sane schema) to the installed sane-core's "
            "head, then the app's own track to its head. The database is "
            "DATABASE_URL."
        ),
    )
    upgrade.add_argument(
        "--app-config",
        type=Path,
        metavar="ALEMBIC_INI",
        help=(
            f"The app's alembic.ini (default: ./{APP_CONFIG_NAME} if it exists; "
            "without one only Sane's track runs)"
        ),
    )
    upgrade.set_defaults(func=_run_upgrade)


def _show_progress() -> None:
    """Print Alembic's "Running upgrade" lines unless logging is already set up."""
    if not logging.getLogger().handlers:
        logging.basicConfig(format="%(levelname)-5.5s [%(name)s] %(message)s")
        logging.getLogger("alembic").setLevel(logging.INFO)


def _run_upgrade(args: argparse.Namespace) -> int:
    app_config: Path | None = args.app_config
    if app_config is not None and not app_config.is_file():
        print(f"No such file: {app_config}", file=sys.stderr)
        return 1
    if app_config is None and Path(APP_CONFIG_NAME).is_file():
        app_config = Path(APP_CONFIG_NAME)

    _show_progress()
    try:
        upgrade_database(app_config)
    except CommandError as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1
    if app_config is None:
        print("Sane's track is at head (no app alembic.ini given or found).")
    else:
        print(f"Sane's track is at head; then ran the track in {app_config}.")
    return 0
