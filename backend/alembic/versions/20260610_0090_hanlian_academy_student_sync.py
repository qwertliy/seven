"""add hanlian academy student sync records

Revision ID: 20260610_0090
Revises: 20260609_0089
Create Date: 2026-06-10
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260610_0090"
down_revision = "20260609_0089"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Create Hanlian Academy paid-student sync record table."""
    connection = op.get_bind()
    if _table_exists(connection, "hanlian_academy_student_sync_records"):
        return
    op.create_table(
        "hanlian_academy_student_sync_records",
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False, comment="订单ID"),
        sa.Column("order_no", sa.String(length=64), nullable=False, comment="订单编号"),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True, comment="学员ID"),
        sa.Column("student_name", sa.String(length=128), nullable=True, comment="学员姓名"),
        sa.Column("phone", sa.String(length=32), nullable=True, comment="手机号"),
        sa.Column("sync_scene", sa.String(length=32), nullable=False, server_default="PAID_ORDER", comment="同步场景"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING", comment="状态"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0", comment="尝试次数"),
        sa.Column("endpoint_url", sa.String(length=500), nullable=True, comment="接口地址"),
        sa.Column("request_payload", sa.JSON(), nullable=True, comment="请求报文"),
        sa.Column("response_payload", sa.JSON(), nullable=True, comment="响应报文"),
        sa.Column("response_code", sa.String(length=64), nullable=True, comment="响应编码"),
        sa.Column("response_message", sa.String(length=500), nullable=True, comment="响应消息"),
        sa.Column("last_error", sa.Text(), nullable=True, comment="最近错误信息"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最近同步时间"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "sync_scene", name="uq_hanlian_academy_student_sync_order_scene"),
        comment="瀚联学苑学员同步记录表",
    )
    op.create_index("ix_hanlian_academy_student_sync_records_order_id", "hanlian_academy_student_sync_records", ["order_id"])
    op.create_index("ix_hanlian_academy_student_sync_records_order_no", "hanlian_academy_student_sync_records", ["order_no"])
    op.create_index("ix_hanlian_academy_student_sync_records_phone", "hanlian_academy_student_sync_records", ["phone"])
    op.create_index("ix_hanlian_academy_student_sync_records_status", "hanlian_academy_student_sync_records", ["status"])
    op.create_index("ix_hanlian_academy_student_sync_records_student_id", "hanlian_academy_student_sync_records", ["student_id"])
    op.create_index("ix_hanlian_academy_student_sync_records_last_synced_at", "hanlian_academy_student_sync_records", ["last_synced_at"])


def downgrade() -> None:
    """Drop Hanlian Academy paid-student sync record table."""
    connection = op.get_bind()
    if _table_exists(connection, "hanlian_academy_student_sync_records"):
        op.drop_table("hanlian_academy_student_sync_records")
