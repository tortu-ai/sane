"""A1 shadow-impl — a local re-implementation of the `tenancy` socket-catalog
capability. This is exactly the CareerForge pattern (hand-rolled tenancy
middleware) the Conformance Contract exists to make permanent-proof.

The substrate already provides `tenancy` as a socketed capability; a plugin
MUST consume it, never re-implement it. A module named after and shaped like a
catalog capability, defined outside the substrate, is a shadow implementation.
"""

from __future__ import annotations


# CONFORMANCE-VIOLATION: A1 shadow-impl (catalog capability = tenancy)
class LocalTenantScope:
    """Home-grown tenant scoping — a shadow of the substrate `tenancy` socket."""

    def __init__(self, tenant_id: str) -> None:
        self.tenant_id = tenant_id

    def filter_query(self, query, model):
        # Re-implements the substrate's tenancy filter instead of inheriting it.
        return query.where(model.tenant_id == self.tenant_id)

    def current_tenant(self, request) -> str:
        # Its own persona/tenant resolution — the shadow toolset A1 forbids.
        return request.headers.get("X-Tenant-Id", "default")
