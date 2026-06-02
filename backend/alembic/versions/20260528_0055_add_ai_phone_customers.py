"""add ai phone customer sync tables and jobs

Revision ID: 20260528_0055
Revises: 20260528_0054
Create Date: 2026-05-28 14:20:00
"""

from alembic import op
import json
import sqlalchemy as sa


revision = "20260528_0055"
down_revision = "20260528_0054"
branch_labels = None
depends_on = None


CUSTOMER_JOBS = [
    (
        "AI_PHONE_CUSTOMER_INCREMENTAL",
        "AI客户增量同步",
        30,
        35,
        {
            "mode": "INCREMENTAL",
            "pageSize": 100,
            "maxPages": 200,
            "detailConcurrency": 5,
            "basicDetailLimit": 500,
            "followConcurrency": 5,
            "followDetailLimit": 500,
            "detailTtlHours": 24,
        },
    ),
    (
        "AI_PHONE_CUSTOMER_CONSISTENCY_DAILY",
        "AI客户全量补全",
        1440,
        2880,
        {
            "mode": "CONSISTENCY",
            "pageSize": 100,
            "maxPages": 1000,
            "detailConcurrency": 5,
            "basicDetailLimit": 500,
            "followConcurrency": 5,
            "followDetailLimit": 500,
            "detailTtlHours": 24,
        },
    ),
]


def upgrade() -> None:
    """Create AI phone customer tables, permissions and scheduled jobs."""
    op.create_table(
        "ai_phone_customers",
        sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方客户ID"),
        sa.Column("customer_name", sa.String(length=128), nullable=True, comment="客户姓名"),
        sa.Column("customer_phone", sa.String(length=32), nullable=True, comment="客户手机"),
        sa.Column("normalized_phone", sa.String(length=32), nullable=True, comment="标准化手机号"),
        sa.Column("customer_status", sa.String(length=64), nullable=True, comment="客户状态"),
        sa.Column("source", sa.String(length=128), nullable=True, comment="客户来源"),
        sa.Column("tags", sa.JSON(), nullable=True, comment="客户标签"),
        sa.Column("interest_items", sa.JSON(), nullable=True, comment="意向项目列表"),
        sa.Column("creator_external_id", sa.String(length=128), nullable=True, comment="创建人三方ID"),
        sa.Column("creator_name", sa.String(length=128), nullable=True, comment="创建人姓名"),
        sa.Column("creator_local_user_id", sa.Integer(), nullable=True, comment="创建人本地用户ID"),
        sa.Column("employee_external_id", sa.String(length=128), nullable=True, comment="所属员工三方ID"),
        sa.Column("employee_name", sa.String(length=128), nullable=True, comment="所属员工姓名"),
        sa.Column("local_user_id", sa.Integer(), nullable=True, comment="本地用户ID"),
        sa.Column("department_external_id", sa.String(length=128), nullable=True, comment="所属部门三方ID"),
        sa.Column("department_name", sa.String(length=128), nullable=True, comment="所属部门名称"),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True, comment="分配时间"),
        sa.Column("third_created_at", sa.DateTime(timezone=True), nullable=True, comment="三方创建时间"),
        sa.Column("basic_detail_synced_at", sa.DateTime(timezone=True), nullable=True, comment="基础详情同步时间"),
        sa.Column("follow_detail_synced_at", sa.DateTime(timezone=True), nullable=True, comment="跟进详情同步时间"),
        sa.Column("raw_payload", sa.JSON(), nullable=True, comment="三方原始数据"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最后同步时间"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否删除"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("external_id", name="uq_ai_phone_customers_external_id"),
        comment="AI客户主表",
    )
    for column in (
        "customer_name",
        "customer_phone",
        "normalized_phone",
        "customer_status",
        "source",
        "creator_external_id",
        "creator_name",
        "creator_local_user_id",
        "employee_external_id",
        "employee_name",
        "local_user_id",
        "department_external_id",
        "assigned_at",
        "third_created_at",
        "basic_detail_synced_at",
        "follow_detail_synced_at",
        "last_synced_at",
        "is_deleted",
    ):
        op.create_index(op.f(f"ix_ai_phone_customers_{column}"), "ai_phone_customers", [column])

    op.create_table(
        "ai_phone_customer_basic_details",
        sa.Column("customer_id", sa.Integer(), nullable=False, comment="AI客户ID"),
        sa.Column("external_customer_id", sa.String(length=128), nullable=False, comment="三方客户ID"),
        sa.Column("profile_payload", sa.JSON(), nullable=True, comment="基础资料原始数据"),
        sa.Column("summary", sa.Text(), nullable=True, comment="基础资料摘要"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最后同步时间"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.ForeignKeyConstraint(["customer_id"], ["ai_phone_customers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("customer_id", name="uq_ai_phone_customer_basic_details_customer_id"),
        comment="AI客户基础详情表",
    )
    op.create_index(op.f("ix_ai_phone_customer_basic_details_customer_id"), "ai_phone_customer_basic_details", ["customer_id"])
    op.create_index(op.f("ix_ai_phone_customer_basic_details_external_customer_id"), "ai_phone_customer_basic_details", ["external_customer_id"])
    op.create_index(op.f("ix_ai_phone_customer_basic_details_last_synced_at"), "ai_phone_customer_basic_details", ["last_synced_at"])

    op.create_table(
        "ai_phone_customer_follow_records",
        sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方跟进记录ID"),
        sa.Column("customer_id", sa.Integer(), nullable=False, comment="AI客户ID"),
        sa.Column("external_customer_id", sa.String(length=128), nullable=False, comment="三方客户ID"),
        sa.Column("follow_type", sa.String(length=64), nullable=True, comment="跟进类型"),
        sa.Column("follow_content", sa.Text(), nullable=True, comment="跟进内容"),
        sa.Column("follow_user_name", sa.String(length=128), nullable=True, comment="跟进人姓名"),
        sa.Column("follow_at", sa.DateTime(timezone=True), nullable=True, comment="跟进时间"),
        sa.Column("raw_payload", sa.JSON(), nullable=True, comment="三方原始数据"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最后同步时间"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.ForeignKeyConstraint(["customer_id"], ["ai_phone_customers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_follow_records_external_id"),
        comment="AI客户跟进详情表",
    )
    for column in ("customer_id", "external_customer_id", "follow_type", "follow_at", "last_synced_at"):
        op.create_index(op.f(f"ix_ai_phone_customer_follow_records_{column}"), "ai_phone_customer_follow_records", [column])

    _seed_permissions()
    _seed_jobs()


def downgrade() -> None:
    """Drop AI phone customer tables and disable seeded jobs."""
    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET enabled = false,
                status = 'INACTIVE',
                remark = '回滚后停用AI客户同步任务',
                updated_at = CURRENT_TIMESTAMP
            WHERE job_code IN ('AI_PHONE_CUSTOMER_INCREMENTAL', 'AI_PHONE_CUSTOMER_CONSISTENCY_DAILY')
            """
        )
    )
    op.drop_table("ai_phone_customer_follow_records")
    op.drop_table("ai_phone_customer_basic_details")
    op.drop_table("ai_phone_customers")


def _seed_permissions() -> None:
    connection = op.get_bind()
    permissions = [
        ("ai-phone:customer:menu", "AI客户管理", "MENU", "/ai-phone/customers", "AiPhoneCustomers", "ai-phone:menu", 3),
        ("ai-phone:customer:list", "AI客户列表", "BUTTON", None, None, "ai-phone:customer:menu", 1),
        ("ai-phone:customer:detail", "查看AI客户详情", "BUTTON", None, None, "ai-phone:customer:menu", 2),
        ("ai-phone:customer:sync-crm", "同步AI客户到CRM", "BUTTON", None, None, "ai-phone:customer:menu", 3),
    ]
    for code, name, permission_type, path, component, parent_code, sort in permissions:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    code, name, type, path, route_name,
                    parent_id, sort, status, created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :code, :name, :permission_type, :path, :component,
                    (SELECT id FROM unified_permissions WHERE code = :parent_code LIMIT 1),
                    :sort, 'ACTIVE', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                ON CONFLICT (code) DO UPDATE
                SET name = EXCLUDED.name,
                    type = EXCLUDED.type,
                    path = EXCLUDED.path,
                    route_name = EXCLUDED.route_name,
                    parent_id = EXCLUDED.parent_id,
                    sort = EXCLUDED.sort,
                    status = 'ACTIVE',
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {
                "code": code,
                "name": name,
                "permission_type": permission_type,
                "path": path,
                "component": component,
                "parent_code": parent_code,
                "sort": sort,
            },
        )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET sort = 4, updated_at = CURRENT_TIMESTAMP
            WHERE code = 'ai-phone:message:menu'
            """
        )
    )


def _seed_jobs() -> None:
    connection = op.get_bind()
    for job_code, job_name, interval_minutes, lookback_minutes, settings in CUSTOMER_JOBS:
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
                    :job_code, :job_name, 'AI_PHONE', 'ai_phone_customer_sync', 'INTERVAL',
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
