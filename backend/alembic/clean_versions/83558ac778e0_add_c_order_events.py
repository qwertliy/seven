"""add c order events

Revision ID: 83558ac778e0
Revises: 4f510d7b817a
Create Date: 2026-07-16 15:24:20.624334
"""
from alembic import op
import sqlalchemy as sa


revision = "83558ac778e0"
down_revision = "4f510d7b817a"
branch_labels = None
depends_on = None

TABLE_NAME = "c_order_events"

COLUMN_COMMENTS = {
    "id": "主键ID",
    "order_id": "订单ID",
    "order_no": "订单编号",
    "student_id": "学员ID",
    "customer_id": "客户ID",
    "event_type": "事件类型",
    "title": "事件标题",
    "content": "事件内容",
    "from_status": "变更前订单状态",
    "to_status": "变更后订单状态",
    "from_payment_status": "变更前支付状态",
    "to_payment_status": "变更后支付状态",
    "from_refund_status": "变更前退费状态",
    "to_refund_status": "变更后退费状态",
    "operator_type": "操作人类型",
    "operator_id": "操作人ID",
    "operator_name": "操作人姓名",
    "source": "事件来源",
    "source_table": "来源表",
    "source_id": "来源ID",
    "source_no": "来源编号",
    "change_summary": "变更摘要",
    "snapshot": "订单快照",
    "occurred_at": "事件发生时间",
    "is_deleted": "是否删除",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
}

INDEXES = {
    "ix_c_order_events_customer_id": ["customer_id"],
    "ix_c_order_events_event_type": ["event_type"],
    "ix_c_order_events_occurred_at": ["occurred_at"],
    "ix_c_order_events_operator_id": ["operator_id"],
    "ix_c_order_events_order_id": ["order_id"],
    "ix_c_order_events_order_no": ["order_no"],
    "ix_c_order_events_order_time": ["order_id", "occurred_at", "id"],
    "ix_c_order_events_order_type": ["order_id", "event_type"],
    "ix_c_order_events_source": ["source"],
    "ix_c_order_events_source_id": ["source_id"],
    "ix_c_order_events_student_id": ["student_id"],
}

AUDIT_COLUMNS = {
    "created_by": sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
    "updated_by": sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
    "remark": sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether a table exists."""
    return sa.inspect(connection).has_table(table_name)


def _index_names(connection, table_name: str) -> set[str]:
    """Return existing index names for a table."""
    return {item["name"] for item in sa.inspect(connection).get_indexes(table_name)}


def _column_names(connection, table_name: str) -> set[str]:
    """Return existing column names for a table."""
    return {item["name"] for item in sa.inspect(connection).get_columns(table_name)}


def _quote_comment(value: str) -> str:
    """Return a safely quoted SQL string literal for comments."""
    return "'" + value.replace("'", "''") + "'"


def _ensure_comments(connection) -> None:
    """Ensure table and column comments for order events."""
    connection.execute(sa.text(f"COMMENT ON TABLE {TABLE_NAME} IS {_quote_comment('订单事件流水表')}"))
    existing_columns = _column_names(connection, TABLE_NAME)
    for column_name, comment in COLUMN_COMMENTS.items():
        if column_name in existing_columns:
            connection.execute(sa.text(f"COMMENT ON COLUMN {TABLE_NAME}.{column_name} IS {_quote_comment(comment)}"))


def _ensure_audit_columns(connection) -> None:
    """Add missing audit columns when the table was created ahead of Alembic."""
    existing_columns = _column_names(connection, TABLE_NAME)
    for column_name, column in AUDIT_COLUMNS.items():
        if column_name not in existing_columns:
            op.add_column(TABLE_NAME, column)


def upgrade() -> None:
    """Create the order event timeline table."""
    connection = op.get_bind()
    if not _table_exists(connection, TABLE_NAME):
        op.create_table(
            TABLE_NAME,
            sa.Column("id", sa.Integer(), nullable=False, comment="主键ID"),
            sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
            sa.Column("order_no", sa.String(length=64), nullable=False, comment="订单编号"),
            sa.Column("student_id", sa.Integer(), nullable=True, comment="学员ID"),
            sa.Column("customer_id", sa.Integer(), nullable=True, comment="客户ID"),
            sa.Column("event_type", sa.String(length=64), nullable=False, comment="事件类型"),
            sa.Column("title", sa.String(length=128), nullable=False, comment="事件标题"),
            sa.Column("content", sa.Text(), nullable=True, comment="事件内容"),
            sa.Column("from_status", sa.String(length=32), nullable=True, comment="变更前订单状态"),
            sa.Column("to_status", sa.String(length=32), nullable=True, comment="变更后订单状态"),
            sa.Column("from_payment_status", sa.String(length=32), nullable=True, comment="变更前支付状态"),
            sa.Column("to_payment_status", sa.String(length=32), nullable=True, comment="变更后支付状态"),
            sa.Column("from_refund_status", sa.String(length=32), nullable=True, comment="变更前退费状态"),
            sa.Column("to_refund_status", sa.String(length=32), nullable=True, comment="变更后退费状态"),
            sa.Column("operator_type", sa.String(length=32), nullable=False, server_default="SYSTEM", comment="操作人类型"),
            sa.Column("operator_id", sa.Integer(), nullable=True, comment="操作人ID"),
            sa.Column("operator_name", sa.String(length=128), nullable=True, comment="操作人姓名"),
            sa.Column("source", sa.String(length=64), nullable=True, comment="事件来源"),
            sa.Column("source_table", sa.String(length=64), nullable=True, comment="来源表"),
            sa.Column("source_id", sa.Integer(), nullable=True, comment="来源ID"),
            sa.Column("source_no", sa.String(length=64), nullable=True, comment="来源编号"),
            sa.Column("change_summary", sa.JSON(), nullable=True, comment="变更摘要"),
            sa.Column("snapshot", sa.JSON(), nullable=True, comment="订单快照"),
            sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, comment="事件发生时间"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="订单事件流水表",
        )
    _ensure_audit_columns(connection)
    existing_indexes = _index_names(connection, TABLE_NAME)
    for index_name, columns in INDEXES.items():
        if index_name not in existing_indexes:
            op.create_index(index_name, TABLE_NAME, columns)
    _ensure_comments(connection)


def downgrade() -> None:
    """Drop the order event timeline table."""
    connection = op.get_bind()
    if _table_exists(connection, TABLE_NAME):
        op.drop_table(TABLE_NAME)
