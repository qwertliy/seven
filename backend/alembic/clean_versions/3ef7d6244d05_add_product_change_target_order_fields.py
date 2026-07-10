"""add product change target order fields

Revision ID: 3ef7d6244d05
Revises: f833d69d2f61
Create Date: 2026-07-09 15:14:07.515670
"""
from alembic import op
import sqlalchemy as sa



revision = '3ef7d6244d05'
down_revision = 'f833d69d2f61'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "c_order_product_change_applications",
        sa.Column("target_order_id", sa.Integer(), nullable=True, comment="产品变更生成的新订单ID"),
    )
    op.add_column(
        "c_order_product_change_applications",
        sa.Column("target_order_no", sa.String(length=64), nullable=True, comment="产品变更生成的新订单编号"),
    )
    op.add_column(
        "c_order_product_change_applications",
        sa.Column("applied_mode", sa.String(length=32), nullable=True, comment="产品变更生效模式"),
    )
    op.create_index(
        op.f("ix_c_order_product_change_applications_target_order_id"),
        "c_order_product_change_applications",
        ["target_order_id"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_c_order_product_change_applications_target_order_id_c_orders",
        "c_order_product_change_applications",
        "c_orders",
        ["target_order_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_c_order_product_change_applications_target_order_id_c_orders",
        "c_order_product_change_applications",
        type_="foreignkey",
    )
    op.drop_index(
        op.f("ix_c_order_product_change_applications_target_order_id"),
        table_name="c_order_product_change_applications",
    )
    op.drop_column("c_order_product_change_applications", "applied_mode")
    op.drop_column("c_order_product_change_applications", "target_order_no")
    op.drop_column("c_order_product_change_applications", "target_order_id")
