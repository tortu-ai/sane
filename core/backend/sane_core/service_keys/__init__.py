# SPDX-License-Identifier: Apache-2.0
"""Service keys: hashed API keys for Helm, app-to-app calls and devices.

* :mod:`~sane_core.service_keys.models`: the ``service_keys`` table.
* :mod:`~sane_core.service_keys.service`: issue, list, revoke, authenticate.
* :mod:`~sane_core.service_keys.deps`: :func:`require_service_permission`.
"""

from __future__ import annotations

from sane_core.service_keys.deps import GROUP_HEADER, require_service_permission
from sane_core.service_keys.models import ServiceKey, ServiceKeyOwnerKind
from sane_core.service_keys.service import (
    IssuedServiceKey,
    ServiceKeyForbiddenError,
    ServiceKeyInvalidError,
    ServiceKeyOwner,
    ServicePrincipal,
    authenticate_service_key,
    check_service_permission,
    issue_service_key,
    list_service_keys,
    revoke_service_key,
)

__all__ = [
    "GROUP_HEADER",
    "IssuedServiceKey",
    "ServiceKey",
    "ServiceKeyForbiddenError",
    "ServiceKeyInvalidError",
    "ServiceKeyOwner",
    "ServiceKeyOwnerKind",
    "ServicePrincipal",
    "authenticate_service_key",
    "check_service_permission",
    "issue_service_key",
    "list_service_keys",
    "require_service_permission",
    "revoke_service_key",
]
