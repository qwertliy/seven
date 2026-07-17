"""add student todo tasks

Revision ID: a6f1c2d9e8b0
Revises: 83558ac778e0
Create Date: 2026-07-17 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "a6f1c2d9e8b0"
down_revision = "83558ac778e0"
branch_labels = None
depends_on = None


TASK_TABLE = "student_todo_tasks"
EVENT_TABLE = "student_todo_events"
DELIVERY_TABLE = "student_todo_delivery_logs"

TABLE_COMMENTS = {
    TASK_TABLE: "学员待办任务表",
    EVENT_TABLE: "学员待办事件记录表",
    DELIVERY_TABLE: "学员待办投递日志表",
}

TASK_COLUMN_COMMENTS = {
    "id": "主键ID",
    "task_no": "待办编号",
    "student_id": "学员ID",
    "order_id": "订单ID",
    "task_type": "待办类型",
    "title": "待办标题",
    "content": "待办内容",
    "status": "待办状态",
    "priority": "优先级",
    "due_at": "截止时间",
    "source_module": "来源模块",
    "source_biz_type": "来源业务类型",
    "source_biz_id": "来源业务ID",
    "action_type": "办理动作类型",
    "action_url": "办理跳转地址",
    "payload": "扩展数据",
    "read_at": "查看时间",
    "submitted_at": "提交时间",
    "completed_at": "完成时间",
    "canceled_at": "取消时间",
    "expired_at": "逾期时间",
    "cancel_reason": "取消原因",
    "last_urged_at": "最近催办时间",
    "urge_count": "催办次数",
    "is_deleted": "是否删除",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "remark": "备注",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

EVENT_COLUMN_COMMENTS = {
    "id": "主键ID",
    "task_id": "待办任务ID",
    "event_type": "事件类型",
    "from_status": "变更前状态",
    "to_status": "变更后状态",
    "actor_type": "操作人类型",
    "actor_id": "操作人ID",
    "actor_name": "操作人名称",
    "content": "事件内容",
    "payload": "扩展数据",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

DELIVERY_COLUMN_COMMENTS = {
    "id": "主键ID",
    "task_id": "待办任务ID",
    "channel": "投递渠道",
    "send_status": "发送状态",
    "receiver_student_id": "接收学员ID",
    "external_receiver": "外部接收人",
    "payload": "请求报文",
    "response": "响应报文",
    "error_message": "错误信息",
    "sent_at": "发送时间",
    "retry_count": "重试次数",
    "created_at": "创建时间",
    "updated_at": "更新时间",
}

INDEXES = {
    TASK_TABLE: {
        "ix_student_todo_tasks_student_id": ["student_id"],
        "ix_student_todo_tasks_order_id": ["order_id"],
        "ix_student_todo_tasks_task_type": ["task_type"],
        "ix_student_todo_tasks_status": ["status"],
        "ix_student_todo_tasks_priority": ["priority"],
        "ix_student_todo_tasks_due_at": ["due_at"],
        "ix_student_todo_tasks_source_biz_type": ["source_biz_type"],
        "ix_student_todo_tasks_source_biz_id": ["source_biz_id"],
        "ix_student_todo_tasks_student_status_created": ["student_id", "status", "created_at"],
        "ix_student_todo_tasks_order_status_type": ["order_id", "status", "task_type"],
        "ix_student_todo_tasks_source_type_id_type": ["source_biz_type", "source_biz_id", "task_type"],
        "ix_student_todo_tasks_status_due": ["status", "due_at"],
    },
    EVENT_TABLE: {
        "ix_student_todo_events_task_id": ["task_id"],
        "ix_student_todo_events_event_type": ["event_type"],
        "ix_student_todo_events_actor_type": ["actor_type"],
        "ix_student_todo_events_actor_id": ["actor_id"],
    },
    DELIVERY_TABLE: {
        "ix_student_todo_delivery_logs_task_id": ["task_id"],
        "ix_student_todo_delivery_logs_channel": ["channel"],
        "ix_student_todo_delivery_logs_send_status": ["send_status"],
        "ix_student_todo_delivery_logs_receiver_student_id": ["receiver_student_id"],
    },
}

PERMISSIONS = [
    ("education:student-todo:menu", "学员待办", "MENU", "/education/student-todos", "StudentTodoTask", "education:student:group", 5),
    ("education:student-todo:view", "查看学员待办", "BUTTON", None, None, "education:student-todo:menu", 1),
    ("education:student-todo:create", "创建学员待办", "BUTTON", None, None, "education:student-todo:menu", 2),
    ("education:student-todo:urge", "催办学员待办", "BUTTON", None, None, "education:student-todo:menu", 3),
    ("education:student-todo:cancel", "取消学员待办", "BUTTON", None, None, "education:student-todo:menu", 4),
    ("education:student-todo:reopen", "重开学员待办", "BUTTON", None, None, "education:student-todo:menu", 5),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether a table exists."""
    return sa.inspect(connection).has_table(table_name)


def _index_names(connection, table_name: str) -> set[str]:
    """Return existing index names for a table."""
    if not _table_exists(connection, table_name):
        return set()
    return {item["name"] for item in sa.inspect(connection).get_indexes(table_name)}


def _constraint_names(connection, table_name: str) -> set[str]:
    """Return existing unique constraint names for a table."""
    if not _table_exists(connection, table_name):
        return set()
    return {item["name"] for item in sa.inspect(connection).get_unique_constraints(table_name)}


def _quote_comment(value: str) -> str:
    """Return a safely quoted SQL string literal for comments."""
    return "'" + value.replace("'", "''") + "'"


def _ensure_comments(connection, table_name: str, column_comments: dict[str, str]) -> None:
    """Ensure PostgreSQL table and column comments."""
    if connection.dialect.name != "postgresql" or not _table_exists(connection, table_name):
        return
    connection.execute(sa.text(f"COMMENT ON TABLE {table_name} IS {_quote_comment(TABLE_COMMENTS[table_name])}"))
    for column_name, comment in column_comments.items():
        connection.execute(sa.text(f"COMMENT ON COLUMN {table_name}.{column_name} IS {_quote_comment(comment)}"))


def _create_indexes(connection, table_name: str) -> None:
    """Create missing indexes for a table."""
    existing = _index_names(connection, table_name)
    for index_name, columns in INDEXES[table_name].items():
        if index_name not in existing:
            op.create_index(index_name, table_name, columns)


def _create_student_todo_tasks(connection) -> None:
    """Create learner todo task table idempotently."""
    if not _table_exists(connection, TASK_TABLE):
        op.create_table(
            TASK_TABLE,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("task_no", sa.String(length=64), nullable=False, comment="待办编号"),
            sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
            sa.Column("order_id", sa.Integer(), nullable=True, comment="订单ID"),
            sa.Column("task_type", sa.String(length=64), nullable=False, comment="待办类型"),
            sa.Column("title", sa.String(length=255), nullable=False, comment="待办标题"),
            sa.Column("content", sa.Text(), nullable=False, comment="待办内容"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING", comment="待办状态"),
            sa.Column("priority", sa.String(length=32), nullable=False, server_default="NORMAL", comment="优先级"),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=True, comment="截止时间"),
            sa.Column("source_module", sa.String(length=64), nullable=True, comment="来源模块"),
            sa.Column("source_biz_type", sa.String(length=64), nullable=True, comment="来源业务类型"),
            sa.Column("source_biz_id", sa.Integer(), nullable=True, comment="来源业务ID"),
            sa.Column("action_type", sa.String(length=64), nullable=True, comment="办理动作类型"),
            sa.Column("action_url", sa.String(length=500), nullable=True, comment="办理跳转地址"),
            sa.Column("payload", sa.JSON(), nullable=True, comment="扩展数据"),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True, comment="查看时间"),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True, comment="提交时间"),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True, comment="完成时间"),
            sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True, comment="取消时间"),
            sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True, comment="逾期时间"),
            sa.Column("cancel_reason", sa.Text(), nullable=True, comment="取消原因"),
            sa.Column("last_urged_at", sa.DateTime(timezone=True), nullable=True, comment="最近催办时间"),
            sa.Column("urge_count", sa.Integer(), nullable=False, server_default="0", comment="催办次数"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.UniqueConstraint("task_no", name="uq_student_todo_tasks_task_no"),
            comment=TABLE_COMMENTS[TASK_TABLE],
        )
    elif "uq_student_todo_tasks_task_no" not in _constraint_names(connection, TASK_TABLE):
        op.create_unique_constraint("uq_student_todo_tasks_task_no", TASK_TABLE, ["task_no"])
    _create_indexes(connection, TASK_TABLE)
    _ensure_comments(connection, TASK_TABLE, TASK_COLUMN_COMMENTS)


def _create_student_todo_events(connection) -> None:
    """Create learner todo event table idempotently."""
    if not _table_exists(connection, EVENT_TABLE):
        op.create_table(
            EVENT_TABLE,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("task_id", sa.Integer(), nullable=False, comment="待办任务ID"),
            sa.Column("event_type", sa.String(length=64), nullable=False, comment="事件类型"),
            sa.Column("from_status", sa.String(length=32), nullable=True, comment="变更前状态"),
            sa.Column("to_status", sa.String(length=32), nullable=True, comment="变更后状态"),
            sa.Column("actor_type", sa.String(length=32), nullable=False, comment="操作人类型"),
            sa.Column("actor_id", sa.Integer(), nullable=True, comment="操作人ID"),
            sa.Column("actor_name", sa.String(length=128), nullable=True, comment="操作人名称"),
            sa.Column("content", sa.Text(), nullable=False, comment="事件内容"),
            sa.Column("payload", sa.JSON(), nullable=True, comment="扩展数据"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
            sa.ForeignKeyConstraint(["task_id"], ["student_todo_tasks.id"]),
            comment=TABLE_COMMENTS[EVENT_TABLE],
        )
    _create_indexes(connection, EVENT_TABLE)
    _ensure_comments(connection, EVENT_TABLE, EVENT_COLUMN_COMMENTS)


def _create_student_todo_delivery_logs(connection) -> None:
    """Create learner todo delivery log table idempotently."""
    if not _table_exists(connection, DELIVERY_TABLE):
        op.create_table(
            DELIVERY_TABLE,
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("task_id", sa.Integer(), nullable=False, comment="待办任务ID"),
            sa.Column("channel", sa.String(length=32), nullable=False, comment="投递渠道"),
            sa.Column("send_status", sa.String(length=32), nullable=False, comment="发送状态"),
            sa.Column("receiver_student_id", sa.Integer(), nullable=False, comment="接收学员ID"),
            sa.Column("external_receiver", sa.String(length=255), nullable=True, comment="外部接收人"),
            sa.Column("payload", sa.JSON(), nullable=True, comment="请求报文"),
            sa.Column("response", sa.JSON(), nullable=True, comment="响应报文"),
            sa.Column("error_message", sa.Text(), nullable=True, comment="错误信息"),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True, comment="发送时间"),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0", comment="重试次数"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()"), comment="更新时间"),
            sa.ForeignKeyConstraint(["task_id"], ["student_todo_tasks.id"]),
            sa.ForeignKeyConstraint(["receiver_student_id"], ["students.id"]),
            comment=TABLE_COMMENTS[DELIVERY_TABLE],
        )
    _create_indexes(connection, DELIVERY_TABLE)
    _ensure_comments(connection, DELIVERY_TABLE, DELIVERY_COLUMN_COMMENTS)


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar()


def _upsert_permission(connection, code: str, name: str, permission_type: str, path: str | None, route_name: str | None, parent_code: str | None, sort: int) -> int | None:
    """Create or update one permission row idempotently."""
    parent_id = _permission_id(connection, parent_code) if parent_code else None
    if parent_code and parent_id is None:
        return None
    permission_id = _permission_id(connection, code)
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, route_name, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :permission_type, :code, :name, :path, :route_name, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {
                "parent_id": parent_id,
                "permission_type": permission_type,
                "code": code,
                "name": name,
                "path": path,
                "route_name": route_name,
                "sort": sort,
            },
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = :permission_type,
                    name = :name,
                    path = :path,
                    route_name = :route_name,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {
                "parent_id": parent_id,
                "permission_type": permission_type,
                "name": name,
                "path": path,
                "route_name": route_name,
                "sort": sort,
                "permission_id": permission_id,
            },
        )
    return permission_id


def _grant_roles_from_parent(connection, permission_id: int | None, parent_code: str | None) -> None:
    """Grant a new permission to roles that already own its parent permission."""
    if permission_id is None or parent_code is None:
        return
    parent_id = _permission_id(connection, parent_code)
    if parent_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"parent_id": parent_id, "permission_id": permission_id},
    )


def _seed_permissions(connection) -> None:
    """Seed learner todo permissions idempotently."""
    created: list[tuple[int | None, str | None]] = []
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        permission_id = _upsert_permission(connection, code, name, permission_type, path, route_name, parent_code, sort)
        created.append((permission_id, parent_code))
    for permission_id, parent_code in created:
        _grant_roles_from_parent(connection, permission_id, parent_code)


def upgrade() -> None:
    """Create learner todo tables and permissions."""
    connection = op.get_bind()
    _create_student_todo_tasks(connection)
    _create_student_todo_events(connection)
    _create_student_todo_delivery_logs(connection)
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop learner todo tables and disable permissions."""
    connection = op.get_bind()
    for code, _name, _type, _path, _route_name, _parent_code, _sort in reversed(PERMISSIONS):
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, status = 'INACTIVE', updated_by = 1 WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
    for table_name in (DELIVERY_TABLE, EVENT_TABLE, TASK_TABLE):
        if _table_exists(connection, table_name):
            op.drop_table(table_name)

