"""Developer Tools capability — see ADR-0008.

Exposes admin-only endpoints mounted at /api/v1/dev/*. Endpoints return 404
when either the capability is disabled or the caller is not a Sane admin —
so disabled routes are indistinguishable from nonexistent ones.
"""
