"""update ai phone call sync job mode

Revision ID: 20260527_0052
Revises: 20260527_0051
Create Date: 2026-05-27 18:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260527_0052"
down_revision = "20260527_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Convert AI phone message sync jobs from ALL to CALL settings."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET settings = (
                    COALESCE(settings, '{}'::json)::jsonb
                    || jsonb_build_object(
                        'syncType', 'CALL',
                        'mode', COALESCE(NULLIF(COALESCE(settings ->> 'mode', ''), ''), 'INCREMENTAL'),
                        'pageSize', COALESCE(NULLIF(COALESCE(settings ->> 'pageSize', ''), '')::int, 100),
                        'maxPages', COALESCE(NULLIF(COALESCE(settings ->> 'maxPages', ''), '')::int, 200),
                        'detailSyncEnabled', COALESCE(NULLIF(COALESCE(settings ->> 'detailSyncEnabled', ''), '')::boolean, true),
                        'detailConcurrency', COALESCE(NULLIF(COALESCE(settings ->> 'detailConcurrency', ''), '')::int, 5),
                        'detailLimit', COALESCE(NULLIF(COALESCE(settings ->> 'detailLimit', ''), '')::int, 200)
                    )
                )::json,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code IN ('AI_PHONE_MESSAGE_INCREMENTAL', 'AI_PHONE_MESSAGE_SYNC_DEFAULT')
              AND COALESCE(settings ->> 'syncType', 'ALL') = 'ALL'
            """
        )
    )


def downgrade() -> None:
    """Keep CALL settings on downgrade to avoid reintroducing ALL semantics."""
    return None
