# SPDX-License-Identifier: Apache-2.0
"""Demo data by hand: ``python -m sane_core.cli demo seed|reset``.

``seed`` makes the demo data if it isn't there yet (run it once when a demo
site is deployed); ``reset`` wipes it and seeds it again, as the worker's
periodic job does. Both load the plugins and import ``JOBS_MODULES`` first, so
every app's and plugin's seeder runs. Both need ``DEMO`` on; ``reset`` with
``ENV=production`` also needs ``DEMO_ALLOW_PRODUCTION_RESET``. See
docs/DEMO.md.
"""

from __future__ import annotations

import argparse
import sys

from sane_core.config import get_settings
from sane_core.database import get_sessionmaker
from sane_core.demo.errors import DemoOffError, DemoResetRefusedError
from sane_core.demo.service import DEMO_SEED, DemoSeedResult, reset_demo, seed_demo
from sane_core.jobs import import_job_modules
from sane_core.plugins import loader as plugin_loader


def add_demo_subparser(subparsers: argparse._SubParsersAction) -> None:
    demo = subparsers.add_parser("demo", help="Demo-site data (DEMO=true only)")
    sub = demo.add_subparsers(dest="demo_command", required=True)
    seed = sub.add_parser("seed", help="Make the demo data if it isn't there yet")
    reset = sub.add_parser("reset", help="Wipe the demo data and make it again")
    for command in (seed, reset):
        command.add_argument(
            "--seed",
            type=int,
            default=DEMO_SEED,
            metavar="N",
            help=f"Seed for the fake values (default {DEMO_SEED}; same seed, same data).",
        )
    seed.set_defaults(func=_run_seed)
    reset.set_defaults(func=_run_reset)


def _prepare() -> None:
    """Load what registers seeders: the plugins, and the app's JOBS_MODULES."""
    plugin_loader.ensure_loaded()
    import_job_modules(get_settings().jobs_module_list)


def _report(result: DemoSeedResult) -> None:
    seeders = ", ".join(result.seeders) or "none"
    print(
        f"Made {result.users} demo user(s), the demo group and {result.posts} post(s); "
        f"app and plugin seeders: {seeders}."
    )


async def _run_seed(args: argparse.Namespace) -> int:
    _prepare()
    try:
        async with get_sessionmaker()() as db:
            result = await seed_demo(db, seed=args.seed)
            await db.commit()
    except DemoOffError as exc:
        print(f"{exc} {exc.hint}", file=sys.stderr)
        return 1
    if not result.created:
        print("The demo data is already there; nothing to do. Use 'demo reset' to remake it.")
        return 0
    _report(result)
    return 0


async def _run_reset(args: argparse.Namespace) -> int:
    _prepare()
    try:
        async with get_sessionmaker()() as db:
            result = await reset_demo(db, seed=args.seed)
            await db.commit()
    except (DemoOffError, DemoResetRefusedError) as exc:
        print(f"{exc} {exc.hint}", file=sys.stderr)
        return 1
    print("Wiped the demo data.")
    _report(result)
    return 0
