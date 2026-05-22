"""link contracts to opportunities

Revision ID: 20260520_0045a
Revises: 20260519_0044
Create Date: 2026-05-20
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260520_0045a"
down_revision = "20260519_0044"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {
        column["name"]
        for column in sa.inspect(connection).get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {
        index["name"]
        for index in sa.inspect(connection).get_indexes(table_name, schema="public")
    }


def _foreign_key_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in public schema."""
    return fk_name in {
        foreign_key["name"]
        for foreign_key in sa.inspect(connection).get_foreign_keys(table_name, schema="public")
    }


def upgrade() -> None:
    """Add opportunity relation to B-end contracts."""
    connection = op.get_bind()
    if not _column_exists(connection, "contracts", "opportunity_id"):
        op.add_column("contracts", sa.Column("opportunity_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "contracts", "ix_contracts_opportunity_id"):
        op.create_index("ix_contracts_opportunity_id", "contracts", ["opportunity_id"])
    if not _foreign_key_exists(connection, "contracts", "fk_contracts_opportunity_id_opportunities"):
        op.create_foreign_key(
            "fk_contracts_opportunity_id_opportunities",
            "contracts",
            "opportunities",
            ["opportunity_id"],
            ["id"],
        )
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Remove opportunity relation from B-end contracts."""
    connection = op.get_bind()
    if _foreign_key_exists(connection, "contracts", "fk_contracts_opportunity_id_opportunities"):
        op.drop_constraint("fk_contracts_opportunity_id_opportunities", "contracts", type_="foreignkey")
    if _index_exists(connection, "contracts", "ix_contracts_opportunity_id"):
        op.drop_index("ix_contracts_opportunity_id", table_name="contracts")
    if _column_exists(connection, "contracts", "opportunity_id"):
        op.drop_column("contracts", "opportunity_id")
    apply_model_comments(Base.metadata)
