"""add ai phone sync run logs and handler key

Revision ID: 20260514_0044
Revises: 20260514_0043
Create Date: 2026-05-13 20:20:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260514_0044"
down_revision = "20260514_0043"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("ai-phone:message:sync-job:detail", "查看任务详情", "BUTTON", None, None, "ai-phone:message:sync-job:list", 4),
    ("ai-phone:message:sync-job:run-log:list", "查看执行日志", "BUTTON", None, None, "ai-phone:message:sync-job:list", 5),
)

TABLE_COMMENTS = {
    "ai_phone_sync_run_logs": "AI消息同步执行日志表",
}

COLUMN_COMMENTS = {
    "handler_key": "处理器键",
    "run_id": "执行记录ID",
    "stage": "执行阶段",
    "level": "日志级别",
    "message": "日志内容",
    "detail": "日志详情",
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
    """Seed AI phone message permissions."""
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


def _apply_comments(connection) -> None:
    """Apply PostgreSQL comments."""
    if connection.dialect.name != "postgresql":
        return

    def _comment_literal(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    for table_name, comment in TABLE_COMMENTS.items():
        connection.execute(sa.text(f"COMMENT ON TABLE {table_name} IS {_comment_literal(comment)}"))
    columns = connection.execute(
        sa.text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'ai_phone_sync_jobs'
            """
        )
    ).scalars()
    for column_name in columns:
        comment = COLUMN_COMMENTS.get(column_name)
        if comment:
            connection.execute(
                sa.text(f"COMMENT ON COLUMN ai_phone_sync_jobs.{column_name} IS {_comment_literal(comment)}"),
            )
    columns = connection.execute(
        sa.text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = 'ai_phone_sync_run_logs'
            """
        )
    ).scalars()
    for column_name in columns:
        comment = COLUMN_COMMENTS.get(column_name)
        if comment:
            connection.execute(
                sa.text(f"COMMENT ON COLUMN ai_phone_sync_run_logs.{column_name} IS {_comment_literal(comment)}"),
            )


def upgrade() -> None:
    """Add handler key and sync run logs."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    if inspector.has_table("ai_phone_sync_jobs"):
        job_columns = {column["name"] for column in inspector.get_columns("ai_phone_sync_jobs")}
        if "handler_key" not in job_columns:
            op.add_column("ai_phone_sync_jobs", sa.Column("handler_key", sa.String(length=64), nullable=True))
        job_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_sync_jobs")}
        if "ix_ai_phone_sync_jobs_handler_key" not in job_indexes:
            op.create_index("ix_ai_phone_sync_jobs_handler_key", "ai_phone_sync_jobs", ["handler_key"])

    if not inspector.has_table("ai_phone_sync_run_logs"):
        op.create_table(
            "ai_phone_sync_run_logs",
            sa.Column("run_id", sa.Integer(), sa.ForeignKey("ai_phone_sync_runs.id"), nullable=False),
            sa.Column("stage", sa.String(64), nullable=False),
            sa.Column("level", sa.String(16), nullable=False),
            sa.Column("message", sa.String(255), nullable=False),
            sa.Column("detail", sa.JSON(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
    run_log_indexes = {index["name"] for index in inspector.get_indexes("ai_phone_sync_run_logs")} if inspector.has_table("ai_phone_sync_run_logs") else set()
    if "ix_ai_phone_sync_run_logs_run_id" not in run_log_indexes:
        op.create_index("ix_ai_phone_sync_run_logs_run_id", "ai_phone_sync_run_logs", ["run_id"])
    if "ix_ai_phone_sync_run_logs_stage" not in run_log_indexes:
        op.create_index("ix_ai_phone_sync_run_logs_stage", "ai_phone_sync_run_logs", ["stage"])
    if "ix_ai_phone_sync_run_logs_level" not in run_log_indexes:
        op.create_index("ix_ai_phone_sync_run_logs_level", "ai_phone_sync_run_logs", ["level"])

    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Remove handler key and sync run logs."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
    op.drop_index("ix_ai_phone_sync_run_logs_level", table_name="ai_phone_sync_run_logs")
    op.drop_index("ix_ai_phone_sync_run_logs_stage", table_name="ai_phone_sync_run_logs")
    op.drop_index("ix_ai_phone_sync_run_logs_run_id", table_name="ai_phone_sync_run_logs")
    op.drop_table("ai_phone_sync_run_logs")
    op.drop_index("ix_ai_phone_sync_jobs_handler_key", table_name="ai_phone_sync_jobs")
    op.drop_column("ai_phone_sync_jobs", "handler_key")
