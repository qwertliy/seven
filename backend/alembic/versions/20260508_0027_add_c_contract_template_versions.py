"""add c contract template versions

Revision ID: 20260508_0027
Revises: 20260507_0026
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa


revision = "20260508_0027"
down_revision = "20260507_0026"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in the public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Create C-end contract template version table."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_template_versions"):
        return
    op.create_table(
        "c_contract_template_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.String(length=32), nullable=False),
        sa.Column("template_name", sa.String(length=128), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("variables_schema", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("published_at", sa.String(length=64), nullable=True),
        sa.Column("published_by", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["template_id"], ["c_contract_templates.id"]),
    )
    op.create_index("ix_c_contract_template_versions_template_id", "c_contract_template_versions", ["template_id"])


def downgrade() -> None:
    """Drop C-end contract template version table."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_template_versions"):
        op.drop_table("c_contract_template_versions")
