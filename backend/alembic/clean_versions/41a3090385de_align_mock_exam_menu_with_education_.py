"""align mock exam menu with education navigation

Revision ID: 41a3090385de
Revises: 7d5e6d2684cc
Create Date: 2026-07-17 17:03:58.597885
"""
import sqlalchemy as sa
from alembic import op



revision = "41a3090385de"
down_revision = "7d5e6d2684cc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Move the mock-exam menu group under education to match the sidebar."""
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
            SET parent_id = :parent_id,
                name = '模拟考试',
                type = 'MENU',
                path = NULL,
                route_name = NULL,
                sort = 18,
                status = 'ACTIVE',
                is_deleted = false,
                updated_by = 1
            WHERE code = 'education:mock-exam:group'
            """
        ),
        {"parent_id": education_menu_id},
    )


def downgrade() -> None:
    """Restore the previous product-menu location."""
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
            SET parent_id = :parent_id, sort = 30, updated_by = 1
            WHERE code = 'education:mock-exam:group'
            """
        ),
        {"parent_id": product_menu_id},
    )
