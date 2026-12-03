# SPDX-License-Identifier: Apache-2.0
"""sane-plugin-costs: an opt-in Sane plugin for an app's declared fixed costs.

The app lists its fixed costs under ``[[tool.sane.costs.fixed]]`` in its
``pyproject.toml``; the plugin reads them at startup and serves them, with a
monthly total per currency, to service keys that carry ``costs.read``.
"""

from sane_plugin_costs.access import COSTS_READ, register_costs_permission
from sane_plugin_costs.declaration import (
    CostsDeclaration,
    CostsDeclarationError,
    FixedCost,
    declared_costs,
    load_declared_costs,
    read_declaration,
)

__version__ = "0.1.0"

__all__ = [
    "COSTS_READ",
    "CostsDeclaration",
    "CostsDeclarationError",
    "FixedCost",
    "__version__",
    "declared_costs",
    "load_declared_costs",
    "read_declaration",
    "register_costs_permission",
]
