"""extend bidding workflow fields

Revision ID: 20260426_0013
Revises: 20260423_0012
Create Date: 2026-04-26 10:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260426_0013"
down_revision = "20260423_0012"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether the target column already exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether the target index already exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def upgrade() -> None:
    """Add structured workflow fields to opportunity bidding records."""
    connection = op.get_bind()
    columns = [
        ("tender_requirements", sa.Column("tender_requirements", sa.Text(), nullable=True)),
        ("bidding_documents", sa.Column("bidding_documents", sa.JSON(), nullable=True)),
        ("competitors", sa.Column("competitors", sa.JSON(), nullable=True)),
        ("lost_review", sa.Column("lost_review", sa.JSON(), nullable=True)),
        ("is_periodic", sa.Column("is_periodic", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("next_expected_bidding_date", sa.Column("next_expected_bidding_date", sa.String(length=32), nullable=True)),
        ("synced_library_id", sa.Column("synced_library_id", sa.Integer(), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "opportunity_biddings", column_name):
            op.add_column("opportunity_biddings", column)
    if _column_exists(connection, "opportunity_biddings", "synced_library_id") and not _index_exists(
        connection,
        "opportunity_biddings",
        "ix_opportunity_biddings_synced_library_id",
    ):
        op.create_index(
            "ix_opportunity_biddings_synced_library_id",
            "opportunity_biddings",
            ["synced_library_id"],
            unique=False,
        )


def downgrade() -> None:
    """Remove structured workflow fields from opportunity bidding records."""
    connection = op.get_bind()
    if _index_exists(connection, "opportunity_biddings", "ix_opportunity_biddings_synced_library_id"):
        op.drop_index("ix_opportunity_biddings_synced_library_id", table_name="opportunity_biddings")
    for column_name in [
        "synced_library_id",
        "next_expected_bidding_date",
        "is_periodic",
        "lost_review",
        "competitors",
        "bidding_documents",
        "tender_requirements",
    ]:
        if _column_exists(connection, "opportunity_biddings", column_name):
            op.drop_column("opportunity_biddings", column_name)
