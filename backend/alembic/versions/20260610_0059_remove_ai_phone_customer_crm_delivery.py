"""remove ai phone customer crm delivery entry

Revision ID: 20260610_0059
Revises: 20260529_0058
Create Date: 2026-06-10 16:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260610_0059"
down_revision = "20260529_0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Remove AI customer CRM delivery settings and permission."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET settings = (COALESCE(settings, '{}'::json)::jsonb - 'deliverToCrm')::json,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code IN (
                'AI_PHONE_CUSTOMER_INCREMENTAL',
                'AI_PHONE_CUSTOMER_CONSISTENCY_DAILY'
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            DELETE FROM unified_role_permissions
            WHERE permission_id IN (
                SELECT id FROM unified_permissions
                WHERE code = 'ai-phone:customer:sync-crm'
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET status = 'INACTIVE',
                is_deleted = true,
                updated_at = CURRENT_TIMESTAMP
            WHERE code = 'ai-phone:customer:sync-crm'
            """
        )
    )


def downgrade() -> None:
    """Keep AI customer CRM delivery removed."""
