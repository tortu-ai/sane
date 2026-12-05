"""API v1 aggregate router.

Mounts all module routers under ``/api/v1``.
"""

from __future__ import annotations

from fastapi import APIRouter

from sane_core.admin import admin_router, group_admin_router
from sane_core.admin.restart import router as restart_router
from sane_core.api.v1.health import router as health_router
from sane_core.auth.router import router as auth_router
from sane_core.connections.router import router as connections_router
from sane_core.content.router import media_router as content_media_router
from sane_core.content.router import router as content_router
from sane_core.content.router import tags_router as content_tags_router
from sane_core.dev.router import router as dev_router
from sane_core.i18n.router import router as i18n_router
from sane_core.plugins.router import router as plugins_router
from sane_core.plugins.switch_router import router as plugin_switch_router
from sane_core.registry.router import router as registry_router
from sane_core.tenancy.router import router as groups_router
from sane_core.themes.router import router as themes_router
from sane_core.users.picture_router import router as picture_router
from sane_core.users.router import router as account_router
from sane_core.workspace.router import router as workspace_router

api_v1_router = APIRouter()

# Sane App Contract mount point. All contract endpoints derive from this one
# constant — change it here and the routes (and anything importing it) follow.
SANE_CONTRACT_PREFIX = "/sane"

# Core infrastructure endpoints.
api_v1_router.include_router(health_router, tags=["health"])
api_v1_router.include_router(auth_router, prefix="/auth", tags=["auth"])
# The signed-in user's own data: /auth/me/export and /auth/me/delete.
api_v1_router.include_router(account_router, prefix="/auth", tags=["auth"])
# The signed-in user's own profile picture: /auth/me/picture.
api_v1_router.include_router(picture_router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(connections_router, prefix="/connections", tags=["connections"])
api_v1_router.include_router(registry_router, prefix="/registry", tags=["registry"])

# Translations — the screens' extra strings, and admin overrides (sane_core.i18n).
api_v1_router.include_router(i18n_router, prefix="/i18n", tags=["i18n"])

# Groups — create, invite, members and roles (sane_core.tenancy.router).
api_v1_router.include_router(groups_router, prefix="/groups", tags=["groups"])

# Admin pages: install-wide (/admin, Sane super admins) and a group's own audit
# log and service keys (/groups/{id}/audit, /groups/{id}/service-keys).
api_v1_router.include_router(admin_router, prefix="/admin", tags=["admin"])
# Plugin switches and the Restart button (Sane super admins).
api_v1_router.include_router(plugin_switch_router, prefix="/admin/plugins", tags=["admin"])
api_v1_router.include_router(restart_router, prefix="/admin/restart", tags=["admin"])
api_v1_router.include_router(group_admin_router, prefix="/groups", tags=["groups"])

# Sane App Contract — /api/v1/sane/content, /api/v1/sane/content/tags, /api/v1/sane/content/media.
# sane-core's manifest advertises content capability; these endpoints satisfy that contract.
# tags/media sub-routers MUST be registered first: content_router has a
# /{post_id} catch-all that would otherwise shadow /tags and /media.
api_v1_router.include_router(
    content_tags_router, prefix=f"{SANE_CONTRACT_PREFIX}/content/tags", tags=["content"]
)
api_v1_router.include_router(
    content_media_router, prefix=f"{SANE_CONTRACT_PREFIX}/content/media", tags=["content"]
)
api_v1_router.include_router(
    content_router, prefix=f"{SANE_CONTRACT_PREFIX}/content", tags=["content"]
)

# Workspace — publisher + analytics aggregator
api_v1_router.include_router(workspace_router, prefix="/workspace", tags=["workspace"])

# Themes — CRUD + /active + /{id}/activate
api_v1_router.include_router(themes_router, prefix="/themes", tags=["themes"])

# Plugins — read-only manifest listing (Phase 4)
api_v1_router.include_router(plugins_router, prefix="/plugins", tags=["plugins"])

# Developer Tools (ADR-0008) — admin-only, capability-gated endpoints.
api_v1_router.include_router(dev_router, prefix="/dev", tags=["dev"])

# Plugin-owned routes (Design Agent's /plugins/design-agent/* included) are
# mounted by the plugin host — sane_core.plugins.loader — inside a route error
# boundary, during create_sane_app() (feature 002, research R5/R7).
