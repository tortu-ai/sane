# SPDX-License-Identifier: Apache-2.0
"""Users: profile fields (display name, preferred language) and soft delete.

The ``users`` table itself lives in :mod:`sane_core.auth.models`; this package
holds what a user changes about themselves and how an account is closed.
"""

from __future__ import annotations

from sane_core.users.languages import (
    SUPPORTED_LANGUAGES,
    UnsupportedLanguageError,
    normalize_language_tag,
)
from sane_core.users.service import UNSET, soft_delete_user, update_profile

__all__ = [
    "SUPPORTED_LANGUAGES",
    "UNSET",
    "UnsupportedLanguageError",
    "normalize_language_tag",
    "soft_delete_user",
    "update_profile",
]
