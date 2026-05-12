"""convert crm city fields to json arrays

Revision ID: 20260429_0017
Revises: 20260429_0016
Create Date: 2026-04-29 16:20:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260429_0017"
down_revision = "20260429_0016"
branch_labels = None
depends_on = None


def _upgrade_city_column(table_name: str) -> None:
    """Convert one legacy text city column into a JSONB region-code path."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if "city" not in {column["name"] for column in inspector.get_columns(table_name, schema="public")}:
        return
    op.execute(
        f"""
        ALTER TABLE {table_name}
        ALTER COLUMN city TYPE JSONB
        USING CASE
            WHEN city IS NULL OR trim(city) = '' THEN NULL
            WHEN left(trim(city), 1) = '[' THEN city::jsonb
            ELSE jsonb_build_array(city)
        END
        """
    )


def _downgrade_city_column(table_name: str, length: int) -> None:
    """Convert one JSONB city column back to text for rollback."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if "city" not in {column["name"] for column in inspector.get_columns(table_name, schema="public")}:
        return
    op.execute(
        f"""
        ALTER TABLE {table_name}
        ALTER COLUMN city TYPE VARCHAR({length})
        USING CASE
            WHEN city IS NULL THEN NULL
            WHEN jsonb_typeof(city) = 'array' THEN city #>> '{{}}'
            ELSE city::text
        END
        """
    )


def upgrade() -> None:
    """Upgrade CRM city columns to JSONB arrays."""
    _upgrade_city_column("customers")
    _upgrade_city_column("leads")
    _upgrade_city_column("enterprise_customers")


def downgrade() -> None:
    """Downgrade CRM city columns to text."""
    _downgrade_city_column("enterprise_customers", 50)
    _downgrade_city_column("leads", 100)
    _downgrade_city_column("customers", 100)
