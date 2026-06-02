"""add scheduled job checkpoints

Revision ID: 20260601_0055
Revises: 20260527_0051
Create Date: 2026-06-01 16:20:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260601_0055"
down_revision = "20260527_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create scheduled job checkpoint table and conservative backfill settings."""
    op.create_table(
        "scheduled_job_checkpoints",
        sa.Column("job_code", sa.String(length=64), nullable=False, comment="任务编码"),
        sa.Column("sync_type", sa.String(length=64), nullable=False, comment="同步类型"),
        sa.Column("cursor_type", sa.String(length=64), nullable=False, server_default="PAGE", comment="游标类型"),
        sa.Column("cursor_value", sa.String(length=255), nullable=True, comment="游标值"),
        sa.Column("last_page_no", sa.Integer(), nullable=False, server_default="0", comment="最近页码"),
        sa.Column("last_business_time", sa.DateTime(timezone=True), nullable=True, comment="最近业务时间"),
        sa.Column("last_external_id", sa.String(length=128), nullable=True, comment="最近第三方ID"),
        sa.Column("checkpoint_status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="断点状态"),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True, comment="最近成功时间"),
        sa.Column("last_error", sa.Text(), nullable=True, comment="最近错误信息"),
        sa.Column("extra_state", sa.JSON(), nullable=True, comment="扩展状态"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        sa.UniqueConstraint("job_code", "sync_type", "cursor_type", name="uq_scheduled_job_checkpoints_cursor"),
        comment="系统定时任务断点游标表",
    )
    for column in (
        "job_code",
        "sync_type",
        "cursor_type",
        "last_business_time",
        "last_external_id",
        "checkpoint_status",
        "last_success_at",
    ):
        op.create_index(f"ix_scheduled_job_checkpoints_{column}", "scheduled_job_checkpoints", [column])

    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET settings = jsonb_set(
                    jsonb_set(COALESCE(settings, '{}'::json)::jsonb, '{pageSize}', '50'::jsonb, true),
                    '{maxPages}', '120'::jsonb, true
                ),
                timeout_seconds = GREATEST(timeout_seconds, 300),
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code IN (
                'AI_PHONE_SMS_CONSISTENCY_DAILY',
                'AI_PHONE_WECHAT_CALL_CONSISTENCY_DAILY',
                'AI_PHONE_VISIT_CONSISTENCY_DAILY',
                'ai_phone_message_sync'
            )
            """
        )
    )


def downgrade() -> None:
    """Drop scheduled job checkpoint table."""
    for column in (
        "last_success_at",
        "checkpoint_status",
        "last_external_id",
        "last_business_time",
        "cursor_type",
        "sync_type",
        "job_code",
    ):
        op.drop_index(f"ix_scheduled_job_checkpoints_{column}", table_name="scheduled_job_checkpoints")
    op.drop_table("scheduled_job_checkpoints")
