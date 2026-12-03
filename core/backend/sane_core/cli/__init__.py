"""Sane operator CLI — ``python -m sane_core.cli <subcommand>``.

Subcommands
-----------
admin grant <email> [--force]
    Promote a user to Sane admin. ``--force`` is required if the target has
    an active session (prevents silent privilege escalation mid-session).

admin revoke <email>
    Demote a user from Sane admin.

db upgrade [--app-config ALEMBIC_INI]
    Run Sane's migration track from the installed package, then the app's
    own track (its alembic.ini, given or found in the current folder).

demo seed [--seed N]
    Make the demo data if it isn't there yet (DEMO=true; docs/DEMO.md).

demo reset [--seed N]
    Wipe the demo data and make it again (DEMO=true; with ENV=production also
    DEMO_ALLOW_PRODUCTION_RESET=true).

jobs worker [--queue NAME] [--concurrency N] [--once]
    Run background tasks and periodic tasks (sane_core.jobs).

See ADR-0008 §2 for the admin-role model.
"""
