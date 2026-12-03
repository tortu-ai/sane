"""sane-cli — the scaffolding CLI for Sane-based apps.

Single source of truth for the CLI version. Read by ``--version``, by the
``[tool.sane].sane_cli_version`` provenance field written at scaffold time,
and by hatchling at build time.
"""

__version__ = "2.0.0"
