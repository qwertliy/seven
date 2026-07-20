"""restore mock exam teaching menu alignment

Revision ID: bc9e1c02250b
Revises: 41a3090385de
Create Date: 2026-07-17 17:14:23.552849
"""
from alembic import op
import sqlalchemy as sa


revision = "bc9e1c02250b"
down_revision = "41a3090385de"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Align mock-exam permissions with the frontend teaching-management menu."""
    connection = op.get_bind()
    product_menu_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = 'product:menu' AND is_deleted = false
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if product_menu_id is None:
        return
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id,
                name = '模拟考试',
                type = 'MENU',
                path = NULL,
                route_name = NULL,
                sort = 30,
                status = 'ACTIVE',
                is_deleted = false,
                updated_by = 1
            WHERE code = 'education:mock-exam:group'
            """
        ),
        {"parent_id": product_menu_id},
    )


def downgrade() -> None:
    """Restore the preceding education-menu placement."""
    connection = op.get_bind()
    education_menu_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = 'education:menu' AND is_deleted = false
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if education_menu_id is None:
        return
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id, sort = 18, updated_by = 1
            WHERE code = 'education:mock-exam:group'
            """
        ),
        {"parent_id": education_menu_id},
    )
