"""add publication_attempts table

Revision ID: d75eb9fb2af0
Revises: 429de49f0f5b
Create Date: 2026-04-19 21:34:53.370850+00:00

"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd75eb9fb2af0'
down_revision: str | Sequence[str] | None = '429de49f0f5b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('publication_attempts',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('post_id', sa.String(length=36), nullable=False),
    sa.Column('connection_id', sa.String(length=36), nullable=True),
    sa.Column('registered_app_id', sa.String(length=36), nullable=True),
    sa.Column('status', sa.Enum('SUCCEEDED', 'FAILED', 'SKIPPED', name='publicationstatus', native_enum=False, length=16), nullable=False),
    sa.Column('external_id', sa.String(length=500), nullable=True),
    sa.Column('external_url', sa.String(length=2000), nullable=True),
    sa.Column('detail', sa.String(length=1000), nullable=False),
    sa.Column('attempted_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['connection_id'], ['connections.id'], name=op.f('fk_publication_attempts_connection_id_connections'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_publication_attempts_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['registered_app_id'], ['registered_apps.id'], name=op.f('fk_publication_attempts_registered_app_id_registered_apps'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_publication_attempts'))
    )
    with op.batch_alter_table('publication_attempts', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_publication_attempts_connection_id'), ['connection_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_publication_attempts_post_id'), ['post_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_publication_attempts_registered_app_id'), ['registered_app_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('publication_attempts', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_publication_attempts_registered_app_id'))
        batch_op.drop_index(batch_op.f('ix_publication_attempts_post_id'))
        batch_op.drop_index(batch_op.f('ix_publication_attempts_connection_id'))

    op.drop_table('publication_attempts')
