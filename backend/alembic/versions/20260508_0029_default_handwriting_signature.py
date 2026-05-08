"""default handwriting signature type

Revision ID: 20260508_0029
Revises: 20260508_0028
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa


revision = "20260508_0029"
down_revision = "20260508_0028"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in the public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Set C-end contract signature type default to handwriting."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_signatures"):
        op.alter_column(
            "c_contract_signatures",
            "signature_type",
            existing_type=sa.String(length=32),
            server_default="HANDWRITING",
            existing_nullable=False,
        )


def downgrade() -> None:
    """Restore C-end contract signature type default to text."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_signatures"):
        op.alter_column(
            "c_contract_signatures",
            "signature_type",
            existing_type=sa.String(length=32),
            server_default="TEXT",
            existing_nullable=False,
        )
