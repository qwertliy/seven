"""add global scheduled jobs

Revision ID: 20260520_0046
Revises: 20260520_0045a, 20260514_0044
Create Date: 2026-05-20
"""

from alembic import op
import json
import sqlalchemy as sa

revision = "20260520_0046"
down_revision = ("20260520_0045a", "20260514_0044")
branch_labels = None
depends_on = None

TABLE_COMMENT = "系统定时任务表"
RUN_TABLE_COMMENT = "系统定时任务执行记录表"
RUN_LOG_TABLE_COMMENT = "系统定时任务执行日志表"

COLUMN_COMMENTS = {
    "job_code": "任务编码",
    "job_name": "任务名称",
    "category": "任务分类",
    "handler_key": "处理器键",
    "schedule_type": "调度类型",
    "interval_minutes": "执行间隔分钟数",
    "lookback_minutes": "回看分钟数",
    "enabled": "是否启用",
    "running_status": "运行状态",
    "last_run_at": "最近执行时间",
    "next_run_at": "下次执行时间",
    "last_success_at": "最近成功时间",
    "last_error": "最近错误",
    "last_run_status": "最近执行状态",
    "last_run_summary": "最近执行摘要",
    "last_run_snapshot": "最近执行快照",
    "max_concurrency": "最大并发数",
    "batch_size": "批量数量",
    "retry_count": "重试次数",
    "timeout_seconds": "超时时间秒数",
    "settings": "扩展配置",
    "status": "记录状态",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "id": "主键ID",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

RUN_COLUMN_COMMENTS = {
    "job_id": "任务ID",
    "job_code": "任务编码",
    "job_name": "任务名称",
    "handler_key": "处理器键",
    "trigger_type": "触发方式",
    "operator_id": "触发人ID",
    "started_at": "开始时间",
    "finished_at": "结束时间",
    "status": "运行状态",
    "duration_ms": "耗时毫秒",
    "scanned_count": "扫描数量",
    "queued_count": "投递数量",
    "success_count": "成功数量",
    "failed_count": "失败数量",
    "error_message": "错误信息",
    "request_payload": "请求参数快照",
    "response_summary": "执行结果摘要",
    "response_snapshot": "执行响应快照",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "id": "主键ID",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

RUN_LOG_COLUMN_COMMENTS = {
    "run_id": "任务运行ID",
    "job_id": "任务ID",
    "stage": "执行阶段",
    "level": "日志级别",
    "message": "日志内容",
    "detail": "日志详情",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "id": "主键ID",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

PERMISSIONS = (
    ("system:scheduled-job", "定时任务管理", "MENU", "/system/scheduled-jobs", "SystemScheduledJobs", None, 7),
    ("system:scheduled-job:detail", "查看任务详情", "BUTTON", None, None, "system:scheduled-job", 1),
    ("system:scheduled-job:create", "新增定时任务", "BUTTON", None, None, "system:scheduled-job", 2),
    ("system:scheduled-job:update", "编辑定时任务", "BUTTON", None, None, "system:scheduled-job", 3),
    ("system:scheduled-job:run", "执行定时任务", "BUTTON", None, None, "system:scheduled-job", 4),
    ("system:scheduled-job:log", "查看执行日志", "BUTTON", None, None, "system:scheduled-job", 5),
)


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed scheduled job permissions and grant them to super admin."""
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


def _comment_literal(value: str) -> str:
    """Return one SQL string literal for comments."""
    return "'" + value.replace("'", "''") + "'"


def _json_param(value):
    """Convert Python JSON values to text accepted by PostgreSQL json casts."""
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name)


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {
        column["name"]
        for column in sa.inspect(connection).get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one table index exists."""
    return index_name in {
        index["name"]
        for index in sa.inspect(connection).get_indexes(table_name, schema="public")
    }


def _unique_constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint exists."""
    return constraint_name in {
        constraint["name"]
        for constraint in sa.inspect(connection).get_unique_constraints(table_name, schema="public")
    }


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create an index when it has not been created yet."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _create_scheduled_jobs_table(connection) -> None:
    """Create scheduled_jobs table and indexes."""
    op.create_table(
        "scheduled_jobs",
        sa.Column("job_code", sa.String(64), nullable=False),
        sa.Column("job_name", sa.String(128), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("handler_key", sa.String(64), nullable=False),
        sa.Column("schedule_type", sa.String(32), nullable=False, server_default="INTERVAL"),
        sa.Column("interval_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("lookback_minutes", sa.Integer(), nullable=False, server_default="35"),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("TRUE")),
        sa.Column("running_status", sa.String(32), nullable=False, server_default="IDLE"),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_run_status", sa.String(32), nullable=True),
        sa.Column("last_run_summary", sa.JSON(), nullable=True),
        sa.Column("last_run_snapshot", sa.JSON(), nullable=True),
        sa.Column("max_concurrency", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("batch_size", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="120"),
        sa.Column("settings", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("job_code", name="uq_scheduled_jobs_job_code"),
    )
    _create_scheduled_jobs_indexes(connection)


def _create_scheduled_jobs_indexes(connection) -> None:
    """Create scheduled_jobs indexes when missing."""
    _create_index_if_missing(connection, "ix_scheduled_jobs_category", "scheduled_jobs", ["category"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_handler_key", "scheduled_jobs", ["handler_key"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_enabled", "scheduled_jobs", ["enabled"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_running_status", "scheduled_jobs", ["running_status"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_next_run_at", "scheduled_jobs", ["next_run_at"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_last_run_status", "scheduled_jobs", ["last_run_status"])
    _create_index_if_missing(connection, "ix_scheduled_jobs_status", "scheduled_jobs", ["status"])


def _ensure_scheduled_jobs_table(connection) -> None:
    """Create or complete scheduled_jobs for local databases with partial schema."""
    if not _table_exists(connection, "scheduled_jobs"):
        _create_scheduled_jobs_table(connection)
        return

    if not _column_exists(connection, "scheduled_jobs", "last_run_snapshot"):
        op.add_column("scheduled_jobs", sa.Column("last_run_snapshot", sa.JSON(), nullable=True))
        connection.execute(sa.text("UPDATE scheduled_jobs SET last_run_snapshot = '{}'::json WHERE last_run_snapshot IS NULL"))
    if not _unique_constraint_exists(connection, "scheduled_jobs", "uq_scheduled_jobs_job_code"):
        op.create_unique_constraint("uq_scheduled_jobs_job_code", "scheduled_jobs", ["job_code"])
    _create_scheduled_jobs_indexes(connection)


def _apply_comments(connection) -> None:
    """Apply PostgreSQL comments."""
    if connection.dialect.name != "postgresql":
        return
    if _table_exists(connection, "scheduled_jobs"):
        connection.execute(sa.text(f"COMMENT ON TABLE scheduled_jobs IS {_comment_literal(TABLE_COMMENT)}"))
        for column_name, comment in COLUMN_COMMENTS.items():
            if _column_exists(connection, "scheduled_jobs", column_name):
                connection.execute(sa.text(f"COMMENT ON COLUMN scheduled_jobs.{column_name} IS {_comment_literal(comment)}"))
    if _table_exists(connection, "scheduled_job_runs"):
        connection.execute(sa.text(f"COMMENT ON TABLE scheduled_job_runs IS {_comment_literal(RUN_TABLE_COMMENT)}"))
        for column_name, comment in RUN_COLUMN_COMMENTS.items():
            if _column_exists(connection, "scheduled_job_runs", column_name):
                connection.execute(sa.text(f"COMMENT ON COLUMN scheduled_job_runs.{column_name} IS {_comment_literal(comment)}"))
    if _table_exists(connection, "scheduled_job_run_logs"):
        connection.execute(sa.text(f"COMMENT ON TABLE scheduled_job_run_logs IS {_comment_literal(RUN_LOG_TABLE_COMMENT)}"))
        for column_name, comment in RUN_LOG_COLUMN_COMMENTS.items():
            if _column_exists(connection, "scheduled_job_run_logs", column_name):
                connection.execute(sa.text(f"COMMENT ON COLUMN scheduled_job_run_logs.{column_name} IS {_comment_literal(comment)}"))


def _migrate_ai_phone_jobs(connection) -> None:
    """Move legacy AI sync jobs into global scheduled jobs."""
    if not _table_exists(connection, "ai_phone_sync_jobs"):
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO scheduled_jobs (
                job_code, job_name, category, handler_key, schedule_type,
                interval_minutes, lookback_minutes, enabled, running_status,
                last_run_at, next_run_at, last_success_at, last_error,
                last_run_status, last_run_summary, last_run_snapshot,
                max_concurrency, batch_size, retry_count, timeout_seconds,
                settings, status, created_by, updated_by, remark, created_at, updated_at
            )
            SELECT
                job_code,
                job_name,
                'AI_PHONE',
                COALESCE(NULLIF(handler_key, ''), 'ai_phone_message_sync'),
                'INTERVAL',
                interval_minutes,
                lookback_minutes,
                enabled,
                'IDLE',
                last_run_at,
                next_run_at,
                last_success_at,
                last_error,
                CASE WHEN last_error IS NULL THEN NULL ELSE 'FAILED' END,
                '{}'::json,
                '{}'::json,
                1,
                20,
                3,
                120,
                (COALESCE(settings, '{}'::json)::jsonb || jsonb_build_object('syncType', sync_type))::json,
                status,
                created_by,
                updated_by,
                remark,
                created_at,
                updated_at
            FROM ai_phone_sync_jobs
            ON CONFLICT (job_code) DO NOTHING
            """
        )
    )


def _create_run_tables() -> None:
    """Create scheduled job run tables."""
    connection = op.get_bind()
    if not _table_exists(connection, "scheduled_job_runs"):
        op.create_table(
            "scheduled_job_runs",
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("scheduled_jobs.id"), nullable=False),
            sa.Column("job_code", sa.String(64), nullable=False),
            sa.Column("job_name", sa.String(128), nullable=False),
            sa.Column("handler_key", sa.String(64), nullable=False),
            sa.Column("trigger_type", sa.String(32), nullable=False, server_default="AUTO"),
            sa.Column("operator_id", sa.Integer(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(32), nullable=False, server_default="RUNNING"),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("scanned_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("queued_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("request_payload", sa.JSON(), nullable=True),
            sa.Column("response_summary", sa.JSON(), nullable=True),
            sa.Column("response_snapshot", sa.JSON(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    _ensure_audit_columns(connection, "scheduled_job_runs")
    _create_index_if_missing(connection, "ix_scheduled_job_runs_job_id", "scheduled_job_runs", ["job_id"])
    _create_index_if_missing(connection, "ix_scheduled_job_runs_job_code", "scheduled_job_runs", ["job_code"])
    _create_index_if_missing(connection, "ix_scheduled_job_runs_handler_key", "scheduled_job_runs", ["handler_key"])
    _create_index_if_missing(connection, "ix_scheduled_job_runs_status", "scheduled_job_runs", ["status"])
    _create_index_if_missing(connection, "ix_scheduled_job_runs_started_at", "scheduled_job_runs", ["started_at"])
    _create_index_if_missing(connection, "ix_scheduled_job_runs_finished_at", "scheduled_job_runs", ["finished_at"])

    if not _table_exists(connection, "scheduled_job_run_logs"):
        op.create_table(
            "scheduled_job_run_logs",
            sa.Column("run_id", sa.Integer(), sa.ForeignKey("scheduled_job_runs.id"), nullable=False),
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("scheduled_jobs.id"), nullable=False),
            sa.Column("stage", sa.String(64), nullable=False),
            sa.Column("level", sa.String(16), nullable=False),
            sa.Column("message", sa.String(500), nullable=False),
            sa.Column("detail", sa.JSON(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    _ensure_audit_columns(connection, "scheduled_job_run_logs")
    _create_index_if_missing(connection, "ix_scheduled_job_run_logs_run_id", "scheduled_job_run_logs", ["run_id"])
    _create_index_if_missing(connection, "ix_scheduled_job_run_logs_job_id", "scheduled_job_run_logs", ["job_id"])
    _create_index_if_missing(connection, "ix_scheduled_job_run_logs_stage", "scheduled_job_run_logs", ["stage"])
    _create_index_if_missing(connection, "ix_scheduled_job_run_logs_level", "scheduled_job_run_logs", ["level"])


def _ensure_audit_columns(connection, table_name: str) -> None:
    """Ensure optional audit columns exist on partial local tables."""
    if not _column_exists(connection, table_name, "created_by"):
        op.add_column(table_name, sa.Column("created_by", sa.Integer(), nullable=True))
    if not _column_exists(connection, table_name, "updated_by"):
        op.add_column(table_name, sa.Column("updated_by", sa.Integer(), nullable=True))
    if not _column_exists(connection, table_name, "remark"):
        op.add_column(table_name, sa.Column("remark", sa.Text(), nullable=True))


def _migrate_ai_phone_runs(connection) -> None:
    """Move legacy AI sync run records into global scheduled job runs."""
    if not _table_exists(connection, "ai_phone_sync_runs"):
        return
    if _table_exists(connection, "scheduled_job_runs"):
        existing_runs = connection.execute(sa.text("SELECT COUNT(*) FROM scheduled_job_runs")).scalar_one()
        if existing_runs:
            return
    run_map = connection.info.setdefault("scheduled_job_run_map", {})
    legacy_runs = connection.execute(
        sa.text(
            """
            SELECT id, job_id, sync_type, window_start, window_end, started_at, finished_at, status,
                   fetched_count, created_count, updated_count, failed_count, error_message,
                   request_payload, response_summary, created_at, updated_at
            FROM ai_phone_sync_runs
            ORDER BY id ASC
            """
        )
    ).mappings().all()
    for row in legacy_runs:
        scheduled_job = None
        if row["job_id"] is not None:
            scheduled_job = connection.execute(
                sa.text("SELECT id, job_code, job_name, handler_key FROM scheduled_jobs WHERE id = :id"),
                {"id": row["job_id"]},
            ).mappings().first()
        if scheduled_job is None:
            scheduled_job = connection.execute(
                sa.text(
                    """
                    SELECT id, job_code, job_name, handler_key
                    FROM scheduled_jobs
                    WHERE category = 'AI_PHONE'
                    ORDER BY id ASC
                    LIMIT 1
                    """
                )
            ).mappings().first()
        if scheduled_job is None:
            continue
        result = connection.execute(
            sa.text(
                """
                INSERT INTO scheduled_job_runs (
                    job_id, job_code, job_name, handler_key, trigger_type, operator_id,
                    started_at, finished_at, status, duration_ms, scanned_count, queued_count,
                    success_count, failed_count, error_message, request_payload, response_summary,
                    response_snapshot, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :job_id, :job_code, :job_name, :handler_key, :trigger_type, NULL,
                    :started_at, :finished_at, :status, :duration_ms, :scanned_count, :queued_count,
                    :success_count, :failed_count, :error_message, CAST(:request_payload AS json), CAST(:response_summary AS json),
                    CAST(:response_snapshot AS json), 1, 1, NULL, :created_at, :updated_at
                )
                RETURNING id
                """
            ),
            {
                "job_id": scheduled_job["id"],
                "job_code": scheduled_job["job_code"] if scheduled_job else "legacy-ai-phone-sync",
                "job_name": scheduled_job["job_name"] if scheduled_job else "AI消息同步",
                "handler_key": scheduled_job["handler_key"] if scheduled_job else "ai_phone_message_sync",
                "trigger_type": "AUTO",
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
                "status": row["status"],
                "duration_ms": None,
                "scanned_count": row["fetched_count"] or 0,
                "queued_count": row["created_count"] or 0,
                "success_count": (row["created_count"] or 0) + (row["updated_count"] or 0),
                "failed_count": row["failed_count"] or 0,
                "error_message": row["error_message"],
                "request_payload": _json_param(row["request_payload"]),
                "response_summary": _json_param(row["response_summary"]),
                "response_snapshot": _json_param(row["response_summary"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            },
        ).scalar_one()
        duration_ms = None
        if row["started_at"] is not None:
            finished_at = row["finished_at"] or row["started_at"]
            duration_ms = max(0, int((finished_at - row["started_at"]).total_seconds() * 1000))
        if duration_ms is not None:
            connection.execute(
                sa.text("UPDATE scheduled_job_runs SET duration_ms = :duration_ms WHERE id = :id"),
                {"id": result, "duration_ms": duration_ms},
            )
        run_map[int(row["id"])] = {"new_run_id": int(result), "job_id": int(scheduled_job["id"])}


def _migrate_ai_phone_run_logs(connection) -> None:
    """Move legacy AI sync run logs into global scheduled job run logs."""
    if not _table_exists(connection, "ai_phone_sync_run_logs"):
        return
    if _table_exists(connection, "scheduled_job_run_logs"):
        existing_logs = connection.execute(sa.text("SELECT COUNT(*) FROM scheduled_job_run_logs")).scalar_one()
        if existing_logs:
            return
    run_map = connection.info.get("scheduled_job_run_map", {})
    legacy_logs = connection.execute(
        sa.text(
            """
            SELECT id, run_id, stage, level, message, detail, created_at, updated_at
            FROM ai_phone_sync_run_logs
            ORDER BY id ASC
            """
        )
    ).mappings().all()
    for row in legacy_logs:
        mapping = run_map.get(int(row["run_id"]))
        if mapping is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO scheduled_job_run_logs (
                    run_id, job_id, stage, level, message, detail, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :run_id, :job_id, :stage, :level, :message, CAST(:detail AS json), 1, 1, NULL, :created_at, :updated_at
                )
                """
            ),
            {
                "run_id": mapping["new_run_id"],
                "job_id": mapping["job_id"],
                "stage": row["stage"] or "LEGACY",
                "level": row["level"] or "INFO",
                "message": row["message"] or "",
                "detail": _json_param(row["detail"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            },
        )


def _seed_default_jobs(connection) -> None:
    """Seed default global scheduled jobs."""
    jobs = [
        (
            "AI_PHONE_MESSAGE_SYNC_DEFAULT",
            "AI消息增量同步",
            "AI_PHONE",
            "ai_phone_message_sync",
            30,
            35,
            True,
            {"syncType": "CALL", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200, "detailSyncEnabled": True, "detailConcurrency": 5, "detailLimit": 200},
        ),
        ("ai_phone_message_sync", "AI手机通话一致性补全", "AI_PHONE", "ai_phone_message_sync", 1440, 2880, True, {"syncType": "VERIFY", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500, "detailSyncEnabled": True, "detailConcurrency": 5, "detailLimit": 5000}),
        ("AI_PHONE_SMS_INCREMENTAL", "AI手机短信增量同步", "AI_PHONE", "ai_phone_message_sync", 30, 35, True, {"syncType": "SMS", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
        ("AI_PHONE_SMS_CONSISTENCY_DAILY", "AI手机短信全量补全", "AI_PHONE", "ai_phone_message_sync", 1440, 2880, True, {"syncType": "SMS", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
        ("AI_PHONE_WECHAT_CALL_INCREMENTAL", "AI微信语音增量同步", "AI_PHONE", "ai_phone_message_sync", 30, 35, True, {"syncType": "WECHAT_CALL", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
        ("AI_PHONE_WECHAT_CALL_CONSISTENCY_DAILY", "AI微信语音全量补全", "AI_PHONE", "ai_phone_message_sync", 1440, 2880, True, {"syncType": "WECHAT_CALL", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
        ("AI_PHONE_VISIT_INCREMENTAL", "AI面谈拜访增量同步", "AI_PHONE", "ai_phone_message_sync", 30, 35, True, {"syncType": "VISIT", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200}),
        ("AI_PHONE_VISIT_CONSISTENCY_DAILY", "AI面谈拜访全量补全", "AI_PHONE", "ai_phone_message_sync", 1440, 2880, True, {"syncType": "VISIT", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500}),
        ("fire_operator_audit_status_sync", "鉴定站报名审核同步", "EDUCATION", "fire_operator_station_sync", 1440, 43200, False, {"workType": "FIRE_OPERATOR", "syncTaskTypes": ["SUBMITTED_ONLY"], "defaultStationPassword": "Gg123456*", "workerIntervalSeconds": 5, "saveFullSnapshot": True}),
        ("fire_operator_exam_time_sync", "鉴定站考试时间同步", "EDUCATION", "fire_operator_station_sync", 1440, 43200, False, {"workType": "FIRE_OPERATOR", "syncTaskTypes": ["EXAM_TIME_SELECTED"], "defaultStationPassword": "Gg123456*", "workerIntervalSeconds": 5, "saveFullSnapshot": True}),
        ("fire_operator_admission_ticket_sync", "鉴定站准考证同步", "EDUCATION", "fire_operator_station_sync", 1440, 43200, False, {"workType": "FIRE_OPERATOR", "syncTaskTypes": ["ADMISSION_TICKET"], "defaultStationPassword": "Gg123456*", "workerIntervalSeconds": 5, "saveFullSnapshot": True}),
        ("fire_operator_score_sync", "鉴定站成绩同步", "EDUCATION", "fire_operator_station_sync", 1440, 43200, False, {"workType": "FIRE_OPERATOR", "syncTaskTypes": ["SCORE_DUE"], "examResultDelayDays": 1, "onlyMissingResult": True, "defaultStationPassword": "Gg123456*", "workerIntervalSeconds": 5, "saveFullSnapshot": True}),
    ]
    for job_code, job_name, category, handler_key, interval_minutes, lookback_minutes, enabled, settings in jobs:
        max_concurrency = 5 if handler_key == "fire_operator_station_sync" else 1
        connection.execute(
            sa.text(
                """
                INSERT INTO scheduled_jobs (
                    job_code, job_name, category, handler_key, schedule_type,
                    interval_minutes, lookback_minutes, enabled, running_status,
                    last_run_summary, last_run_snapshot, max_concurrency,
                    batch_size, retry_count, timeout_seconds, settings, status,
                    created_by, updated_by
                )
                VALUES (
                    :job_code, :job_name, :category, :handler_key, 'INTERVAL',
                    :interval_minutes, :lookback_minutes, :enabled, 'IDLE',
                    '{}'::json, '{}'::json, :max_concurrency, 20, 3, 120, CAST(:settings AS json), 'ACTIVE',
                    1, 1
                )
                ON CONFLICT (job_code) DO NOTHING
                """
            ),
            {
                "job_code": job_code,
                "job_name": job_name,
                "category": category,
                "handler_key": handler_key,
                "interval_minutes": interval_minutes,
                "lookback_minutes": lookback_minutes,
                "enabled": enabled,
                "max_concurrency": max_concurrency,
                "settings": json.dumps(settings, ensure_ascii=False),
            },
        )


def _drop_legacy_ai_sync_tables() -> None:
    """Drop legacy AI sync job/run tables."""
    connection = op.get_bind()
    if _table_exists(connection, "ai_phone_sync_run_logs"):
        op.drop_table("ai_phone_sync_run_logs")
    if _table_exists(connection, "ai_phone_sync_runs"):
        op.drop_table("ai_phone_sync_runs")
    if _table_exists(connection, "ai_phone_sync_jobs"):
        op.drop_table("ai_phone_sync_jobs")


def upgrade() -> None:
    """Create global scheduled jobs, migrate legacy AI jobs, and drop legacy tables."""
    connection = op.get_bind()
    _ensure_scheduled_jobs_table(connection)
    _migrate_ai_phone_jobs(connection)
    _create_run_tables()
    _migrate_ai_phone_runs(connection)
    _migrate_ai_phone_run_logs(connection)
    _seed_default_jobs(connection)
    _seed_permissions(connection)
    _apply_comments(connection)
    _drop_legacy_ai_sync_tables()


def downgrade() -> None:
    """Drop global scheduled jobs."""
    op.drop_index("ix_scheduled_job_run_logs_level", table_name="scheduled_job_run_logs")
    op.drop_index("ix_scheduled_job_run_logs_stage", table_name="scheduled_job_run_logs")
    op.drop_index("ix_scheduled_job_run_logs_job_id", table_name="scheduled_job_run_logs")
    op.drop_index("ix_scheduled_job_run_logs_run_id", table_name="scheduled_job_run_logs")
    op.drop_table("scheduled_job_run_logs")
    op.drop_index("ix_scheduled_job_runs_finished_at", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_started_at", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_status", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_handler_key", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_job_code", table_name="scheduled_job_runs")
    op.drop_index("ix_scheduled_job_runs_job_id", table_name="scheduled_job_runs")
    op.drop_table("scheduled_job_runs")
    op.drop_index("ix_scheduled_jobs_status", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_last_run_status", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_next_run_at", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_running_status", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_enabled", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_handler_key", table_name="scheduled_jobs")
    op.drop_index("ix_scheduled_jobs_category", table_name="scheduled_jobs")
    op.drop_table("scheduled_jobs")
