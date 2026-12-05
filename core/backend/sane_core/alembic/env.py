"""Alembic environment for Sane's own track.

Sane's tables live in the ``sane`` Postgres schema and this track's version
table is ``sane.alembic_version``; apps and plugins run tracks of their own
(``sane_core.migrations``). The database URL comes from Sane's Settings
(``DATABASE_URL``), so every override applies. Online migrations use the
async engine; offline (``--sql``) emits SQL as usual.
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

# Import all models so Alembic's autogenerate sees them.
# Add imports here as modules land:
from sane_core.admin import models as _admin_models  # noqa: F401
from sane_core.audit import models as _audit_models  # noqa: F401
from sane_core.auth import models as _auth_models  # noqa: F401
from sane_core.connections import models as _conn_models  # noqa: F401
from sane_core.connections import tokens as _delegated_token_model  # noqa: F401
from sane_core.content import models as _content_models  # noqa: F401
from sane_core.database import Base
from sane_core.demo import models as _demo_models  # noqa: F401
from sane_core.dev import models as _dev_models  # noqa: F401
from sane_core.i18n import models as _i18n_models  # noqa: F401
from sane_core.migrations import run_sane_track
from sane_core.plugins import models as _plugin_models  # noqa: F401
from sane_core.registry import models as _registry_models  # noqa: F401
from sane_core.service_keys import models as _service_key_models  # noqa: F401
from sane_core.tenancy import models as _tenancy_models  # noqa: F401
from sane_core.themes import models as _themes_models  # noqa: F401
from sane_core.workspace import models as _workspace_models  # noqa: F401

# Configure logging from alembic.ini if present.
if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

# Upgrading from an install that kept its version table in ``public`` moves
# that table into ``sane`` first (see run_sane_track).
run_sane_track(Base.metadata)
