# SPDX-License-Identifier: Apache-2.0
"""Errors for demo mode, on the shared error envelope (``sane_core.errors``)."""

from __future__ import annotations

from sane_core.errors import SaneError

_SEED_HINT = "Run 'python -m sane_core.cli demo seed' once, or wait for the next reset."


class DemoOffError(SaneError):
    """A demo action was asked for while ``DEMO`` is off."""

    slug = "demo_off"
    status = 409

    def __init__(self) -> None:
        super().__init__(
            "Demo mode is off, so there is no demo data to seed or reset.",
            hint="Set DEMO=true on the demo site only.",
        )


class DemoResetRefusedError(SaneError):
    """The demo reset was asked for in production without the explicit setting."""

    slug = "demo_reset_refused"
    status = 403

    def __init__(self) -> None:
        super().__init__(
            "The demo reset deletes data, so it does not run with ENV=production on its own.",
            hint=(
                "On a demo site (which runs in production), also set "
                "DEMO_ALLOW_PRODUCTION_RESET=true. Never set it anywhere else."
            ),
        )


class DemoNotSeededError(SaneError):
    """The one-click demo sign-in was used before the demo data exists."""

    slug = "demo_not_seeded"
    status = 503

    def __init__(self) -> None:
        super().__init__("The demo isn't ready yet: its data hasn't been made.", hint=_SEED_HINT)
