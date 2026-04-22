"""remove redundant enterprise profile fields

Revision ID: 20260422_0009
Revises: 20260421_0008
Create Date: 2026-04-22 18:40:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260422_0009"
down_revision = "20260421_0008"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether the target column exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def upgrade() -> None:
    """Drop enterprise fields that are either unused or derivable from business data."""
    connection = op.get_bind()
    for column_name in [
        "annual_revenue",
        "website",
        "lifecycle_stage",
        "customer_value_score",
        "potential_value_score",
        "active_contracts",
        "total_contract_value",
        "active_projects",
        "total_trainees",
    ]:
        if _column_exists(connection, "enterprise_customers", column_name):
            op.drop_column("enterprise_customers", column_name)


def downgrade() -> None:
    """Recreate removed enterprise profile fields."""
    connection = op.get_bind()
    enterprise_columns = [
        ("annual_revenue", sa.Column("annual_revenue", sa.Numeric(15, 2), nullable=True)),
        ("website", sa.Column("website", sa.String(length=200), nullable=True)),
        ("lifecycle_stage", sa.Column("lifecycle_stage", sa.String(length=50), nullable=True)),
        ("customer_value_score", sa.Column("customer_value_score", sa.Numeric(5, 2), nullable=True)),
        ("potential_value_score", sa.Column("potential_value_score", sa.Numeric(5, 2), nullable=True)),
        (
            "active_contracts",
            sa.Column("active_contracts", sa.Integer(), nullable=False, server_default="0"),
        ),
        (
            "total_contract_value",
            sa.Column("total_contract_value", sa.Numeric(15, 2), nullable=False, server_default="0"),
        ),
        (
            "active_projects",
            sa.Column("active_projects", sa.Integer(), nullable=False, server_default="0"),
        ),
        (
            "total_trainees",
            sa.Column("total_trainees", sa.Integer(), nullable=False, server_default="0"),
        ),
    ]
    for column_name, column in enterprise_columns:
        if not _column_exists(connection, "enterprise_customers", column_name):
            op.add_column("enterprise_customers", column)

