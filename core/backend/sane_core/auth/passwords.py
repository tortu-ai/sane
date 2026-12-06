# SPDX-License-Identifier: Apache-2.0
"""The password rules every new password meets.

One place for them, so sign-up and a password change can't drift apart:

* **Length:** :data:`MIN_LENGTH` to :data:`MAX_LENGTH` characters, checked by
  the request models (``RegisterRequest``, ``PasswordChangeRequest``). Any
  characters are allowed; there are no character-class rules (ASVS V6.2.5).
* **Not a common password** (ASVS V6.2.4): :func:`check_new_password` refuses
  one on the bundled list (``data/common_passwords.txt``): the 39,329
  passwords of 8 or more characters among the 100,000 most common in Mark
  Burnett's 10 million passwords set, from SecLists (MIT). Its source, how
  it was cut and its licence are in ``data/common_passwords.LICENSE``. The
  comparison ignores case and surrounding spaces, so ``Password1`` and
  ``password1 `` are refused like ``password1``.

Every route that sets a password calls :func:`check_new_password`: sign-up
(``POST /auth/register``) and the password change (``POST /auth/me/password``).
Sane has no password reset; one added later must call it too.
"""

from __future__ import annotations

from functools import lru_cache
from importlib.resources import files

from sane_core.errors import SaneError

__all__ = [
    "MAX_LENGTH",
    "MIN_LENGTH",
    "CommonPasswordError",
    "check_new_password",
    "common_passwords",
    "is_common_password",
]

#: Shortest password accepted (ASVS V6.2.1).
MIN_LENGTH = 8
#: Longest password accepted. Longer is refused with a 422, never truncated (V6.2.8).
MAX_LENGTH = 256

_LIST = "data/common_passwords.txt"


class CommonPasswordError(SaneError):
    """The new password is on the list of common passwords."""

    slug = "password_too_common"
    status = 422

    def __init__(self) -> None:
        super().__init__(key="sane.error.password_too_common")


def _normalize(password: str) -> str:
    return password.strip().lower()


@lru_cache(maxsize=1)
def common_passwords() -> frozenset[str]:
    """The bundled common passwords, lower-cased. Read from the package once."""
    text = files("sane_core.auth").joinpath(_LIST).read_text(encoding="utf-8")
    return frozenset(_normalize(line) for line in text.splitlines() if line.strip())


def is_common_password(password: str) -> bool:
    """True when *password* is on the common list, ignoring case and outer spaces."""
    return _normalize(password) in common_passwords()


def check_new_password(password: str) -> None:
    """Refuse a new password that is on the common list (:class:`CommonPasswordError`).

    Length is the request model's job; this adds what a model field can't.
    """
    if is_common_password(password):
        raise CommonPasswordError
