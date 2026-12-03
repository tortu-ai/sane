"""Sane plugin system — the plugin host (ADR_S0013 / ADR_S0003 / ADR_S0004).

- ``base.py`` — :class:`BasePlugin` ABC + manifest / target descriptors
- ``registry.py`` — in-memory registry (``register()`` unchanged)
- ``loader.py`` — entry-point discovery (``sane.plugins`` group), pin gate,
  opt-out flags, per-plugin crash boundaries, statuses, route mounting
- ``sockets/`` — named/typed/versioned sockets (``core/publish`` +
  ``core/aggregate``), host resolution + fan-out dispatch
- ``builtin/`` — plugins that ship with Sane core (Design Agent,
  oauth-connect), discovered through the same entry-point path

Plugins declare: id, name, version, required_connections, nav entries,
socket ``fulfills``, and ``targets``. The loader is the only writer to the
registry; installed ≠ active — external plugins load only when pinned in
the consuming app's ``[tool.sane.plugins]`` table.
"""
