"""Admin account-switch surface tests (P4).

Proves the CF-promoted switch semantics on the substrate persona model:

  * ``/me`` reports both the effective and the REAL identity (the banner reads
    ``real_*`` so it keeps showing the real operator while acting-as someone);
  * a switch moves the effective ``(tenant_id, persona_id)`` — even across
    tenants, the sanctioned path a raw header borrow is refused on;
  * the switch is computed relative to the REAL identity and NEVER compounds an
    already-active switch (A->B then B->C == real->C);
  * clearing returns to the real persona;
  * only a caller whose REAL identity is a sane-admin may switch.
"""

from __future__ import annotations

import pytest

from tests.tenancy.conftest import (
    ADMIN_ALT_PERSONA,
    ADMIN_PERSONA,
    ADMIN_PREFIX,
    ADMIN_TENANT,
)

pytestmark = pytest.mark.isolation


async def test_me_reports_real_and_effective_identity(admin_client_factory):
    client = admin_client_factory()
    resp = await client.get(f"{ADMIN_PREFIX}/me")
    assert resp.status_code == 200
    body = resp.json()
    assert body["persona_id"] == ADMIN_PERSONA
    assert body["real_persona_id"] == ADMIN_PERSONA
    assert body["real_is_admin"] is True
    assert body["acting_as"] is None


async def test_admin_switch_same_tenant(admin_client_factory):
    client = admin_client_factory()
    resp = await client.post(
        f"{ADMIN_PREFIX}/switch", json={"target_persona_id": ADMIN_ALT_PERSONA}
    )
    assert resp.status_code == 200
    assert resp.json()["acting_as"]["persona_id"] == ADMIN_ALT_PERSONA

    me = (await client.get(f"{ADMIN_PREFIX}/me")).json()
    assert me["persona_id"] == ADMIN_ALT_PERSONA  # effective follows the switch
    assert me["tenant_id"] == ADMIN_TENANT
    assert me["real_persona_id"] == ADMIN_PERSONA  # real identity preserved
    assert me["real_is_admin"] is True
    assert me["acting_as"] == ADMIN_ALT_PERSONA


async def test_admin_switch_cross_tenant_is_sanctioned(admin_client_factory):
    """The sanctioned switch may cross tenants (a header borrow may not); the
    effective tenant follows the target while the real identity is preserved."""
    client = admin_client_factory()
    resp = await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": "acme-user"})
    assert resp.status_code == 200

    me = (await client.get(f"{ADMIN_PREFIX}/me")).json()
    assert me["persona_id"] == "acme-user"
    assert me["tenant_id"] == "acme"  # effective tenant moved with the switch
    assert me["real_tenant_id"] == ADMIN_TENANT  # real tenant preserved
    assert me["real_persona_id"] == ADMIN_PERSONA
    assert me["acting_as"] == "acme-user"


async def test_switch_is_relative_to_real_never_compounding(admin_client_factory):
    """A->B then B->C must resolve to real->C, not compound off the B context."""
    client = admin_client_factory()
    await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": "acme-user"})
    # Second switch is issued from *within* the acme-acting context:
    await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": ADMIN_ALT_PERSONA})

    me = (await client.get(f"{ADMIN_PREFIX}/me")).json()
    assert me["persona_id"] == ADMIN_ALT_PERSONA  # C — not A or B
    assert me["real_persona_id"] == ADMIN_PERSONA  # still computed from real
    assert me["real_tenant_id"] == ADMIN_TENANT
    assert me["acting_as"] == ADMIN_ALT_PERSONA


async def test_switch_clear_returns_to_real(admin_client_factory):
    client = admin_client_factory()
    await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": "acme-user"})
    cleared = await client.post(f"{ADMIN_PREFIX}/switch/clear")
    assert cleared.status_code == 200
    assert cleared.json()["acting_as"] is None

    me = (await client.get(f"{ADMIN_PREFIX}/me")).json()
    assert me["persona_id"] == ADMIN_PERSONA
    assert me["acting_as"] is None


async def test_non_admin_cannot_switch(admin_client_factory):
    client = admin_client_factory(is_admin=False)
    resp = await client.post(
        f"{ADMIN_PREFIX}/switch", json={"target_persona_id": ADMIN_ALT_PERSONA}
    )
    assert resp.status_code == 403
    assert resp.json()["error"] == "admin_required"


async def test_switch_unknown_persona_is_404(admin_client_factory):
    client = admin_client_factory()
    resp = await client.post(f"{ADMIN_PREFIX}/switch", json={"target_persona_id": "nobody"})
    assert resp.status_code == 404
    assert resp.json()["error"] == "persona_not_found"


async def test_admin_personas_roster_lists_targets(admin_client_factory):
    client = admin_client_factory()
    resp = await client.get(f"{ADMIN_PREFIX}/admin/personas")
    assert resp.status_code == 200
    ids = {p["persona_id"] for p in resp.json()["items"]}
    assert {"ada-lovelace", "acme-user", ADMIN_ALT_PERSONA} <= ids
