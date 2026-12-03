# SPDX-License-Identifier: Apache-2.0
"""Tenancy error surface — the firewall's slug→status subset over the shared
substrate envelope.

The ``{error, message, hint?, trace_id}`` envelope and its ``error_response``
builder were hoisted to :mod:`sane_core.errors` (roadmap P3) so core routes and
the tenancy firewall share one shape. This module now re-exports them and keeps
only the firewall-scoped :data:`SLUG_STATUS` (the ``persona_*`` outcomes) as the
tenancy public contract — ``persona_required`` / ``persona_forbidden`` are the
two firewall 403s and ``persona_not_found`` is the 404 an app may reuse. Actual
status resolution happens against the substrate map, which is a superset.
"""

from __future__ import annotations

from sane_core.errors import envelope, error_response

__all__ = ["SLUG_STATUS", "envelope", "error_response"]

# Firewall-scoped slug -> default HTTP status (promoted subset of CF's map). The
# substrate map in :mod:`sane_core.errors` is a superset used for resolution.
SLUG_STATUS: dict[str, int] = {
    "persona_required": 403,
    "group_required": 403,
    "group_forbidden": 403,
    "persona_forbidden": 403,
    "persona_not_found": 404,
    # Admin account-switch surface (P4): the caller's REAL identity is not a
    # sane-admin. 403 (authenticated, but not permitted) — never 404.
    "admin_required": 403,
}
