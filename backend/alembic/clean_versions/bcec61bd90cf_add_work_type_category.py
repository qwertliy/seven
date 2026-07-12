"""add work type category

Revision ID: bcec61bd90cf
Revises: 92e0d125166a
Create Date: 2026-07-12 10:01:09.555731
"""
from alembic import op
import sqlalchemy as sa



revision = 'bcec61bd90cf'
down_revision = '92e0d125166a'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    columns = {column["name"] for column in inspector.get_columns("work_types")}
    if "work_type_category" not in columns:
        op.add_column(
            "work_types",
            sa.Column("work_type_category", sa.String(length=64), nullable=True, comment="工种分类"),
        )
    elif connection.dialect.name == "postgresql":
        op.execute(sa.text("COMMENT ON COLUMN work_types.work_type_category IS '工种分类'"))


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("work_types")}
    if "work_type_category" in columns:
        op.drop_column("work_types", "work_type_category")
