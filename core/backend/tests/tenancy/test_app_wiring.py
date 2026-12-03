"""create_sane_app wiring for tenancy (build spec D1, Acceptance 2).

Default path is unchanged (single-tenant, no middleware); enable_tenancy=True
mounts the firewall. A bare app still constructs and boots.
"""

from __future__ import annotations

from sane_core.main import create_sane_app
from sane_core.tenancy import TenancyMiddleware


def _has_tenancy_mw(app) -> bool:
    return any(mw.cls is TenancyMiddleware for mw in app.user_middleware)


def test_tenancy_off_by_default():
    """Bare create_sane_app() mounts no tenancy middleware and still boots."""
    app = create_sane_app()
    assert not _has_tenancy_mw(app)
    # Smoke: the app constructed with routes (bare-app boot path is intact).
    assert any(getattr(r, "path", "") for r in app.routes)


def test_enable_tenancy_mounts_middleware():
    """enable_tenancy=True mounts the TenancyMiddleware firewall."""
    app = create_sane_app(enable_tenancy=True)
    assert _has_tenancy_mw(app)


def test_enable_tenancy_explicit_false_stays_off():
    """An explicit enable_tenancy=False overrides any settings default."""
    app = create_sane_app(enable_tenancy=False)
    assert not _has_tenancy_mw(app)
