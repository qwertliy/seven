"""add student candidate photo file

Revision ID: 14023b902dcf
Revises: 5d6153151936
Create Date: 2026-07-17 15:54:38.429664
"""
from alembic import op
import sqlalchemy as sa

revision = '14023b902dcf'
down_revision = '5d6153151936'
branch_labels = None
depends_on = None


TABLE_NAME = "students"
COLUMN_NAME = "candidate_photo_file"
COLUMN_COMMENT = "考生照片附件"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a column exists on the current database."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _set_column_comment(connection) -> None:
    """Set the Chinese comment for the candidate photo column."""
    if connection.dialect.name == "postgresql":
        op.alter_column(TABLE_NAME, COLUMN_NAME, existing_type=sa.JSON(), comment=COLUMN_COMMENT)


def upgrade() -> None:
    """Add student candidate photo file field."""
    connection = op.get_bind()
    if not _column_exists(connection, TABLE_NAME, COLUMN_NAME):
        op.add_column(
            TABLE_NAME,
            sa.Column(COLUMN_NAME, sa.JSON(), nullable=True, comment=COLUMN_COMMENT),
        )
    _set_column_comment(connection)


def downgrade() -> None:
    """Remove student candidate photo file field."""
    connection = op.get_bind()
    if _column_exists(connection, TABLE_NAME, COLUMN_NAME):
        op.drop_column(TABLE_NAME, COLUMN_NAME)
