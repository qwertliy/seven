"""add student material flow records

Revision ID: b13064214eea
Revises: a6f1c2d9e8b0
Create Date: 2026-07-17 13:54:17.099165
"""
from alembic import op
import sqlalchemy as sa


revision = 'b13064214eea'
down_revision = 'a6f1c2d9e8b0'
branch_labels = None
depends_on = None


TABLE_NAME = "student_material_flow_records"
TABLE_COMMENT = "学员资料处理记录表"
COLUMN_COMMENTS = {
    "id": "主键ID",
    "order_id": "订单ID",
    "student_id": "学员ID",
    "field_id": "资料字段ID",
    "field_code": "字段编码",
    "field_name": "字段名称",
    "action_type": "动作类型",
    "from_status": "原状态",
    "to_status": "目标状态",
    "issue_reason": "问题原因",
    "operator_type": "操作人类型",
    "operator_id": "操作人ID",
    "operator_name": "操作人姓名",
    "payload": "扩展数据",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}
INDEXES = {
    "ix_student_material_flow_records_order_id": ["order_id"],
    "ix_student_material_flow_records_student_id": ["student_id"],
    "ix_student_material_flow_records_field_id": ["field_id"],
    "ix_student_material_flow_records_field_code": ["field_code"],
    "ix_student_material_flow_records_action_type": ["action_type"],
    "ix_student_material_flow_records_to_status": ["to_status"],
    "ix_student_material_flow_records_operator_type": ["operator_type"],
    "ix_student_material_flow_records_operator_id": ["operator_id"],
    "ix_student_material_flow_records_order_created": ["order_id", "created_at"],
    "ix_student_material_flow_records_order_field_created": ["order_id", "field_code", "created_at"],
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name)


def _index_names(connection, table_name: str) -> set[str]:
    """Return existing index names for one table."""
    if not _table_exists(connection, table_name):
        return set()
    return {item["name"] for item in sa.inspect(connection).get_indexes(table_name)}


def _quote_comment(value: str) -> str:
    """Return a safely quoted SQL string literal for comments."""
    return "'" + value.replace("'", "''") + "'"


def _ensure_comments(connection) -> None:
    """Ensure PostgreSQL table and column comments."""
    if connection.dialect.name != "postgresql" or not _table_exists(connection, TABLE_NAME):
        return
    connection.execute(sa.text(f"COMMENT ON TABLE {TABLE_NAME} IS {_quote_comment(TABLE_COMMENT)}"))
    for column_name, comment in COLUMN_COMMENTS.items():
        connection.execute(sa.text(f"COMMENT ON COLUMN {TABLE_NAME}.{column_name} IS {_quote_comment(comment)}"))


def _create_indexes(connection) -> None:
    """Create missing indexes for material flow records."""
    existing = _index_names(connection, TABLE_NAME)
    for index_name, columns in INDEXES.items():
        if index_name not in existing:
            op.create_index(index_name, TABLE_NAME, columns)


def upgrade() -> None:
    connection = op.get_bind()
    if not _table_exists(connection, TABLE_NAME):
        op.create_table(
            TABLE_NAME,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
            sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
            sa.Column("field_id", sa.Integer(), nullable=True, comment="资料字段ID"),
            sa.Column("field_code", sa.String(length=64), nullable=True, comment="字段编码"),
            sa.Column("field_name", sa.String(length=100), nullable=True, comment="字段名称"),
            sa.Column("action_type", sa.String(length=32), nullable=False, comment="动作类型"),
            sa.Column("from_status", sa.String(length=32), nullable=True, comment="原状态"),
            sa.Column("to_status", sa.String(length=32), nullable=False, comment="目标状态"),
            sa.Column("issue_reason", sa.String(length=500), nullable=True, comment="问题原因"),
            sa.Column("operator_type", sa.String(length=32), nullable=False, comment="操作人类型"),
            sa.Column("operator_id", sa.Integer(), nullable=True, comment="操作人ID"),
            sa.Column("operator_name", sa.String(length=100), nullable=True, comment="操作人姓名"),
            sa.Column("payload", sa.JSON(), nullable=True, comment="扩展数据"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["field_id"], ["student_material_fields.id"]),
            comment=TABLE_COMMENT,
        )
    _create_indexes(connection)
    _ensure_comments(connection)


def downgrade() -> None:
    connection = op.get_bind()
    if _table_exists(connection, TABLE_NAME):
        op.drop_table(TABLE_NAME)
