"""Test environment bootstrap.

The app boots on sane-core via ``create_sane_app``, and the substrate validates
its config (notably ``SECRET_KEY``) at import time. Set safe, ephemeral test
defaults here — conftest is imported before any test module, so this runs
before ``app.main`` is imported.
"""

from __future__ import annotations

import os

os.environ.setdefault("ENV", "test")
# Substrate requires a >=32-char SECRET_KEY; this value is test-only.
os.environ.setdefault("SECRET_KEY", "test-secret-" + "0" * 40)
# Disable the substrate's background health poller under test.
os.environ.setdefault("REGISTRY_HEALTH_INTERVAL_SECONDS", "0")
