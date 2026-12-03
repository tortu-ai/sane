"""demo-app — FastAPI application shell.

Scaffolded by sane-cli 2.0.0 against sane-core 1.0.0.

Adopt, don't rebuild (ADR_S0001): the app boots on the sane-core substrate via
``create_sane_app``, inheriting auth, config, the data layer, the plugin host,
CORS, and lifespan — none of which are re-implemented here. This shell only
wires demo-app's OWN routes through ``extra_routers``; the Sane App
Contract endpoints (``/api/v1/health``, ``/api/v1/plugins``) and the substrate
discovery surface come from sane-core for free.

Entry point: ``uv run uvicorn app.main:app --reload`` (dev).
"""

from __future__ import annotations

import logging

from fastapi import APIRouter
from sane_core.main import create_sane_app

from app import __version__
from app.api.v1.well_known import router as well_known_router
from app.config import settings

logger = logging.getLogger(__name__)

# demo-app's OWN routes. This is where the app's domain routers go — add
# them here as the app grows; the substrate shell around them is inherited.
# The one route the scaffold ships is this app's identity manifest (it declares
# demo-app as a sane-app; the substrate's own manifest declares the
# substrate).
app_router = APIRouter()
app_router.include_router(well_known_router)

app = create_sane_app(
    title="demo-app",
    description="demo-app — a Sane app on the sane-core substrate.",
    extra_routers=[app_router],
    # Tenancy is opt-in (roadmap #533): a single-tenant app boots without the
    # persona firewall. Flip to enable_tenancy=True when demo-app adopts
    # tenancy.
    enable_tenancy=False,
)

# Hub-mode flag (SANE_HUB_ENABLED) — Constitution §V: spoke by default, one
# hub per network, advisory enforcement only (warn, never refuse to boot).
if settings.hub_enabled:
    logger.warning(
        "SANE_HUB_ENABLED is set: %s declares itself a hub. "
        "Ensure no other hub runs on this network (Constitution §V).",
        settings.app_name,
    )
