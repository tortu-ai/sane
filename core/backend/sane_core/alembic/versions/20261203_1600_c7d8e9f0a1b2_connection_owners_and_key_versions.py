"""connections: owner kind (user, group or app) and key version

Revision ID: c7d8e9f0a1b2
Revises: b6c7d8e9f0a1
Create Date: 2026-12-03 16:00:00.000000+00:00

connections.owner_kind says who owns a connection (user, group or app) and
owner_id holds that owner's id. owner_id points at a different table for each
kind, so its foreign key to users is dropped and it widens to 100 characters
(an app id is a name, not a UUID). Every existing row becomes user-owned.

connections.key_version records which configured key encrypted the secret.
Every existing row was encrypted with CONNECTIONS_MASTER_KEY, which is
version 1.

Downgrading refuses while any connection is owned by a group or the app, or
uses a key version other than 1, because the old schema can't hold or read
those rows. It removes user-owned rows whose user no longer exists, which the
old foreign key would have deleted with the user.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c7d8e9f0a1b2'
down_revision: str | Sequence[str] | None = 'b6c7d8e9f0a1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('owner_kind', sa.String(length=16), server_default='user', nullable=False)
        )
        batch_op.add_column(
            sa.Column('key_version', sa.Integer(), server_default=sa.text('1'), nullable=False)
        )
        batch_op.drop_constraint('fk_connections_owner_id_users', type_='foreignkey')
        batch_op.drop_constraint('uq_connections_owner_provider_name', type_='unique')
        batch_op.alter_column(
            'owner_id',
            existing_type=sa.String(length=36),
            type_=sa.String(length=100),
            existing_nullable=False,
        )
        batch_op.create_unique_constraint(
            'uq_connections_owner_provider_name',
            ['owner_kind', 'owner_id', 'provider_type', 'name'],
        )
        batch_op.create_check_constraint(
            op.f('ck_connections_owner_kind'), "owner_kind IN ('user', 'group', 'app')"
        )
        batch_op.create_check_constraint(op.f('ck_connections_key_version'), 'key_version >= 1')


def downgrade() -> None:
    bind = op.get_bind()
    blocked = bind.execute(
        sa.text(
            "SELECT COUNT(*) FROM connections WHERE owner_kind != 'user' OR key_version != 1"
        )
    ).scalar_one()
    if blocked:
        msg = (
            f"{blocked} connection(s) are owned by a group or the app, or use a key "
            "version other than 1; the previous schema can't hold them. Delete or "
            "re-create them before downgrading."
        )
        raise RuntimeError(msg)
    bind.execute(
        sa.text("DELETE FROM connections WHERE owner_id NOT IN (SELECT id FROM users)")
    )
    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_connections_key_version'), type_='check')
        batch_op.drop_constraint(op.f('ck_connections_owner_kind'), type_='check')
        batch_op.drop_constraint('uq_connections_owner_provider_name', type_='unique')
        batch_op.alter_column(
            'owner_id',
            existing_type=sa.String(length=100),
            type_=sa.String(length=36),
            existing_nullable=False,
        )
        batch_op.create_unique_constraint(
            'uq_connections_owner_provider_name', ['owner_id', 'provider_type', 'name']
        )
        batch_op.create_foreign_key(
            'fk_connections_owner_id_users', 'users', ['owner_id'], ['id'], ondelete='CASCADE'
        )
        batch_op.drop_column('key_version')
        batch_op.drop_column('owner_kind')
