"""sync legacy question fields

Revision ID: 9df88b46d67d
Revises: 25db8e55fe0f
Create Date: 2026-07-23 10:14:46.525393
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect



revision = '9df88b46d67d'
down_revision = '25db8e55fe0f'
branch_labels = None
depends_on = None


QUESTION_COLUMNS = {
    "cover_url": sa.Column("cover_url", sa.String(length=2048), nullable=True, comment="题目封面地址"),
    "score": sa.Column("score", sa.Numeric(10, 2), nullable=True, comment="题目分值"),
    "is_sprint": sa.Column("is_sprint", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否冲刺题"),
    "is_exam_enabled": sa.Column("is_exam_enabled", sa.Boolean(), nullable=False, server_default=sa.true(), comment="是否允许用于考试"),
    "practice_count": sa.Column("practice_count", sa.Integer(), nullable=False, server_default="0", comment="练习次数"),
    "correct_rate": sa.Column("correct_rate", sa.Numeric(10, 2), nullable=True, comment="正确率"),
    "legacy_id": sa.Column("legacy_id", sa.Integer(), nullable=True, comment="旧系统ID"),
    "legacy_payload": sa.Column("legacy_payload", sa.dialects.postgresql.JSONB(), nullable=True, comment="旧系统原始数据"),
}

OPTION_COLUMNS = {
    "cover_url": sa.Column("cover_url", sa.String(length=2048), nullable=True, comment="选项封面地址"),
    "legacy_id": sa.Column("legacy_id", sa.Integer(), nullable=True, comment="旧系统ID"),
    "remark": sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
    "is_deleted": sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
}

NON_NULL_DEFAULT_COLUMNS = {
    "new_questions": ("is_sprint", "is_exam_enabled", "practice_count"),
    "new_question_options": ("is_deleted",),
}


def _sync_columns(connection, table_name: str, columns: dict[str, sa.Column]) -> None:
    """Create missing columns and ensure every synced column has a Chinese comment."""
    existing_columns = {column["name"] for column in inspect(connection).get_columns(table_name)}
    for column_name, column in columns.items():
        if column_name not in existing_columns:
            op.add_column(table_name, column)
        comment = (column.comment or "").replace("'", "''")
        op.execute(sa.text(f"COMMENT ON COLUMN {table_name}.{column_name} IS '{comment}'"))


def _sync_index(connection, table_name: str, index_name: str, column_name: str) -> None:
    """Create a legacy-id lookup index only when it is absent."""
    indexes = {index["name"] for index in inspect(connection).get_indexes(table_name)}
    if index_name not in indexes:
        op.create_index(index_name, table_name, [column_name])


def upgrade() -> None:
    """Synchronize legacy question and option fields without restoring removed bindings."""
    connection = op.get_bind()
    _sync_columns(connection, "new_questions", QUESTION_COLUMNS)
    _sync_columns(connection, "new_question_options", OPTION_COLUMNS)
    _sync_index(connection, "new_questions", "ix_new_questions_legacy_id", "legacy_id")
    _sync_index(connection, "new_question_options", "ix_new_question_options_legacy_id", "legacy_id")
    for table_name, column_names in NON_NULL_DEFAULT_COLUMNS.items():
        for column_name in column_names:
            op.alter_column(table_name, column_name, server_default=None)


def downgrade() -> None:
    """Remove fields introduced solely for old question structure compatibility."""
    connection = op.get_bind()
    for table_name, index_name in (
        ("new_questions", "ix_new_questions_legacy_id"),
        ("new_question_options", "ix_new_question_options_legacy_id"),
    ):
        indexes = {index["name"] for index in inspect(connection).get_indexes(table_name)}
        if index_name in indexes:
            op.drop_index(index_name, table_name=table_name)
    for table_name, columns in (("new_question_options", OPTION_COLUMNS), ("new_questions", QUESTION_COLUMNS)):
        existing_columns = {column["name"] for column in inspect(connection).get_columns(table_name)}
        for column_name in reversed(tuple(columns)):
            if column_name in existing_columns:
                op.drop_column(table_name, column_name)
