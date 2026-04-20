"""add certificate management tables

Revision ID: 20260420_0004
Revises: 20260417_0003
Create Date: 2026-04-20 13:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260420_0004"
down_revision = "20260417_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_types",
        sa.Column("legacy_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("name", name="uq_work_types_name"),
    )
    op.create_index("ix_work_types_legacy_id", "work_types", ["legacy_id"])
    op.create_index("ix_work_types_status", "work_types", ["status"])

    op.create_table(
        "work_levels",
        sa.Column("legacy_id", sa.Integer(), nullable=True),
        sa.Column("work_type_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["work_type_id"], ["work_types.id"]),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("work_type_id", "name", name="uq_work_levels_type_name"),
    )
    op.create_index("ix_work_levels_legacy_id", "work_levels", ["legacy_id"])
    op.create_index("ix_work_levels_type_status", "work_levels", ["work_type_id", "status"])

    op.create_table(
        "work_directions",
        sa.Column("legacy_id", sa.Integer(), nullable=True),
        sa.Column("work_type_id", sa.Integer(), nullable=False),
        sa.Column("work_level_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("short_name", sa.String(length=100), nullable=True),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["work_level_id"], ["work_levels.id"]),
        sa.ForeignKeyConstraint(["work_type_id"], ["work_types.id"]),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_work_directions_legacy_id", "work_directions", ["legacy_id"])
    op.create_index(
        "ix_work_directions_type_level_status",
        "work_directions",
        ["work_type_id", "work_level_id", "status"],
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_work_directions_type_level_name
        ON work_directions (work_type_id, COALESCE(work_level_id, 0), name)
        WHERE is_deleted = FALSE
        """
    )

    op.create_table(
        "certificates",
        sa.Column("certificate_name", sa.String(length=200), nullable=False),
        sa.Column("certificate_code", sa.String(length=64), nullable=False),
        sa.Column("certificate_category", sa.String(length=50), nullable=True),
        sa.Column("work_type_id", sa.Integer(), nullable=False),
        sa.Column("work_level_id", sa.Integer(), nullable=True),
        sa.Column("work_direction_id", sa.Integer(), nullable=True),
        sa.Column("issuer", sa.String(length=200), nullable=True),
        sa.Column("validity_period", sa.Integer(), nullable=True),
        sa.Column("renewal_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("renewal_period", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["work_direction_id"], ["work_directions.id"]),
        sa.ForeignKeyConstraint(["work_level_id"], ["work_levels.id"]),
        sa.ForeignKeyConstraint(["work_type_id"], ["work_types.id"]),
        sa.UniqueConstraint("certificate_code", name="uq_certificates_code"),
    )
    op.create_index(
        "ix_certificates_scope_status",
        "certificates",
        ["work_type_id", "work_level_id", "work_direction_id", "status"],
    )
    op.execute(
        """
        CREATE UNIQUE INDEX uq_certificates_name_scope
        ON certificates (
            certificate_name,
            work_type_id,
            COALESCE(work_level_id, 0),
            COALESCE(work_direction_id, 0)
        )
        WHERE is_deleted = FALSE
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_certificates_name_scope")
    op.drop_index("ix_certificates_scope_status", table_name="certificates")
    op.drop_table("certificates")
    op.execute("DROP INDEX IF EXISTS uq_work_directions_type_level_name")
    op.drop_index("ix_work_directions_type_level_status", table_name="work_directions")
    op.drop_index("ix_work_directions_legacy_id", table_name="work_directions")
    op.drop_table("work_directions")
    op.drop_index("ix_work_levels_type_status", table_name="work_levels")
    op.drop_index("ix_work_levels_legacy_id", table_name="work_levels")
    op.drop_table("work_levels")
    op.drop_index("ix_work_types_status", table_name="work_types")
    op.drop_index("ix_work_types_legacy_id", table_name="work_types")
    op.drop_table("work_types")
