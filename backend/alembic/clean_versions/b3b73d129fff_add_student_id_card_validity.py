"""add student id card validity

Revision ID: b3b73d129fff
Revises: 314149d4e433
Create Date: 2026-07-13 16:32:42.995825
"""
from alembic import op
import sqlalchemy as sa


revision = 'b3b73d129fff'
down_revision = '314149d4e433'
branch_labels = None
depends_on = None


TABLE_NAME = "students"
COLUMN_NAME = "id_card_valid_period"
COLUMN_COMMENT = "身份证件有效期"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a column exists on the current database."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _set_column_comment(connection) -> None:
    """Set the Chinese comment for the ID-card validity column."""
    if connection.dialect.name == "postgresql":
        op.alter_column(TABLE_NAME, COLUMN_NAME, existing_type=sa.String(length=64), comment=COLUMN_COMMENT)


def upgrade() -> None:
    """Add student ID-card validity period field."""
    connection = op.get_bind()
    if not _column_exists(connection, TABLE_NAME, COLUMN_NAME):
        op.add_column(TABLE_NAME, sa.Column(COLUMN_NAME, sa.String(length=64), nullable=True, comment=COLUMN_COMMENT))
    _set_column_comment(connection)


def downgrade() -> None:
    """Remove student ID-card validity period field."""
    connection = op.get_bind()
    if _column_exists(connection, TABLE_NAME, COLUMN_NAME):
        op.drop_column(TABLE_NAME, COLUMN_NAME)
