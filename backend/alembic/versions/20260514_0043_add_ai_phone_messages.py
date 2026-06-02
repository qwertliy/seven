"""add ai phone message local tables

Revision ID: 20260514_0043
Revises: 20260513_0042
Create Date: 2026-05-13 16:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260514_0043"
down_revision = "20260513_0042"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("ai-phone:message:menu", "AI消息管理", "MENU", None, "AiPhoneMessages", "ai-phone:menu", 3),
    ("ai-phone:message:call:list", "手机通话记录", "MENU", "/ai-phone/messages/calls", "AiPhoneCallRecords", "ai-phone:message:menu", 1),
    ("ai-phone:message:call:detail", "通话记录详情", "BUTTON", None, None, "ai-phone:message:call:list", 1),
    ("ai-phone:message:sms:list", "手机短信记录", "MENU", "/ai-phone/messages/sms", "AiPhoneSmsRecords", "ai-phone:message:menu", 2),
    ("ai-phone:message:wechat-call:list", "微信语音记录", "MENU", "/ai-phone/messages/wechat-calls", "AiPhoneWechatCalls", "ai-phone:message:menu", 3),
    ("ai-phone:message:visit:list", "面谈拜访记录", "MENU", "/ai-phone/messages/visits", "AiPhoneVisitRecords", "ai-phone:message:menu", 4),
    ("ai-phone:message:visit:detail", "面谈拜访详情", "BUTTON", None, None, "ai-phone:message:visit:list", 1),
    ("ai-phone:message:sync-job:list", "定时任务管理", "MENU", "/ai-phone/messages/sync-jobs", "AiPhoneSyncJobs", "ai-phone:message:menu", 5),
    ("ai-phone:message:sync-job:create", "新增同步任务", "BUTTON", None, None, "ai-phone:message:sync-job:list", 1),
    ("ai-phone:message:sync-job:update", "修改同步任务", "BUTTON", None, None, "ai-phone:message:sync-job:list", 2),
    ("ai-phone:message:sync-job:run", "执行同步任务", "BUTTON", None, None, "ai-phone:message:sync-job:list", 3),
)

TABLE_COMMENTS = {
    "ai_phone_departments": "AI手机组织架构缓存表",
    "ai_phone_sync_jobs": "AI消息同步任务配置表",
    "ai_phone_sync_runs": "AI消息同步执行记录表",
    "ai_phone_call_records": "AI手机通话记录表",
    "ai_phone_call_record_details": "AI手机通话详情表",
    "ai_phone_sms_records": "AI手机短信记录表",
    "ai_phone_wechat_call_records": "AI手机微信语音记录表",
    "ai_phone_visit_records": "AI手机面谈拜访记录表",
}

COLUMN_COMMENTS = {
    "external_id": "第三方记录ID",
    "parent_external_id": "第三方父部门ID",
    "department_name": "部门名称",
    "department_path": "部门路径",
    "raw_payload": "第三方原始数据",
    "last_synced_at": "最近同步时间",
    "job_code": "任务编码",
    "job_name": "任务名称",
    "sync_type": "同步类型",
    "interval_minutes": "同步间隔分钟数",
    "lookback_minutes": "同步回看分钟数",
    "enabled": "是否启用",
    "last_run_at": "最近执行时间",
    "next_run_at": "下次执行时间",
    "last_success_at": "最近成功时间",
    "last_error": "最近错误",
    "settings": "扩展配置",
    "job_id": "同步任务ID",
    "window_start": "同步窗口开始时间",
    "window_end": "同步窗口结束时间",
    "started_at": "开始时间",
    "finished_at": "结束时间",
    "fetched_count": "拉取数量",
    "created_count": "新增数量",
    "updated_count": "更新数量",
    "failed_count": "失败数量",
    "error_message": "错误信息",
    "request_payload": "请求摘要",
    "response_summary": "响应摘要",
    "employee_external_id": "第三方员工ID",
    "employee_name": "员工姓名",
    "department_external_id": "第三方部门ID",
    "local_user_id": "本地用户ID",
    "customer_name": "客户姓名",
    "self_number": "我方号码",
    "peer_number": "对方号码",
    "call_type": "通话类型",
    "duration_seconds": "通话时长秒数",
    "recording_url": "录音地址",
    "detail_synced": "详情是否已同步",
    "transcript_status": "通话文本状态",
    "insight_status": "AI洞察状态",
    "call_record_id": "本地通话记录ID",
    "transcript_segments": "通话文本分段",
    "transcript_text": "通话文本",
    "ai_insight": "AI洞察正文",
    "ai_insight_json": "AI洞察结构化数据",
    "generated_at": "生成时间",
    "sender_number": "发送号码",
    "receiver_number": "接收号码",
    "direction": "收发方向",
    "sent_at": "发送时间",
    "wechat_nickname": "微信昵称",
    "wechat_account": "微信账号",
    "customer_phone": "客户手机号",
    "checkin_status": "打卡状态",
    "bind_status": "绑定状态",
    "start_location": "开始拜访地点",
    "ended_at": "结束拜访时间",
    "end_location": "结束拜访地点",
    "face_image_url": "人脸照片地址",
    "audio_items": "音频列表",
}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed AI phone message permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()

    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', FALSE, 1, 1
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            payload["id"] = existing_id
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
            permission_id = existing_id

        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def _seed_default_job(connection) -> None:
    """Seed default AI phone message sync job."""
    connection.execute(
        sa.text(
            """
            INSERT INTO ai_phone_sync_jobs (
                job_code, job_name, sync_type, interval_minutes, lookback_minutes,
                enabled, next_run_at, settings, status, created_by, updated_by
            )
            VALUES (
                'AI_PHONE_MESSAGE_INCREMENTAL',
                'AI消息记录增量同步',
                'ALL',
                30,
                35,
                TRUE,
                CURRENT_TIMESTAMP,
                '{}',
                'ACTIVE',
                1,
                1
            )
            ON CONFLICT (job_code) DO NOTHING
            """
        )
    )


def _apply_comments(connection) -> None:
    """Apply PostgreSQL table and column comments."""
    if connection.dialect.name != "postgresql":
        return

    def _comment_literal(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    for table_name, comment in TABLE_COMMENTS.items():
        connection.execute(sa.text(f"COMMENT ON TABLE {table_name} IS {_comment_literal(comment)}"))
    for table in (
        "ai_phone_departments",
        "ai_phone_sync_jobs",
        "ai_phone_sync_runs",
        "ai_phone_call_records",
        "ai_phone_call_record_details",
        "ai_phone_sms_records",
        "ai_phone_wechat_call_records",
        "ai_phone_visit_records",
    ):
        columns = connection.execute(
            sa.text(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = :table_name
                """
            ),
            {"table_name": table},
        ).scalars()
        for column_name in columns:
            comment = COLUMN_COMMENTS.get(column_name)
            if comment:
                connection.execute(
                    sa.text(f"COMMENT ON COLUMN {table}.{column_name} IS {_comment_literal(comment)}"),
                )


def upgrade() -> None:
    """Create AI phone message tables and seed permissions."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    if not inspector.has_table("ai_phone_departments"):
        op.create_table(
            "ai_phone_departments",
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("parent_external_id", sa.String(128), nullable=True),
            sa.Column("department_name", sa.String(128), nullable=False),
            sa.Column("department_path", sa.String(500), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_departments_external_id"),
        )
    if "ix_ai_phone_departments_parent_external_id" not in {index["name"] for index in inspector.get_indexes("ai_phone_departments")}:
        op.create_index("ix_ai_phone_departments_parent_external_id", "ai_phone_departments", ["parent_external_id"])
    if "ix_ai_phone_departments_last_synced_at" not in {index["name"] for index in inspector.get_indexes("ai_phone_departments")}:
        op.create_index("ix_ai_phone_departments_last_synced_at", "ai_phone_departments", ["last_synced_at"])

    if not inspector.has_table("ai_phone_sync_jobs"):
        op.create_table(
            "ai_phone_sync_jobs",
            sa.Column("job_code", sa.String(64), nullable=False),
            sa.Column("job_name", sa.String(128), nullable=False),
            sa.Column("sync_type", sa.String(32), nullable=False),
            sa.Column("interval_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("lookback_minutes", sa.Integer(), nullable=False, server_default="35"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("settings", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("job_code", name="uq_ai_phone_sync_jobs_job_code"),
        )
    sync_job_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_sync_jobs")} if inspector.has_table("ai_phone_sync_jobs") else set()
    if "ix_ai_phone_sync_jobs_sync_type" not in sync_job_indexes:
        op.create_index("ix_ai_phone_sync_jobs_sync_type", "ai_phone_sync_jobs", ["sync_type"])
    if "ix_ai_phone_sync_jobs_enabled" not in sync_job_indexes:
        op.create_index("ix_ai_phone_sync_jobs_enabled", "ai_phone_sync_jobs", ["enabled"])
    if "ix_ai_phone_sync_jobs_next_run_at" not in sync_job_indexes:
        op.create_index("ix_ai_phone_sync_jobs_next_run_at", "ai_phone_sync_jobs", ["next_run_at"])

    if not inspector.has_table("ai_phone_sync_runs"):
        op.create_table(
            "ai_phone_sync_runs",
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("ai_phone_sync_jobs.id"), nullable=True),
            sa.Column("sync_type", sa.String(32), nullable=False),
            sa.Column("window_start", sa.DateTime(timezone=True), nullable=True),
            sa.Column("window_end", sa.DateTime(timezone=True), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="RUNNING"),
            sa.Column("fetched_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("request_payload", sa.JSON(), nullable=True),
            sa.Column("response_summary", sa.JSON(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    sync_run_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_sync_runs")} if inspector.has_table("ai_phone_sync_runs") else set()
    if "ix_ai_phone_sync_runs_job_id" not in sync_run_indexes:
        op.create_index("ix_ai_phone_sync_runs_job_id", "ai_phone_sync_runs", ["job_id"])
    if "ix_ai_phone_sync_runs_sync_type" not in sync_run_indexes:
        op.create_index("ix_ai_phone_sync_runs_sync_type", "ai_phone_sync_runs", ["sync_type"])
    if "ix_ai_phone_sync_runs_status" not in sync_run_indexes:
        op.create_index("ix_ai_phone_sync_runs_status", "ai_phone_sync_runs", ["status"])
    if "ix_ai_phone_sync_runs_started_at" not in sync_run_indexes:
        op.create_index("ix_ai_phone_sync_runs_started_at", "ai_phone_sync_runs", ["started_at"])

    if not inspector.has_table("ai_phone_call_records"):
        op.create_table(
            "ai_phone_call_records",
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("employee_external_id", sa.String(128), nullable=True),
            sa.Column("employee_name", sa.String(128), nullable=True),
            sa.Column("department_external_id", sa.String(128), nullable=True),
            sa.Column("department_name", sa.String(128), nullable=True),
            sa.Column("local_user_id", sa.Integer(), nullable=True),
            sa.Column("customer_name", sa.String(128), nullable=True),
            sa.Column("self_number", sa.String(32), nullable=True),
            sa.Column("peer_number", sa.String(32), nullable=True),
            sa.Column("call_type", sa.String(32), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("recording_url", sa.String(1000), nullable=True),
            sa.Column("detail_synced", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("transcript_status", sa.String(32), nullable=True),
            sa.Column("insight_status", sa.String(32), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_call_records_external_id"),
        )
    call_record_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_call_records")} if inspector.has_table("ai_phone_call_records") else set()
    for column in ("employee_external_id", "department_external_id", "local_user_id", "self_number", "peer_number", "call_type", "started_at", "last_synced_at"):
        index_name = f"ix_ai_phone_call_records_{column}"
        if index_name not in call_record_indexes:
            op.create_index(index_name, "ai_phone_call_records", [column])

    if not inspector.has_table("ai_phone_call_record_details"):
        op.create_table(
            "ai_phone_call_record_details",
            sa.Column("call_record_id", sa.Integer(), sa.ForeignKey("ai_phone_call_records.id"), nullable=False),
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("transcript_segments", sa.JSON(), nullable=True),
            sa.Column("transcript_text", sa.Text(), nullable=True),
            sa.Column("ai_insight", sa.Text(), nullable=True),
            sa.Column("ai_insight_json", sa.JSON(), nullable=True),
            sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("call_record_id", name="uq_ai_phone_call_record_details_call_record_id"),
        )
    call_detail_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_call_record_details")} if inspector.has_table("ai_phone_call_record_details") else set()
    if "ix_ai_phone_call_record_details_call_record_id" not in call_detail_indexes:
        op.create_index("ix_ai_phone_call_record_details_call_record_id", "ai_phone_call_record_details", ["call_record_id"])
    if "ix_ai_phone_call_record_details_external_id" not in call_detail_indexes:
        op.create_index("ix_ai_phone_call_record_details_external_id", "ai_phone_call_record_details", ["external_id"])
    if "ix_ai_phone_call_record_details_last_synced_at" not in call_detail_indexes:
        op.create_index("ix_ai_phone_call_record_details_last_synced_at", "ai_phone_call_record_details", ["last_synced_at"])

    if not inspector.has_table("ai_phone_sms_records"):
        op.create_table(
            "ai_phone_sms_records",
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("employee_external_id", sa.String(128), nullable=True),
            sa.Column("employee_name", sa.String(128), nullable=True),
            sa.Column("department_external_id", sa.String(128), nullable=True),
            sa.Column("department_name", sa.String(128), nullable=True),
            sa.Column("local_user_id", sa.Integer(), nullable=True),
            sa.Column("sender_number", sa.String(32), nullable=True),
            sa.Column("receiver_number", sa.String(32), nullable=True),
            sa.Column("content", sa.Text(), nullable=True),
            sa.Column("direction", sa.String(32), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_sms_records_external_id"),
        )
    sms_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_sms_records")} if inspector.has_table("ai_phone_sms_records") else set()
    for column in ("employee_external_id", "department_external_id", "local_user_id", "sender_number", "receiver_number", "direction", "sent_at", "last_synced_at"):
        index_name = f"ix_ai_phone_sms_records_{column}"
        if index_name not in sms_indexes:
            op.create_index(index_name, "ai_phone_sms_records", [column])

    if not inspector.has_table("ai_phone_wechat_call_records"):
        op.create_table(
            "ai_phone_wechat_call_records",
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("employee_external_id", sa.String(128), nullable=True),
            sa.Column("employee_name", sa.String(128), nullable=True),
            sa.Column("department_external_id", sa.String(128), nullable=True),
            sa.Column("department_name", sa.String(128), nullable=True),
            sa.Column("local_user_id", sa.Integer(), nullable=True),
            sa.Column("wechat_nickname", sa.String(255), nullable=True),
            sa.Column("wechat_account", sa.String(128), nullable=True),
            sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("recording_url", sa.String(1000), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_wechat_call_records_external_id"),
        )
    wechat_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_wechat_call_records")} if inspector.has_table("ai_phone_wechat_call_records") else set()
    for column in ("employee_external_id", "department_external_id", "local_user_id", "wechat_account", "started_at", "last_synced_at"):
        index_name = f"ix_ai_phone_wechat_call_records_{column}"
        if index_name not in wechat_indexes:
            op.create_index(index_name, "ai_phone_wechat_call_records", [column])

    if not inspector.has_table("ai_phone_visit_records"):
        op.create_table(
            "ai_phone_visit_records",
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column("employee_external_id", sa.String(128), nullable=True),
            sa.Column("employee_name", sa.String(128), nullable=True),
            sa.Column("department_external_id", sa.String(128), nullable=True),
            sa.Column("department_name", sa.String(128), nullable=True),
            sa.Column("local_user_id", sa.Integer(), nullable=True),
            sa.Column("customer_name", sa.String(128), nullable=True),
            sa.Column("customer_phone", sa.String(32), nullable=True),
            sa.Column("checkin_status", sa.String(32), nullable=True),
            sa.Column("bind_status", sa.String(32), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("start_location", sa.String(500), nullable=True),
            sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("end_location", sa.String(500), nullable=True),
            sa.Column("face_image_url", sa.String(1000), nullable=True),
            sa.Column("audio_items", sa.JSON(), nullable=True),
            sa.Column("raw_payload", sa.JSON(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_visit_records_external_id"),
        )
    visit_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_visit_records")} if inspector.has_table("ai_phone_visit_records") else set()
    for column in ("employee_external_id", "department_external_id", "local_user_id", "customer_phone", "checkin_status", "bind_status", "started_at", "last_synced_at"):
        index_name = f"ix_ai_phone_visit_records_{column}"
        if index_name not in visit_indexes:
            op.create_index(index_name, "ai_phone_visit_records", [column])

    connection = op.get_bind()
    _seed_permissions(connection)
    _seed_default_job(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop AI phone message tables and soft-delete seeded permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})

    op.drop_table("ai_phone_visit_records")
    op.drop_table("ai_phone_wechat_call_records")
    op.drop_table("ai_phone_sms_records")
    op.drop_table("ai_phone_call_record_details")
    op.drop_table("ai_phone_call_records")
    op.drop_table("ai_phone_sync_runs")
    op.drop_table("ai_phone_sync_jobs")
    op.drop_table("ai_phone_departments")
