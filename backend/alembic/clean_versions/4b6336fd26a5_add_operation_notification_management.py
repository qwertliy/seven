"""add operation notification management

Revision ID: 4b6336fd26a5
Revises: f90844b673e6
Create Date: 2026-07-15 10:46:01.601672
"""
from alembic import op
import sqlalchemy as sa



revision = '4b6336fd26a5'
down_revision = 'f90844b673e6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the operation notification table and align its permission tree."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    table_exists = "operation_notifications" in inspector.get_table_names()
    if not table_exists:
        op.create_table(
            "operation_notifications",
            sa.Column("notice_no", sa.String(length=64), nullable=False, comment="消息编号"),
            sa.Column("title", sa.String(length=255), nullable=False, comment="消息标题"),
            sa.Column("message_type", sa.String(length=32), nullable=False, comment="消息类型"),
            sa.Column("content", sa.Text(), nullable=False, comment="消息内容"),
            sa.Column("target_type", sa.String(length=32), nullable=False, comment="发送对象类型"),
            sa.Column("target_user_ids", sa.JSON(), nullable=True, comment="指定接收用户ID列表"),
            sa.Column("target_summary", sa.String(length=255), nullable=False, comment="发送对象摘要"),
            sa.Column("recipient_count", sa.Integer(), server_default=sa.text("0"), nullable=False, comment="应发送人数"),
            sa.Column("status", sa.String(length=32), server_default=sa.text("'DRAFT'"), nullable=False, comment="发送状态"),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True, comment="发送时间"),
            sa.Column("sender_id", sa.Integer(), nullable=True, comment="发送人ID"),
            sa.Column("link_url", sa.String(length=500), nullable=True, comment="跳转链接"),
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False, comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("notice_no", name="uq_operation_notifications_notice_no"),
            comment="运营消息通知任务表",
        )
    else:
        existing_columns = {item["name"] for item in inspector.get_columns("operation_notifications")}
        column_definitions = (
            sa.Column("notice_no", sa.String(length=64), nullable=False, comment="消息编号"),
            sa.Column("title", sa.String(length=255), nullable=False, comment="消息标题"),
            sa.Column("message_type", sa.String(length=32), nullable=False, comment="消息类型"),
            sa.Column("content", sa.Text(), nullable=False, comment="消息内容"),
            sa.Column("target_type", sa.String(length=32), nullable=False, comment="发送对象类型"),
            sa.Column("target_user_ids", sa.JSON(), nullable=True, comment="指定接收用户ID列表"),
            sa.Column("target_summary", sa.String(length=255), nullable=False, comment="发送对象摘要"),
            sa.Column("recipient_count", sa.Integer(), server_default=sa.text("0"), nullable=False, comment="应发送人数"),
            sa.Column("status", sa.String(length=32), server_default=sa.text("'DRAFT'"), nullable=False, comment="发送状态"),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True, comment="发送时间"),
            sa.Column("sender_id", sa.Integer(), nullable=True, comment="发送人ID"),
            sa.Column("link_url", sa.String(length=500), nullable=True, comment="跳转链接"),
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False, comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
        )
        for column in column_definitions:
            if column.name not in existing_columns:
                op.add_column("operation_notifications", column)
        if connection.dialect.name == "postgresql":
            op.execute(sa.text("COMMENT ON TABLE operation_notifications IS '运营消息通知任务表'"))

    inspector = sa.inspect(connection)
    unique_constraints = {
        item["name"] for item in inspector.get_unique_constraints("operation_notifications")
    }
    if "uq_operation_notifications_notice_no" not in unique_constraints:
        op.create_unique_constraint(
            "uq_operation_notifications_notice_no",
            "operation_notifications",
            ["notice_no"],
        )

    inspector = sa.inspect(connection)
    existing_indexes = {item["name"] for item in inspector.get_indexes("operation_notifications")}
    for index_name, columns in (
        ("ix_operation_notifications_message_type", ["message_type"]),
        ("ix_operation_notifications_status", ["status"]),
        ("ix_operation_notifications_sent_at", ["sent_at"]),
        ("ix_operation_notifications_sender_id", ["sender_id"]),
    ):
        if index_name not in existing_indexes:
            op.create_index(index_name, "operation_notifications", columns, unique=False)

    permission_rows = (
        ("operation:management:menu", "运营管理", "MENU", None, None, None, 70),
        (
            "operation:notification:menu",
            "消息通知",
            "MENU",
            "/operation/notifications",
            "OperationNotifications",
            "operation:management:menu",
            30,
        ),
        ("operation:notification:view", "查看消息通知", "VIEW", None, None, "operation:notification:menu", 0),
        ("operation:notification:create", "新建消息通知", "BUTTON", None, None, "operation:notification:menu", 1),
        ("operation:notification:update", "编辑消息通知", "BUTTON", None, None, "operation:notification:menu", 2),
        ("operation:notification:send", "发送消息通知", "BUTTON", None, None, "operation:notification:menu", 3),
    )
    permission_ids: dict[str, int] = {}
    for code, name, permission_type, path, route_name, parent_code, sort in permission_rows:
        parent_id = permission_ids.get(parent_code) if parent_code else None
        existing_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code"),
            {"code": code},
        ).scalar()
        values = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            existing_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    ) VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', false, 1, 1
                    ) RETURNING id
                    """
                ),
                values,
            ).scalar_one()
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id, type = :type, name = :name,
                        path = :path, route_name = :route_name, sort = :sort,
                        status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE code = :code
                    """
                ),
                values,
            )
        permission_ids[code] = int(existing_id)

    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = false")
    ).scalar()
    if super_admin_role_id is not None:
        for permission_id in permission_ids.values():
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    SELECT :role_id, :permission_id, 1
                    WHERE NOT EXISTS (
                        SELECT 1 FROM unified_role_permissions
                        WHERE role_id = :role_id AND permission_id = :permission_id
                    )
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def downgrade() -> None:
    """Remove operation notification permissions and the management table."""
    connection = op.get_bind()
    codes = (
        "operation:notification:send",
        "operation:notification:update",
        "operation:notification:create",
        "operation:notification:view",
        "operation:notification:menu",
        "operation:management:menu",
    )
    for code in codes:
        permission_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code"),
            {"code": code},
        ).scalar()
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )
    if "operation_notifications" in sa.inspect(connection).get_table_names():
        op.drop_table("operation_notifications")
