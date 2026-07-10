"""add customer id card no

Revision ID: 5aa2f37276cc
Revises: f833d69d2f61
Create Date: 2026-07-10 10:31:33.612905
"""
from alembic import op
import sqlalchemy as sa



revision = '5aa2f37276cc'
down_revision = 'f833d69d2f61'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "customers",
        sa.Column("id_card_no", sa.String(length=32), nullable=True, comment="身份证号"),
    )
    op.create_index("ix_customers_id_card_no", "customers", ["id_card_no"])


def downgrade() -> None:
    op.drop_index("ix_customers_id_card_no", table_name="customers")
    op.drop_column("customers", "id_card_no")
