"""add connections table

Revision ID: 62bc72f853f6
Revises: 6412c203e301
Create Date: 2026-04-19 19:04:54.585668+00:00

"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '62bc72f853f6'
down_revision: str | Sequence[str] | None = '6412c203e301'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('connections',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.Column('provider_type', sa.Enum('GOOGLE_OAUTH', 'GITHUB_PAT', 'WORDPRESS_API', 'LLM_ANTHROPIC', 'LLM_OPENAI', 'LLM_OLLAMA', 'STORAGE_S3', 'CUSTOM_API_KEY', name='connectiontype', native_enum=False, length=32), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('encrypted_credentials', sa.Text(), nullable=False),
    sa.Column('scope', sa.String(length=500), nullable=False),
    sa.Column('health_status', sa.Enum('UNKNOWN', 'OK', 'DEGRADED', 'FAILED', name='healthstatus', native_enum=False, length=16), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_connections_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_connections')),
    sa.UniqueConstraint('owner_id', 'provider_type', 'name', name='uq_connections_owner_provider_name')
    )
    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_connections_owner_id'), ['owner_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('connections', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_connections_owner_id'))

    op.drop_table('connections')
