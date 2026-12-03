"""add two-step sign-in: authenticator apps, recovery codes, pending sessions

Revision ID: 7b1e2c3d4f50
Revises: f0a1b2c3d4e5
Create Date: 2026-12-03 21:00:00.000000+00:00

Two new tables in the ``sane`` schema, so existing rows are untouched:
``totp_authenticators`` (one per user; the TOTP secret is Fernet-encrypted
with the connections keys) and ``two_step_recovery_codes`` (SHA-256 hashes
of single-use codes). ``sessions`` gains ``two_step_pending``, false for
every existing session, so nobody signed in today is signed out.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '7b1e2c3d4f50'
down_revision: str | Sequence[str] | None = 'f0a1b2c3d4e5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('totp_authenticators',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('encrypted_secret', sa.Text(), nullable=False),
    sa.Column('key_version', sa.Integer(), nullable=False),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_used_step', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['sane.users.id'], name=op.f('fk_totp_authenticators_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_totp_authenticators')),
    sa.UniqueConstraint('user_id', name=op.f('uq_totp_authenticators_user_id')),
    schema='sane'
    )
    op.create_table('two_step_recovery_codes',
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('code_hash', sa.String(length=64), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['sane.users.id'], name=op.f('fk_two_step_recovery_codes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_two_step_recovery_codes')),
    sa.UniqueConstraint('code_hash', name=op.f('uq_two_step_recovery_codes_code_hash')),
    schema='sane'
    )
    op.create_index(op.f('ix_two_step_recovery_codes_user_id'), 'two_step_recovery_codes', ['user_id'], unique=False, schema='sane')
    op.add_column('sessions', sa.Column('two_step_pending', sa.Boolean(), server_default=sa.text('false'), nullable=False), schema='sane')


def downgrade() -> None:
    op.drop_column('sessions', 'two_step_pending', schema='sane')
    op.drop_index(op.f('ix_two_step_recovery_codes_user_id'), table_name='two_step_recovery_codes', schema='sane')
    op.drop_table('two_step_recovery_codes', schema='sane')
    op.drop_table('totp_authenticators', schema='sane')
