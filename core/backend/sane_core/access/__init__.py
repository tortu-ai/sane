# SPDX-License-Identifier: Apache-2.0
"""``sane_core.access``: roles, permissions and the checks that use them.

* :mod:`~sane_core.access.registry`: which permissions and roles exist.
* :mod:`~sane_core.access.checker`: whether a user may do something in a group.
* :mod:`~sane_core.access.deps`: the same check as a FastAPI dependency, and
  :func:`require_sane_admin` for instance-wide admin routes.
"""

from __future__ import annotations

from sane_core.access.checker import (
    CasbinChecker,
    PermissionChecker,
    TableChecker,
    approved_role,
    check_permission,
    get_permission_checker,
    set_permission_checker,
)
from sane_core.access.deps import (
    SaneAdmin,
    SaneAdminRequiredError,
    require_permission,
    require_sane_admin,
)
from sane_core.access.registry import (
    ADMIN_ROLE,
    SANE,
    SANE_ADMIN_PERMISSIONS,
    SANE_PERMISSIONS,
    SANE_ROLES,
    AccessClashError,
    AccessRegistry,
    PermissionSpec,
    RoleSpec,
    get_access_registry,
    reset_access_registry,
)

__all__ = [
    "ADMIN_ROLE",
    "SANE",
    "SANE_ADMIN_PERMISSIONS",
    "SANE_PERMISSIONS",
    "SANE_ROLES",
    "AccessClashError",
    "AccessRegistry",
    "CasbinChecker",
    "PermissionChecker",
    "PermissionSpec",
    "RoleSpec",
    "SaneAdmin",
    "SaneAdminRequiredError",
    "TableChecker",
    "approved_role",
    "check_permission",
    "get_access_registry",
    "get_permission_checker",
    "require_permission",
    "require_sane_admin",
    "reset_access_registry",
    "set_permission_checker",
]
