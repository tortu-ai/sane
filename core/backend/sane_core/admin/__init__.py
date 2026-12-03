# SPDX-License-Identifier: Apache-2.0
"""The admin API behind the console's admin pages.

* :mod:`~sane_core.admin.service`: paged, filtered reads (users, audit log,
  service keys).
* :mod:`~sane_core.admin.router`: install-wide routes under
  ``/api/v1/admin``, for Sane super admins (plus ``GET /access``, which any
  signed-in user may call to learn which admin pages to show).
* :mod:`~sane_core.admin.group_router`: a group's audit log and service keys
  under ``/api/v1/groups/{group_id}``, for whoever holds ``audit.view`` or
  ``service_keys.manage`` there.

Every write goes through the existing service functions
(:func:`~sane_core.users.service.soft_delete_user`,
:func:`~sane_core.service_keys.issue_service_key`,
:func:`~sane_core.service_keys.revoke_service_key`), which write their own
audit rows.
"""

from __future__ import annotations

from sane_core.admin.group_router import router as group_admin_router
from sane_core.admin.router import router as admin_router

__all__ = ["admin_router", "group_admin_router"]
