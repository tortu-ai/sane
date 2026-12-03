"""Sane operator CLI — ``python -m sane_core.cli <subcommand>``.

Subcommands
-----------
admin grant <email> [--force]
    Promote a user to Sane admin. ``--force`` is required if the target has
    an active session (prevents silent privilege escalation mid-session).

admin revoke <email>
    Demote a user from Sane admin.

jobs worker [--queue NAME] [--concurrency N] [--once]
    Run background tasks and periodic tasks (sane_core.jobs).

See ADR-0008 §2 for the admin-role model.
"""
