"""add order question entitlement snapshots

Revision ID: c674d8e7a5de
Revises: 00b950b12a61
Create Date: 2026-07-26 21:53:04.577140
"""
from alembic import op
import sqlalchemy as sa



revision = 'c674d8e7a5de'
down_revision = '00b950b12a61'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if inspector.has_table("c_order_question_entitlement_snapshots"):
        return
    op.create_table(
        "c_order_question_entitlement_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
        sa.Column("product_id", sa.Integer(), nullable=False, comment="产品ID"),
        sa.Column("product_sku_id", sa.Integer(), nullable=False, comment="产品SKU关系ID"),
        sa.Column("sku_id", sa.Integer(), nullable=False, comment="SKU ID"),
        sa.Column("sku_code_snapshot", sa.String(length=64), nullable=False, comment="SKU编码快照"),
        sa.Column("sku_name_snapshot", sa.String(length=100), nullable=False, comment="SKU名称快照"),
        sa.Column("question_scope_type", sa.String(length=32), nullable=False, comment="题目范围类型快照"),
        sa.Column("certificate_id", sa.Integer(), nullable=False, comment="证书ID"),
        sa.Column("certificate_name_snapshot", sa.String(length=200), nullable=True, comment="证书名称快照"),
        sa.Column("question_bank_id", sa.Integer(), nullable=False, comment="题库ID"),
        sa.Column("question_bank_code_snapshot", sa.String(length=64), nullable=False, comment="题库编码快照"),
        sa.Column("question_bank_name_snapshot", sa.String(length=200), nullable=False, comment="题库名称快照"),
        sa.Column("subject_scope_type", sa.String(length=16), nullable=False, comment="科目范围类型快照"),
        sa.Column("subject_ids", sa.JSON(), nullable=False, comment="科目ID快照"),
        sa.Column("chapter_scope_type", sa.String(length=16), nullable=False, comment="章节范围类型快照"),
        sa.Column("chapter_ids", sa.JSON(), nullable=False, comment="章节ID快照"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False, comment="权益生效时间"),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True, comment="权益失效时间"),
        sa.Column("entitlement_status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="权益状态"),
        sa.Column("snapshot_json", sa.JSON(), nullable=True, comment="订单权益完整快照"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
        sa.ForeignKeyConstraint(["product_sku_id"], ["course_product_skus.id"]),
        sa.ForeignKeyConstraint(["sku_id"], ["course_skus.id"]),
        sa.ForeignKeyConstraint(["certificate_id"], ["certificates.id"]),
        sa.ForeignKeyConstraint(["question_bank_id"], ["new_question_banks.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "product_sku_id", name="uq_c_order_question_entitlement_order_product_sku"),
        comment="订单题库权益快照表",
    )
    for index_name, columns in (
        ("ix_c_order_question_entitlement_snapshots_order_id", ["order_id"]),
        ("ix_c_order_question_entitlement_snapshots_product_id", ["product_id"]),
        ("ix_c_order_question_entitlement_snapshots_product_sku_id", ["product_sku_id"]),
        ("ix_c_order_question_entitlement_snapshots_sku_id", ["sku_id"]),
        ("ix_c_order_question_entitlement_snapshots_certificate_id", ["certificate_id"]),
        ("ix_c_order_question_entitlement_snapshots_question_bank_id", ["question_bank_id"]),
        ("ix_c_order_question_entitlement_snapshots_valid_from", ["valid_from"]),
        ("ix_c_order_question_entitlement_snapshots_valid_to", ["valid_to"]),
        ("ix_c_order_question_entitlement_snapshots_entitlement_status", ["entitlement_status"]),
    ):
        if index_name not in {item["name"] for item in sa.inspect(connection).get_indexes("c_order_question_entitlement_snapshots")}:
            op.create_index(index_name, "c_order_question_entitlement_snapshots", columns, unique=False)


def downgrade() -> None:
    connection = op.get_bind()
    if sa.inspect(connection).has_table("c_order_question_entitlement_snapshots"):
        op.drop_table("c_order_question_entitlement_snapshots")
