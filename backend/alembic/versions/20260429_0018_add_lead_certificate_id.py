"""add lead intended certificate id

Revision ID: 20260429_0018
Revises: 20260429_0017
Create Date: 2026-04-29 18:10:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260429_0018"
down_revision = "20260429_0017"
branch_labels = None
depends_on = None


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a table column exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether a table index exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def upgrade() -> None:
    """Add the certificate id field used by C-end lead intention."""
    connection = op.get_bind()
    if not _column_exists(connection, "leads", "certificate_id"):
        op.add_column("leads", sa.Column("certificate_id", sa.Integer(), nullable=True))
    if not _index_exists(connection, "leads", "ix_leads_certificate_id"):
        op.create_index("ix_leads_certificate_id", "leads", ["certificate_id"])
    op.execute(
        """
        UPDATE leads l
        SET certificate_id = c.id,
            profession = c.certificate_name
        FROM certificates c
        WHERE l.certificate_id IS NULL
          AND l.profession IS NOT NULL
          AND l.profession <> ''
          AND c.is_deleted = FALSE
          AND (
              c.certificate_name = l.profession
              OR c.certificate_name = split_part(l.profession, ' / ', 1)
          )
        """
    )


def downgrade() -> None:
    """Remove the certificate id field."""
    connection = op.get_bind()
    if _index_exists(connection, "leads", "ix_leads_certificate_id"):
        op.drop_index("ix_leads_certificate_id", table_name="leads")
    if _column_exists(connection, "leads", "certificate_id"):
        op.drop_column("leads", "certificate_id")
