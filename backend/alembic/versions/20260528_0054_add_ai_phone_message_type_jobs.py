"""add ai phone message type sync jobs

Revision ID: 20260528_0054
Revises: 20260528_0053
Create Date: 2026-05-28 09:40:00
"""

from alembic import op
import json
import sqlalchemy as sa


revision = "20260528_0054"
down_revision = "20260528_0053"
branch_labels = None
depends_on = None


JOBS = [
    ("AI_PHONE_SMS_INCREMENTAL", "AI手机短信增量同步", 30, 35, {"syncType": "SMS", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
    ("AI_PHONE_SMS_CONSISTENCY_DAILY", "AI手机短信全量补全", 1440, 2880, {"syncType": "SMS", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
    ("AI_PHONE_WECHAT_CALL_INCREMENTAL", "AI微信语音增量同步", 30, 35, {"syncType": "WECHAT_CALL", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
    ("AI_PHONE_WECHAT_CALL_CONSISTENCY_DAILY", "AI微信语音全量补全", 1440, 2880, {"syncType": "WECHAT_CALL", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
    ("AI_PHONE_VISIT_INCREMENTAL", "AI面谈拜访增量同步", 30, 35, {"syncType": "VISIT", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
    ("AI_PHONE_VISIT_CONSISTENCY_DAILY", "AI面谈拜访全量补全", 1440, 2880, {"syncType": "VISIT", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
]


def upgrade() -> None:
    """Seed per-type AI phone message incremental and consistency jobs."""
    connection = op.get_bind()
    for job_code, job_name, interval_minutes, lookback_minutes, settings in JOBS:
        connection.execute(
            sa.text(
                """
                INSERT INTO scheduled_jobs (
                    job_code, job_name, category, handler_key, schedule_type,
                    interval_minutes, lookback_minutes, enabled, running_status,
                    last_run_summary, last_run_snapshot, max_concurrency,
                    batch_size, retry_count, timeout_seconds, settings, status,
                    created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :job_code, :job_name, 'AI_PHONE', 'ai_phone_message_sync', 'INTERVAL',
                    :interval_minutes, :lookback_minutes, true, 'IDLE',
                    '{}'::json, '{}'::json, 1,
                    20, 3, 120, CAST(:settings AS json), 'ACTIVE',
                    1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                ON CONFLICT (job_code) DO UPDATE
                SET job_name = EXCLUDED.job_name,
                    category = EXCLUDED.category,
                    handler_key = EXCLUDED.handler_key,
                    interval_minutes = EXCLUDED.interval_minutes,
                    lookback_minutes = EXCLUDED.lookback_minutes,
                    enabled = true,
                    status = 'ACTIVE',
                    settings = EXCLUDED.settings,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "job_code": job_code,
                "job_name": job_name,
                "interval_minutes": interval_minutes,
                "lookback_minutes": lookback_minutes,
                "settings": json.dumps(settings, ensure_ascii=False),
            },
        )


def downgrade() -> None:
    """Disable seeded per-type AI phone message jobs."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET enabled = false,
                status = 'INACTIVE',
                remark = '回滚后停用AI手机消息分类同步任务',
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code IN (
                'AI_PHONE_SMS_INCREMENTAL',
                'AI_PHONE_SMS_CONSISTENCY_DAILY',
                'AI_PHONE_WECHAT_CALL_INCREMENTAL',
                'AI_PHONE_WECHAT_CALL_CONSISTENCY_DAILY',
                'AI_PHONE_VISIT_INCREMENTAL',
                'AI_PHONE_VISIT_CONSISTENCY_DAILY'
            )
            """
        )
    )
