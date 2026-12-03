"""Cross-tenant / cross-persona isolation tests (build spec D7, Acceptance 3).

Proves the two-layer contract:
  * READS are absent-not-403 through ``scope_to_tenant`` (zero rows, no raise).
  * The FIREWALL 403s a foreign-tenant persona borrow (``persona_forbidden``)
    and a missing persona (``persona_required``), and scopes each caller to its
    own persona/rows.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from sane_core.tenancy import TenantScope, scope_to_tenant
from tests.tenancy.conftest import ScopedThing


@pytest.mark.isolation
async def test_scope_to_tenant_is_absent_not_403(seeded_session):
    """A read for a foreign scope narrows to zero rows and never raises."""
    ghost = TenantScope(user_id="x", tenant_id="ghost", persona_id="nobody")
    result = await seeded_session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, ghost))
    assert list(result.scalars().all()) == []  # absent, not an error

    ada = TenantScope(user_id="ada", tenant_id="ada", persona_id="ada-lovelace")
    result = await seeded_session.execute(scope_to_tenant(select(ScopedThing), ScopedThing, ada))
    names = [t.name for t in result.scalars().all()]
    assert names == ["ada-thing"]
    assert "acme-thing" not in names  # never leaks the other tenant's row


@pytest.mark.isolation
async def test_foreign_tenant_persona_borrow_is_forbidden(client_factory):
    """An acme caller pointing at ada's persona is 403 persona_forbidden."""
    client = client_factory(tenant="acme", user="acmeuser", persona="ada-lovelace")
    resp = await client.get("/scoped/whoami")
    assert resp.status_code == 403
    body = resp.json()
    assert body["error"] == "persona_forbidden"
    assert "trace_id" in body  # tenancy error envelope


@pytest.mark.isolation
async def test_persona_required_when_none_active(client_factory):
    """A caller with no header and no user_active_persona row is 403."""
    client = client_factory(tenant="ada", user="ghostuser")  # no persona anywhere
    resp = await client.get("/scoped/whoami")
    assert resp.status_code == 403
    assert resp.json()["error"] == "persona_required"


@pytest.mark.isolation
async def test_each_caller_scoped_to_its_own_persona(client_factory):
    """Header-selected persona is injected onto request.state per caller."""
    ada = await client_factory(tenant="ada", user="ada", persona="ada-lovelace").get(
        "/scoped/whoami"
    )
    acme = await client_factory(tenant="acme", user="acmeuser", persona="acme-user").get(
        "/scoped/whoami"
    )
    assert ada.json()["persona_id"] == "ada-lovelace"
    assert ada.json()["tenant_id"] == "ada"
    assert acme.json()["persona_id"] == "acme-user"
    assert acme.json()["tenant_id"] == "acme"


@pytest.mark.isolation
async def test_stored_active_persona_resolves_without_header(client_factory):
    """When no header is sent, the user_active_persona row is used."""
    client = client_factory(tenant="ada", user="ada")  # ada -> ada-lovelace row
    resp = await client.get("/scoped/whoami")
    assert resp.status_code == 200
    assert resp.json()["persona_id"] == "ada-lovelace"


@pytest.mark.asvs("V8.2.2")
@pytest.mark.isolation
async def test_scoped_reads_are_tenant_isolated_over_http(client_factory):
    """Through the firewall + scope_to_tenant, each tenant sees only its rows."""
    ada = await client_factory(tenant="ada", persona="ada-lovelace").get("/scoped/things")
    acme = await client_factory(tenant="acme", persona="acme-user").get("/scoped/things")
    assert ada.json()["names"] == ["ada-thing"]
    assert acme.json()["names"] == ["acme-thing"]
