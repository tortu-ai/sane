"""Registry — tracks Tier 1 (Sane Apps) and Tier 2 (WordPress) connections.

Each registered property publishes a manifest at
``/.well-known/sane-manifest.json``. The hub fetches it on registration,
validates the shape, and stores a normalized record so the app appears
in the operator's workspace immediately.

Health polling (Phase 2 Commit 5) keeps ``last_health_ok`` fresh.
"""
