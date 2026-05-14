"""drop duplicated exam rule materials

Revision ID: 20260513_0037
Revises: 20260513_0036
Create Date: 2026-05-13
"""

from alembic import op
import sqlalchemy as sa


revision = "20260513_0037"
down_revision = "20260513_0036"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Drop duplicated exam-rule material table; work material templates are the single source."""
    connection = op.get_bind()
    if _table_exists(connection, "education_exam_rule_materials"):
        op.drop_table("education_exam_rule_materials")


def downgrade() -> None:
    """Recreate the removed exam-rule material table for downgrade compatibility."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_exam_rule_materials"):
        op.create_table(
            "education_exam_rule_materials",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("education_exam_rules.id"), nullable=False),
            sa.Column("material_name", sa.String(100), nullable=False),
            sa.Column("material_description", sa.String(500)),
            sa.Column("material_type", sa.String(20), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
            sa.Column("created_by", sa.Integer()),
            sa.Column("updated_by", sa.Integer()),
            sa.Column("remark", sa.Text()),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("rule_id", "material_name", name="uq_education_exam_rule_materials_name"),
        )
        op.create_index("ix_education_exam_rule_materials_rule_id", "education_exam_rule_materials", ["rule_id"])
