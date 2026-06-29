"""add feishu deal success notification logs

Revision ID: 20260625_0113
Revises: 20260624_0112
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260625_0113"
down_revision = "20260624_0112"
branch_labels = None
depends_on = None


TABLE_COMMENT = "飞书成交喜报发送记录表"

COLUMN_COMMENTS = {
    "id": "ID",
    "order_id": "订单ID",
    "order_no": "订单编号",
    "event_key": "事件唯一键",
    "trigger_scene": "触发场景",
    "chat_id": "飞书群聊ID",
    "template_id": "模板ID",
    "template_version": "模板版本",
    "send_status": "发送状态",
    "payload": "请求载荷",
    "response": "响应内容",
    "error_message": "错误信息",
    "sent_at": "发送时间",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _comment_table_and_columns(connection) -> None:
    """Apply Chinese comments for PostgreSQL databases."""
    if connection.dialect.name != "postgresql":
        return
    quoted_table = connection.dialect.identifier_preparer.quote("feishu_deal_success_notifications")
    op.execute(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(TABLE_COMMENT)}")
    for column_name, comment in COLUMN_COMMENTS.items():
        quoted_column = connection.dialect.identifier_preparer.quote(column_name)
        op.execute(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(comment)}")


def upgrade() -> None:
    """Create Feishu deal success notification log table."""
    connection = op.get_bind()
    if _table_exists(connection, "feishu_deal_success_notifications"):
        _comment_table_and_columns(connection)
        return
    op.create_table(
        "feishu_deal_success_notifications",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="ID"),
        sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
        sa.Column("order_no", sa.String(length=64), nullable=False, comment="订单编号"),
        sa.Column("event_key", sa.String(length=128), nullable=False, comment="事件唯一键"),
        sa.Column("trigger_scene", sa.String(length=64), nullable=False, comment="触发场景"),
        sa.Column("chat_id", sa.String(length=255), nullable=True, comment="飞书群聊ID"),
        sa.Column("template_id", sa.String(length=128), nullable=True, comment="模板ID"),
        sa.Column("template_version", sa.String(length=64), nullable=True, comment="模板版本"),
        sa.Column("send_status", sa.String(length=32), nullable=False, server_default="PENDING", comment="发送状态"),
        sa.Column("payload", sa.JSON(), nullable=True, comment="请求载荷"),
        sa.Column("response", sa.JSON(), nullable=True, comment="响应内容"),
        sa.Column("error_message", sa.Text(), nullable=True, comment="错误信息"),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True, comment="发送时间"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_key", name="uq_feishu_deal_success_notifications_event_key"),
        comment=TABLE_COMMENT,
    )
    op.create_index("ix_feishu_deal_success_notifications_order_id", "feishu_deal_success_notifications", ["order_id"])
    op.create_index("ix_feishu_deal_success_notifications_send_status", "feishu_deal_success_notifications", ["send_status"])
    _comment_table_and_columns(connection)


def downgrade() -> None:
    """Drop Feishu deal success notification log table."""
    connection = op.get_bind()
    if not _table_exists(connection, "feishu_deal_success_notifications"):
        return
    op.drop_index("ix_feishu_deal_success_notifications_send_status", table_name="feishu_deal_success_notifications")
    op.drop_index("ix_feishu_deal_success_notifications_order_id", table_name="feishu_deal_success_notifications")
    op.drop_table("feishu_deal_success_notifications")
