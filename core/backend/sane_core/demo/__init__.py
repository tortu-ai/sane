# SPDX-License-Identifier: Apache-2.0
"""Demo mode: run an app's demo site on its own code, with fake data that resets itself.

With ``DEMO`` on, the frontend shows a "data resets" banner and a one-click
"try the demo" sign-in, the job worker resets the demo data on
``DEMO_RESET_CRON``, and ``python -m sane_core.cli demo seed|reset`` does it by
hand. Apps add their own rows with :func:`register_demo_seeder`. See
``docs/DEMO.md``.
"""

from sane_core.demo.banner import DemoInfo, demo_info
from sane_core.demo.errors import DemoNotSeededError, DemoOffError, DemoResetRefusedError
from sane_core.demo.models import DemoMark, DemoMarkKind
from sane_core.demo.registry import (
    DemoConfigError,
    DemoContext,
    DemoScope,
    DemoSeeder,
    all_seeders,
    plugin_seeders,
    register_demo_seeder,
    registered_seeders,
    reset_demo_seeders_for_testing,
)
from sane_core.demo.service import (
    DEMO_GROUP_SLUG,
    DEMO_SEED,
    DEMO_SIGN_IN_EMAIL,
    DEMO_USER_EMAILS,
    DemoSeedResult,
    check_demo_on,
    check_demo_reset_allowed,
    demo_scope,
    get_demo_group_id,
    get_demo_sign_in_user,
    is_demo_seeded,
    reset_demo,
    seed_demo,
    wipe_demo,
)

__all__ = [
    "DEMO_GROUP_SLUG",
    "DEMO_SEED",
    "DEMO_SIGN_IN_EMAIL",
    "DEMO_USER_EMAILS",
    "DemoConfigError",
    "DemoContext",
    "DemoInfo",
    "DemoMark",
    "DemoMarkKind",
    "DemoNotSeededError",
    "DemoOffError",
    "DemoResetRefusedError",
    "DemoScope",
    "DemoSeedResult",
    "DemoSeeder",
    "all_seeders",
    "check_demo_on",
    "check_demo_reset_allowed",
    "demo_info",
    "demo_scope",
    "get_demo_group_id",
    "get_demo_sign_in_user",
    "is_demo_seeded",
    "plugin_seeders",
    "register_demo_seeder",
    "registered_seeders",
    "reset_demo",
    "reset_demo_seeders_for_testing",
    "seed_demo",
    "wipe_demo",
]
