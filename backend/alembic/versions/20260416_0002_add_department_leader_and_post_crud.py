"""add department leader user and post crud support

Revision ID: 20260416_0002
Revises: 20260414_0001
Create Date: 2026-04-16 16:40:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260416_0002"
down_revision = "20260414_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "unified_departments",
        sa.Column("leader_user_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_unified_departments_leader_user_id",
        "unified_departments",
        "unified_users",
        ["leader_user_id"],
        ["id"],
    )
    op.execute(
        """
        WITH unique_named_users AS (
            SELECT MIN(id) AS id, BTRIM(real_name) AS real_name
            FROM unified_users
            WHERE is_deleted = FALSE
              AND status = 'ACTIVE'
              AND real_name IS NOT NULL
              AND BTRIM(real_name) <> ''
            GROUP BY BTRIM(real_name)
            HAVING COUNT(*) = 1
        )
        UPDATE unified_departments AS department
        SET leader_user_id = user_match.id
        FROM unique_named_users AS user_match
        WHERE department.leader_user_id IS NULL
          AND department.leader IS NOT NULL
          AND BTRIM(department.leader) <> ''
          AND BTRIM(department.leader) = user_match.real_name
        """
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_unified_departments_leader_user_id",
        "unified_departments",
        type_="foreignkey",
    )
    op.drop_column("unified_departments", "leader_user_id")
