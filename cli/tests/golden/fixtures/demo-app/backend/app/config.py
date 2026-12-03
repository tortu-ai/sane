"""App settings — environment variables use the DEMO_ prefix.

(Constitution §VI.6: env-var prefix is the uppercased app prefix.)
"""

from __future__ import annotations

import os
from dataclasses import dataclass

ENV_PREFIX = "DEMO"


def env(name: str, default: str = "") -> str:
    """Read a prefixed environment variable (DEMO_<NAME>)."""
    return os.environ.get(f"{ENV_PREFIX}_{name}", default)


@dataclass(frozen=True)
class Settings:
    """Static app identity (from the Sane manifest) + environment lookups."""

    app_name: str = "demo-app"
    app_prefix: str = "demo"
    dev_hostname: str = "demo.localhost"
    production_hostname: str = "demo.example.com"

    @property
    def database_url(self) -> str:
        # Durable default (persistence standard): absolute path under the /data
        # named-volume mount. A relative path would live inside the container
        # and be lost on rebuild.
        return env("DATABASE_URL", "sqlite+aiosqlite:////data/demo.db")

    @property
    def secret_key(self) -> str:
        return env("SECRET_KEY", "")

    # --- Sane network topology (Constitution §V: spoke by default) ---------
    # Substrate-namespace vars are unprefixed SANE_* (Constitution §VI.6).

    @property
    def hub_enabled(self) -> bool:
        """Hub mode (env SANE_HUB_ENABLED; default false — spoke by default)."""
        return os.environ.get("SANE_HUB_ENABLED", "").strip().lower() in {"1", "true", "yes"}

    @property
    def hub_url(self) -> str:
        """The hub this spoke registers with (env SANE_HUB_URL; empty = standalone)."""
        return os.environ.get("SANE_HUB_URL", "").strip()


settings = Settings()
