"""rename ai phone consistency job

Revision ID: 20260528_0053
Revises: 20260527_0052
Create Date: 2026-05-28 09:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260528_0053"
down_revision = "20260527_0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Rename AI phone verify job and update it to call consistency backfill semantics."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET job_code = 'ai_phone_message_sync',
                job_name = 'AI手机通话一致性补全',
                handler_key = 'ai_phone_message_sync',
                interval_minutes = 1440,
                lookback_minutes = 2880,
                settings = (
                    COALESCE(settings, '{}'::json)::jsonb
                    || jsonb_build_object(
                        'syncType', 'VERIFY',
                        'mode', 'CONSISTENCY',
                        'pageSize', COALESCE(NULLIF(COALESCE(settings ->> 'pageSize', ''), '')::int, 100),
                        'maxPages', COALESCE(NULLIF(COALESCE(settings ->> 'maxPages', ''), '')::int, 500),
                        'detailSyncEnabled', COALESCE(NULLIF(COALESCE(settings ->> 'detailSyncEnabled', ''), '')::boolean, true),
                        'detailConcurrency', COALESCE(NULLIF(COALESCE(settings ->> 'detailConcurrency', ''), '')::int, 5),
                        'detailLimit', COALESCE(NULLIF(COALESCE(settings ->> 'detailLimit', ''), '')::int, 5000)
                    )
                )::json,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code = 'AI_PHONE_MESSAGE_VERIFY_DAILY'
              AND NOT EXISTS (
                    SELECT 1
                    FROM scheduled_jobs target
                    WHERE target.job_code = 'ai_phone_message_sync'
              )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET job_name = 'AI手机通话一致性补全',
                handler_key = 'ai_phone_message_sync',
                interval_minutes = 1440,
                lookback_minutes = 2880,
                settings = (
                    COALESCE(settings, '{}'::json)::jsonb
                    || jsonb_build_object(
                        'syncType', 'VERIFY',
                        'mode', 'CONSISTENCY',
                        'pageSize', COALESCE(NULLIF(COALESCE(settings ->> 'pageSize', ''), '')::int, 100),
                        'maxPages', COALESCE(NULLIF(COALESCE(settings ->> 'maxPages', ''), '')::int, 500),
                        'detailSyncEnabled', COALESCE(NULLIF(COALESCE(settings ->> 'detailSyncEnabled', ''), '')::boolean, true),
                        'detailConcurrency', COALESCE(NULLIF(COALESCE(settings ->> 'detailConcurrency', ''), '')::int, 5),
                        'detailLimit', COALESCE(NULLIF(COALESCE(settings ->> 'detailLimit', ''), '')::int, 5000)
                    )
                )::json,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code = 'ai_phone_message_sync'
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET enabled = false,
                status = 'INACTIVE',
                remark = '历史重复任务，已由ai_phone_message_sync接管',
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code = 'AI_PHONE_MESSAGE_VERIFY_DAILY'
              AND EXISTS (
                    SELECT 1
                    FROM scheduled_jobs target
                    WHERE target.job_code = 'ai_phone_message_sync'
              )
            """
        )
    )


def downgrade() -> None:
    """Restore the old daily verify job code only."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET job_code = 'AI_PHONE_MESSAGE_VERIFY_DAILY',
                job_name = 'AI消息同步完整性校验',
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code = 'ai_phone_message_sync'
            """
        )
    )
