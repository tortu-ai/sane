"""FastAPI application factory.

Entry point: ``uv run uvicorn sane_core.main:app --reload`` (dev)
or gunicorn with uvicorn workers (prod).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sane_core import __version__
from sane_core.api.v1.router import api_v1_router
from sane_core.api.v1.well_known import router as well_known_router
from sane_core.auth.demo import router as demo_sign_in_router
from sane_core.auth.methods import check_sign_in_methods
from sane_core.config import get_settings
from sane_core.database import get_sessionmaker, reset_engine
from sane_core.errors import register_exception_handlers
from sane_core.i18n import LocaleMiddleware
from sane_core.i18n.service import run_override_refresh_loop
from sane_core.observability import (
    REQUEST_ID_HEADER,
    AccessLogMiddleware,
    configure_logging,
    init_error_tracking,
)
from sane_core.plugins import loader as plugin_loader
from sane_core.registry.poller import run_poll_loop
from sane_core.render import SecurityHeadersMiddleware
from sane_core.security import (
    SIGN_IN_CALLBACK_PATHS,
    OriginCheckMiddleware,
    install_rate_limits,
)
from sane_core.tenancy import TenancyMiddleware
from sane_core.version_check import check_sane_version

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """App startup/shutdown hooks.

    Starts the Registry health poller as a background task and cancels it
    on shutdown alongside engine disposal. Setting
    ``REGISTRY_HEALTH_INTERVAL_SECONDS=0`` disables the poller (useful in
    tests and CI). Also reloads translation overrides every
    ``I18N_OVERRIDES_REFRESH_SECONDS`` (0 turns that off).
    """
    settings = get_settings()
    poller_task: asyncio.Task | None = None
    overrides_task: asyncio.Task | None = None

    if settings.registry_health_interval_seconds > 0:
        poller_task = asyncio.create_task(
            run_poll_loop(
                get_sessionmaker(),
                interval_seconds=settings.registry_health_interval_seconds,
                timeout_seconds=settings.registry_health_timeout_seconds,
            ),
            name="registry-health-poller",
        )

    if settings.i18n_overrides_refresh_seconds > 0:
        overrides_task = asyncio.create_task(
            run_override_refresh_loop(
                get_sessionmaker(), interval_seconds=settings.i18n_overrides_refresh_seconds
            ),
            name="i18n-overrides-refresh",
        )

    try:
        yield
    finally:
        # Plugin shutdown hooks — load order, per-plugin error-isolated
        # (feature 002, ADR_S0013 §5). Never blocks the rest of teardown.
        await plugin_loader.shutdown_plugins()
        for task in (poller_task, overrides_task):
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        await reset_engine()


def create_sane_app(
    *,
    title: str = "Sane",
    description: str = "A Sane Build — substrate engine.",
    extra_routers: list | None = None,
    enable_tenancy: bool | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application.

    The canonical sane-core factory. Distributions call this with their
    own ``title``, ``description``, and ``extra_routers`` to bootstrap
    their app on top of the substrate. Called by uvicorn at import time
    for bare-substrate boot; also used by tests to spin up an app bound
    to a test database.

    Args:
        title: FastAPI app title shown in /docs and /openapi.json. Default
            is "Sane" (the substrate-default). Distributions override with
            their own brand (e.g., title="CareerForge").
        description: Short app description. Default is the substrate's
            tagline. Distributions override.
        extra_routers: Optional list of FastAPI APIRouter instances to
            mount alongside the substrate's built-in routers. Use this
            from a distribution to add product-specific routes. These mount
            BEFORE the substrate routers, so on a path collision the
            distribution's route wins (FastAPI is first-match-wins) — e.g. an
            app can override /.well-known/sane-manifest.json with its own.
        enable_tenancy: Opt into the tenancy keystone (feature 533). When
            ``True``, the ``TenancyMiddleware`` persona firewall is mounted
            (configured from ``settings.active_persona_header`` +
            ``settings.tenancy_scoped_prefixes`` +
            ``settings.tenancy_exempt_prefixes``, with the default
            ``sane_session`` principal source). ``None`` (default) resolves
            from ``settings.tenancy_enabled`` (itself defaulting to False), so
            bare sane-core and existing distributions stay single-tenant with
            no middleware.

    Returns:
        Configured FastAPI app ready to serve.
    """
    settings = get_settings()

    # Logs first, so everything after (plugin loading included) logs through
    # structlog; error tracking only when SENTRY_DSN is set.
    configure_logging(settings)
    init_error_tracking(settings)

    # Refuse to start on a sane-core the app's manifest doesn't accept
    # ([tool.sane].sane_core_version), before anything else is built.
    check_sane_version(settings.sane_pyproject_path)

    app = FastAPI(
        title=title,
        description=description,
        version=__version__,
        lifespan=lifespan,
        # Hide docs in production; dev and test keep them.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None if settings.is_production else "/redoc",
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    # --- Middleware -----------------------------------------------------------
    # Starlette runs the LAST added middleware first (outermost).

    # CSRF: refuse unsafe requests whose Origin/Referer isn't an allowed origin
    # (sane_core.security.csrf). Innermost, so CORS answers preflights first.
    # The one exemption: sign-in callbacks a provider POSTs back to (form_post).
    app.add_middleware(
        OriginCheckMiddleware,
        allowed_origins=settings.cors_origins,
        exempt_paths=SIGN_IN_CALLBACK_PATHS,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    # --- Tenancy firewall (feature 533, opt-in) --------------------------------
    # Mounted only when tenancy is enabled — bare sane-core stays single-tenant
    # with no middleware. Added after CORS (so preflight is handled) and before
    # the API router is included. Uses the default sane_session principal source;
    # apps needing a custom source (e.g. CF's header shim) mount their own.
    tenancy_on = settings.tenancy_enabled if enable_tenancy is None else enable_tenancy
    if tenancy_on:
        app.add_middleware(
            TenancyMiddleware,
            active_persona_header=settings.active_persona_header,
            scoped_prefixes=tuple(settings.tenancy_scoped_prefix_list) or None,
            exempt_prefixes=tuple(settings.tenancy_exempt_prefix_list),
        )

    # Security headers (render gate, Phase 0 SEC; built with `secure`). Emits a
    # restrictive Content-Security-Policy plus the hardening headers on every
    # response (HSTS in production); a relaxed CSP is used only on the dev-only
    # docs routes. Added last so it wraps outermost and stamps every response,
    # including CORS, CSRF, tenancy and error responses.
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)

    # Translations (sane_core.i18n): answer in the language Accept-Language
    # asks for (a signed-in user's own preference takes over once the route
    # knows who they are). Outside CSRF, CORS and the tenancy firewall, so
    # their error envelopes are translated too.
    app.add_middleware(LocaleMiddleware)

    # Logs (sane_core.observability). One access line per request, then the
    # request id outermost: it is set before anything else runs, so every log
    # line, the access line and the error envelope's trace_id carry it.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(CorrelationIdMiddleware, header_name=REQUEST_ID_HEADER)

    # --- Rate limits (sane_core.security.ratelimit) ----------------------------
    # One slowapi limiter on app.state; routes opt in with rate_limit(...).
    install_rate_limits(app)

    # --- Core error envelope (roadmap P3) --------------------------------------
    # A SaneError raised from any core route becomes a consistent
    # {error, message, hint?, trace_id} response (NotFound→404, Authz→403,
    # Validation→422, bare SaneError→500). Additive — the plugin-route error
    # boundary is separate and successful responses are unchanged.
    register_exception_handlers(app)

    # --- Plugin host (feature 002) ---------------------------------------------
    # Discovery + pin gate + registration + plugin-route mounting MUST run
    # before the API router is included (research R5): FastAPI routes exist
    # at app construction; lifespan is too late to mount them. Idempotent —
    # the loader runs once per process.
    plugin_loader.ensure_loaded(api_v1_router)

    # With the plugins loaded, refuse to start when nobody could sign in
    # (e.g. passwords off and the oauth-connect plugin disabled). Not in ENV=test.
    check_sign_in_methods(settings)

    # --- Routes ---------------------------------------------------------------
    # Distribution-provided routes mount BEFORE the substrate's built-in
    # routers. FastAPI is first-match-wins, so on a path collision the
    # distribution's route wins — e.g. an app can ship its own
    # /.well-known/sane-manifest.json (passed via extra_routers) and have it
    # served instead of the substrate's. With no collision, include order is
    # irrelevant and every substrate route stays reachable as before.
    for router in extra_routers or []:
        app.include_router(router)
    # One-click demo sign-in (sane_core.auth.demo): mounted only with DEMO on,
    # so with it off the route doesn't exist at all.
    if settings.demo:
        app.include_router(demo_sign_in_router, prefix="/api/v1/auth", tags=["auth"])
    app.include_router(api_v1_router, prefix="/api/v1")
    # /.well-known/* endpoints — unauthenticated discovery surface.
    app.include_router(well_known_router)

    return app


# Backward-compat alias for any caller still using the old name.
# Deprecated: use create_sane_app() instead. Removed in v0.2.0.
create_app = create_sane_app


app = create_sane_app()
