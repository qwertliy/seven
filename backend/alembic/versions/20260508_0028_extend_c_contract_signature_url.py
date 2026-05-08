"""extend c contract signature image url

Revision ID: 20260508_0028
Revises: 20260508_0027
Create Date: 2026-05-08
"""

from alembic import op
import sqlalchemy as sa


revision = "20260508_0028"
down_revision = "20260508_0027"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in the public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def upgrade() -> None:
    """Extend C-end contract signature image URL length and default signature type."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_signatures"):
        op.alter_column(
            "c_contract_signatures",
            "signature_image_url",
            existing_type=sa.String(length=500),
            type_=sa.String(length=2000),
            existing_nullable=True,
        )
        op.alter_column(
            "c_contract_signatures",
            "signature_type",
            existing_type=sa.String(length=32),
            server_default="HANDWRITING",
            existing_nullable=False,
        )


def downgrade() -> None:
    """Restore C-end contract signature image URL length and default signature type."""
    connection = op.get_bind()
    if _table_exists(connection, "c_contract_signatures"):
        op.alter_column(
            "c_contract_signatures",
            "signature_type",
            existing_type=sa.String(length=32),
            server_default="TEXT",
            existing_nullable=False,
        )
        op.alter_column(
            "c_contract_signatures",
            "signature_image_url",
            existing_type=sa.String(length=2000),
            type_=sa.String(length=500),
            existing_nullable=True,
        )
