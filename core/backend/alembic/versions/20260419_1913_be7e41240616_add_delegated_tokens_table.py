"""add delegated_tokens table

Revision ID: be7e41240616
Revises: 62bc72f853f6
Create Date: 2026-04-19 19:13:21.415893+00:00

"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'be7e41240616'
down_revision: str | Sequence[str] | None = '62bc72f853f6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('delegated_tokens',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('connection_id', sa.String(length=36), nullable=False),
    sa.Column('requesting_app_id', sa.String(length=36), nullable=True),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['connection_id'], ['connections.id'], name=op.f('fk_delegated_tokens_connection_id_connections'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_delegated_tokens'))
    )
    with op.batch_alter_table('delegated_tokens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_delegated_tokens_connection_id'), ['connection_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_delegated_tokens_requesting_app_id'), ['requesting_app_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_delegated_tokens_token_hash'), ['token_hash'], unique=True)



def downgrade() -> None:
    with op.batch_alter_table('delegated_tokens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_delegated_tokens_token_hash'))
        batch_op.drop_index(batch_op.f('ix_delegated_tokens_requesting_app_id'))
        batch_op.drop_index(batch_op.f('ix_delegated_tokens_connection_id'))

    op.drop_table('delegated_tokens')
