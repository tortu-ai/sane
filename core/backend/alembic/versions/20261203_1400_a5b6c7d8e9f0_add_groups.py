"""add groups: roles, memberships, invites, real tenant foreign keys

Revision ID: a5b6c7d8e9f0
Revises: f4a5b6c7d8e9
Create Date: 2026-12-03 14:00:00.000000+00:00

Adds roles (seeded with Sane's admin, member and viewer), memberships,
role_permission_overrides and invites, and sessions.active_tenant_id.

personas.tenant_id becomes a real foreign key to tenants.id. Until now it held
a tenant slug, so existing values are moved over first: a value that is
already a tenants.id is kept, a value that matches a tenants.slug becomes that
tenant's id, and any other value gets a new tenants row with that slug.
Downgrading turns the ids back into slugs.
"""
from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa

from alembic import op

_SANE_ROLES = ("admin", "member", "viewer")


def _seed_roles() -> None:
    now = datetime.now(UTC)
    roles = sa.table(
        "roles",
        sa.column("id", sa.String),
        sa.column("key", sa.String),
        sa.column("owner", sa.String),
        sa.column("label_key", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(
        roles,
        [
            {
                "id": str(uuid.uuid4()),
                "key": key,
                "owner": "sane",
                "label_key": f"sane.role.{key}",
                "created_at": now,
                "updated_at": now,
            }
            for key in _SANE_ROLES
        ],
    )


def _persona_slugs_to_ids() -> None:
    bind = op.get_bind()
    tenants = {
        row.slug: row.id for row in bind.execute(sa.text("SELECT id, slug FROM tenants"))
    }
    tenant_ids = set(tenants.values())
    values = [row[0] for row in bind.execute(sa.text("SELECT DISTINCT tenant_id FROM personas"))]
    now = datetime.now(UTC)
    for value in values:
        if value in tenant_ids:
            continue
        new_id = tenants.get(value)
        if new_id is None:
            new_id = str(uuid.uuid4())
            bind.execute(
                sa.text(
                    "INSERT INTO tenants (id, slug, created_at, updated_at) "
                    "VALUES (:id, :slug, :now, :now)"
                ),
                {"id": new_id, "slug": value, "now": now},
            )
            tenants[value] = new_id
            tenant_ids.add(new_id)
        bind.execute(
            sa.text("UPDATE personas SET tenant_id = :new WHERE tenant_id = :old"),
            {"new": new_id, "old": value},
        )


def _persona_ids_to_slugs() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE personas SET tenant_id = "
            "(SELECT slug FROM tenants WHERE tenants.id = personas.tenant_id) "
            "WHERE tenant_id IN (SELECT id FROM tenants)"
        )
    )


# revision identifiers, used by Alembic.
revision: str = 'a5b6c7d8e9f0'
down_revision: str | Sequence[str] | None = 'f4a5b6c7d8e9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('roles',
    sa.Column('key', sa.String(length=100), nullable=False),
    sa.Column('owner', sa.String(length=100), nullable=False),
    sa.Column('label_key', sa.String(length=200), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_roles')),
    sa.UniqueConstraint('key', name=op.f('uq_roles_key'))
    )
    _seed_roles()
    op.create_table('invites',
    sa.Column('tenant_id', sa.String(length=36), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('role_key', sa.String(length=100), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('invited_by_id', sa.String(length=36), nullable=True),
    sa.Column('accepted_by_id', sa.String(length=36), nullable=True),
    sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['accepted_by_id'], ['users.id'], name=op.f('fk_invites_accepted_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['invited_by_id'], ['users.id'], name=op.f('fk_invites_invited_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_key'], ['roles.key'], name=op.f('fk_invites_role_key_roles'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_invites_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invites')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_invites_token_hash'))
    )
    with op.batch_alter_table('invites', schema=None) as batch_op:
        batch_op.create_index('ix_invites_tenant_id_email', ['tenant_id', 'email'], unique=False)

    op.create_table('memberships',
    sa.Column('user_id', sa.String(length=36), nullable=False),
    sa.Column('tenant_id', sa.String(length=36), nullable=False),
    sa.Column('role_key', sa.String(length=100), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('invited_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['invited_by_id'], ['users.id'], name=op.f('fk_memberships_invited_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['role_key'], ['roles.key'], name=op.f('fk_memberships_role_key_roles'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_memberships_tenant_id_tenants'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_memberships_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_memberships')),
    sa.UniqueConstraint('user_id', 'tenant_id', name='uq_memberships_user_id_tenant_id')
    )
    with op.batch_alter_table('memberships', schema=None) as batch_op:
        batch_op.create_index('ix_memberships_tenant_id', ['tenant_id'], unique=False)

    op.create_table('role_permission_overrides',
    sa.Column('tenant_id', sa.String(length=36), nullable=False),
    sa.Column('role_key', sa.String(length=100), nullable=False),
    sa.Column('permission', sa.String(length=100), nullable=False),
    sa.Column('allowed', sa.Boolean(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['role_key'], ['roles.key'], name=op.f('fk_role_permission_overrides_role_key_roles'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], name=op.f('fk_role_permission_overrides_tenant_id_tenants'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_role_permission_overrides')),
    sa.UniqueConstraint('tenant_id', 'role_key', 'permission', name='uq_role_permission_overrides_tenant_id_role_key_permission')
    )
    _persona_slugs_to_ids()
    with op.batch_alter_table('personas', schema=None) as batch_op:
        batch_op.alter_column('tenant_id',
               existing_type=sa.VARCHAR(length=100),
               type_=sa.String(length=36),
               existing_nullable=False)
        batch_op.create_foreign_key(batch_op.f('fk_personas_tenant_id_tenants'), 'tenants', ['tenant_id'], ['id'], ondelete='RESTRICT')

    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('active_tenant_id', sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_sessions_active_tenant_id_tenants'), 'tenants', ['active_tenant_id'], ['id'], ondelete='SET NULL')



def downgrade() -> None:
    with op.batch_alter_table('sessions', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_sessions_active_tenant_id_tenants'), type_='foreignkey')
        batch_op.drop_column('active_tenant_id')

    with op.batch_alter_table('personas', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_personas_tenant_id_tenants'), type_='foreignkey')
        batch_op.alter_column('tenant_id',
               existing_type=sa.String(length=36),
               type_=sa.VARCHAR(length=100),
               existing_nullable=False)
    _persona_ids_to_slugs()

    op.drop_table('role_permission_overrides')
    with op.batch_alter_table('memberships', schema=None) as batch_op:
        batch_op.drop_index('ix_memberships_tenant_id')

    op.drop_table('memberships')
    with op.batch_alter_table('invites', schema=None) as batch_op:
        batch_op.drop_index('ix_invites_tenant_id_email')

    op.drop_table('invites')
    op.drop_table('roles')
