"""repair registered_apps.app_type left as HELM_APP

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-12-03 12:00:00.000000+00:00

Migration a7c3e5d9b1f4 rewrote ``app_type`` by enum VALUE (``'helm-app'``),
but the non-native Enum column stores member NAMES (``'HELM_APP'``), so the
UPDATE matched nothing. Rows registered before 0.3.0 kept ``'HELM_APP'`` and
fail to load (LookupError). That migration is now fixed for fresh databases;
this one repairs databases that already ran the broken version. Idempotent.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "e3f4a5b6c7d8"
down_revision: str | Sequence[str] | None = "d2e3f4a5b6c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE registered_apps SET app_type = 'SANE_APP' WHERE app_type = 'HELM_APP'")


def downgrade() -> None:
    # Nothing to undo: 'HELM_APP' is not a valid member after 0.3.0.
    pass
