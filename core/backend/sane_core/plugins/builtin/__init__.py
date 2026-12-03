"""Built-in plugins that ship with Sane core.

Currently: Design Agent only. The blog target fulfillers extracted to
sane-plugins in 0.5.0 (spec 003, Extraction Wave 1) as
``sane-plugin-publish`` / ``sane-plugin-aggregate``; this package empties
naturally at Wave 3 when design-agent leaves.

Built-ins are discovered exactly like external plugins — through the
``sane.plugins`` entry-point group declared in backend/pyproject.toml —
and registered by ``sane_core.plugins.loader``. Importing this package has NO
side effects (the pre-002 import-time registration path is gone;
ADR_S0013 §1 forbids a second loader path).
"""
