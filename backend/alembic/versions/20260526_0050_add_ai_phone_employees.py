"""add ai phone employee local cache

Revision ID: 20260526_0050
Revises: 20260523_0049
Create Date: 2026-05-26
"""

from alembic import op
import sqlalchemy as sa


revision = "20260526_0050"
down_revision = "20260523_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create AI phone employee cache table and seed daily sync job."""
    op.create_table(
        "ai_phone_employees",
        sa.Column("external_id", sa.String(length=128), nullable=False, comment="第三方记录ID"),
        sa.Column("employee_name", sa.String(length=128), nullable=True, comment="员工姓名"),
        sa.Column("app_account", sa.String(length=128), nullable=True, comment="APP账号"),
        sa.Column("app_nick_name", sa.String(length=128), nullable=True, comment="APP昵称"),
        sa.Column("mobile", sa.String(length=32), nullable=True, comment="手机号"),
        sa.Column("normalized_mobile", sa.String(length=32), nullable=True, comment="标准化手机号"),
        sa.Column("department", sa.String(length=500), nullable=True, comment="部门"),
        sa.Column("position", sa.String(length=500), nullable=True, comment="职位"),
        sa.Column("employee_status", sa.String(length=32), nullable=True, comment="员工状态"),
        sa.Column("employee_status_text", sa.String(length=64), nullable=True, comment="员工状态文本"),
        sa.Column("local_user_id", sa.Integer(), nullable=True, comment="本地用户ID"),
        sa.Column("bind_status", sa.String(length=32), nullable=False, server_default="UNBOUND", comment="绑定状态"),
        sa.Column("bind_reason", sa.String(length=255), nullable=True, comment="绑定原因"),
        sa.Column("raw_payload", sa.JSON(), nullable=True, comment="第三方原始数据"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最近同步时间"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("id", sa.Integer(), nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("external_id", name="uq_ai_phone_employees_external_id"),
        comment="AI手机员工缓存表",
    )
    op.create_index("ix_ai_phone_employees_employee_name", "ai_phone_employees", ["employee_name"])
    op.create_index("ix_ai_phone_employees_app_account", "ai_phone_employees", ["app_account"])
    op.create_index("ix_ai_phone_employees_mobile", "ai_phone_employees", ["mobile"])
    op.create_index("ix_ai_phone_employees_normalized_mobile", "ai_phone_employees", ["normalized_mobile"])
    op.create_index("ix_ai_phone_employees_employee_status", "ai_phone_employees", ["employee_status"])
    op.create_index("ix_ai_phone_employees_local_user_id", "ai_phone_employees", ["local_user_id"])
    op.create_index("ix_ai_phone_employees_bind_status", "ai_phone_employees", ["bind_status"])
    op.create_index("ix_ai_phone_employees_last_synced_at", "ai_phone_employees", ["last_synced_at"])
    op.create_index("ix_ai_phone_employees_is_deleted", "ai_phone_employees", ["is_deleted"])
    op.execute(
        sa.text(
            """
            INSERT INTO scheduled_jobs (
                job_code, job_name, category, handler_key, schedule_type, interval_minutes,
                lookback_minutes, enabled, running_status, next_run_at, last_run_summary,
                max_concurrency, batch_size, retry_count, timeout_seconds, settings,
                last_run_snapshot, status, created_by, updated_by, remark
            )
            SELECT
                'AI_PHONE_EMPLOYEE_SYNC_DAILY', 'AI手机员工同步', 'AI_PHONE',
                'ai_phone_employee_sync', 'DAILY', 1440, 1440, TRUE, 'IDLE',
                NULL, '{}'::json, 1, 100, 3, 300,
                '{"runAt":"00:00","pageSize":100,"maxPages":200}'::json,
                '{}'::json, 'ACTIVE', 1, 1, '每天凌晨00:00同步AI手机员工信息'
            WHERE NOT EXISTS (
                SELECT 1 FROM scheduled_jobs WHERE job_code = 'AI_PHONE_EMPLOYEE_SYNC_DAILY'
            )
            """
        )
    )


def downgrade() -> None:
    """Drop AI phone employee cache table and daily sync job."""
    op.execute(
        sa.text("DELETE FROM scheduled_jobs WHERE job_code = 'AI_PHONE_EMPLOYEE_SYNC_DAILY'")
    )
    op.drop_index("ix_ai_phone_employees_is_deleted", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_last_synced_at", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_bind_status", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_local_user_id", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_employee_status", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_normalized_mobile", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_mobile", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_app_account", table_name="ai_phone_employees")
    op.drop_index("ix_ai_phone_employees_employee_name", table_name="ai_phone_employees")
    op.drop_table("ai_phone_employees")
