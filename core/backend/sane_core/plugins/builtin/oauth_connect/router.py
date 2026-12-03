# SPDX-License-Identifier: Apache-2.0
"""The oauth-connect plugin's one router.

The plugin host mounts it at ``/api/v1/auth`` (``api_prefix = "/auth"``),
inside its route error boundary, so the sign-in URLs are the same ones
core served before the move:

- ``GET  /api/v1/auth/oauth/{provider}/authorize``
- ``GET  /api/v1/auth/oauth/{provider}/callback``
- ``POST /api/v1/auth/magic-link/request``
- ``POST /api/v1/auth/magic-link/verify``

and the routes for connecting outside accounts:

- ``GET  /api/v1/auth/connect/providers``
- ``GET  /api/v1/auth/connect/{provider}/start``
- ``GET  /api/v1/auth/connect/{provider}/callback``
"""

from __future__ import annotations

from fastapi import APIRouter

from sane_core.plugins.builtin.oauth_connect.connect import router as connect_router
from sane_core.plugins.builtin.oauth_connect.magic_link import router as magic_link_router
from sane_core.plugins.builtin.oauth_connect.oauth import router as oauth_router

router = APIRouter()
router.include_router(oauth_router)
router.include_router(magic_link_router)
router.include_router(connect_router)
