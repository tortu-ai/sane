"""Builders for app pyproject files in tests."""

from __future__ import annotations

from pathlib import Path

PIN = '"sane-plugin-costs" = "0.1.0"'

GOOD_COSTS = """
[[tool.sane.costs.fixed]]
name = "Database"
provider = "Neon"
amount = 19
currency = "USD"
period = "monthly"
billing_url = "https://console.neon.tech/app/billing"

[[tool.sane.costs.fixed]]
name = "Domain"
provider = "Cloudflare"
amount = 10.44
currency = "usd"
period = "yearly"
note = "bugout.report"

[[tool.sane.costs.fixed]]
name = "Server"
provider = "Hetzner"
amount = "4.51"
currency = "EUR"
period = "monthly"
"""


def write_pyproject(directory: Path, costs: str = GOOD_COSTS, *, pinned: bool = True) -> Path:
    """An app pyproject with a [tool.sane] table, the plugin pin and *costs*."""
    lines = ["[tool.sane]", 'app_prefix = "demo"', ""]
    if pinned:
        lines += ["[tool.sane.plugins]", PIN, ""]
    path = directory / "pyproject.toml"
    path.write_text("\n".join(lines) + costs)
    return path
