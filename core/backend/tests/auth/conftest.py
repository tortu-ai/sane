# SPDX-License-Identifier: Apache-2.0
"""Fixtures for the two-step sign-in tests: an encryption key and a fixed clock."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from cryptography.fernet import Fernet

from sane_core.auth import two_step
from sane_core.config import get_settings
from sane_core.connections import crypto

# A fixed moment in the middle of a 30-second step, so a test never crosses
# into the next step by accident.
_START = 1_800_000_015.0


@dataclass
class Clock:
    now: float = _START

    def advance(self, seconds: float) -> None:
        self.now += seconds

    @property
    def step(self) -> int:
        return two_step.current_step(self.now)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[Clock]:
    """Freeze two-step's clock; ``clock.advance(30)`` moves one step on."""
    fixed = Clock()
    monkeypatch.setattr(two_step, "_now", lambda: fixed.now)
    yield fixed


@pytest.fixture
def two_step_key(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Configure a Fernet key: TOTP secrets are encrypted with the connections keys."""
    monkeypatch.setenv("CONNECTIONS_MASTER_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    crypto.reset_cache()
    yield
    crypto.reset_cache()


def totp_code(secret: str, step: int) -> str:
    """The authenticator app's code for ``step``."""
    return two_step._totp(secret).generate_otp(step)
