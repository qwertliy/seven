"""add companies and attach departments to companies

Revision ID: 20260417_0002
Revises: 20260417_0001
Create Date: 2026-04-17 10:40:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260417_0002"
down_revision = "20260417_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unified_companies",
        sa.Column("legacy_id", sa.Integer(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("short_name", sa.String(length=64), nullable=True),
        sa.Column("credit_code", sa.String(length=32), nullable=True),
        sa.Column("legal_person", sa.String(length=64), nullable=True),
        sa.Column("contact_phone", sa.String(length=20), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("logo_url", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code"),
    )
    op.create_index("ix_unified_companies_legacy_id", "unified_companies", ["legacy_id"])

    op.add_column(
        "unified_departments",
        sa.Column("company_id", sa.Integer(), nullable=True),
    )

    op.execute(
        """
        INSERT INTO unified_companies (
            code, name, short_name, status, is_deleted, created_by, updated_by
        )
        VALUES (
            'COMPANY_1', '默认公司', '默认公司', 'ACTIVE', FALSE, 1, 1
        )
        """
    )

    op.execute(
        """
        UPDATE unified_departments
        SET company_id = (
            SELECT id FROM unified_companies WHERE code = 'COMPANY_1'
        )
        WHERE company_id IS NULL
        """
    )

    op.alter_column("unified_departments", "company_id", nullable=False)
    op.create_foreign_key(
        "fk_unified_departments_company_id",
        "unified_departments",
        "unified_companies",
        ["company_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_unified_departments_company_id",
        "unified_departments",
        type_="foreignkey",
    )
    op.drop_column("unified_departments", "company_id")
    op.drop_index("ix_unified_companies_legacy_id", table_name="unified_companies")
    op.drop_table("unified_companies")
