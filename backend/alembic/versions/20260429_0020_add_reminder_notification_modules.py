"""add reminder task and notification modules

Revision ID: 20260429_0020
Revises: 20260429_0019
Create Date: 2026-04-29
"""

from alembic import op
import sqlalchemy as sa


revision = "20260429_0020"
down_revision = "20260429_0019"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one database table exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one database index exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index when it is not already present."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def upgrade() -> None:
    """Create independent reminder task and notification tables."""
    connection = op.get_bind()

    if not _table_exists(connection, "reminder_tasks"):
        op.create_table(
            "reminder_tasks",
            sa.Column("task_no", sa.String(length=64), nullable=False),
            sa.Column("biz_type", sa.String(length=64), nullable=False),
            sa.Column("biz_id", sa.Integer(), nullable=False),
            sa.Column("biz_title", sa.String(length=255), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("reminder_time", sa.String(length=64), nullable=False),
            sa.Column("receiver_id", sa.Integer(), nullable=False),
            sa.Column("creator_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("done_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("cancel_reason", sa.Text(), nullable=True),
            sa.Column("source_module", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("task_no", name="uq_reminder_tasks_task_no"),
        )
    _create_index_if_missing(connection, "ix_reminder_tasks_biz_type", "reminder_tasks", ["biz_type"])
    _create_index_if_missing(connection, "ix_reminder_tasks_biz_id", "reminder_tasks", ["biz_id"])
    _create_index_if_missing(connection, "ix_reminder_tasks_reminder_time", "reminder_tasks", ["reminder_time"])
    _create_index_if_missing(connection, "ix_reminder_tasks_receiver_id", "reminder_tasks", ["receiver_id"])
    _create_index_if_missing(connection, "ix_reminder_tasks_creator_id", "reminder_tasks", ["creator_id"])
    _create_index_if_missing(connection, "ix_reminder_tasks_status", "reminder_tasks", ["status"])

    if not _table_exists(connection, "reminder_task_schedules"):
        op.create_table(
            "reminder_task_schedules",
            sa.Column("reminder_task_id", sa.Integer(), nullable=False),
            sa.Column("trigger_type", sa.String(length=32), nullable=False),
            sa.Column("trigger_time", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("site_notification_id", sa.Integer(), nullable=True),
            sa.Column("feishu_notification_id", sa.Integer(), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retry_count", sa.Integer(), nullable=False),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["reminder_task_id"], ["reminder_tasks.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("reminder_task_id", "trigger_type", name="uq_reminder_task_schedule_type"),
        )
    _create_index_if_missing(connection, "ix_reminder_task_schedules_reminder_task_id", "reminder_task_schedules", ["reminder_task_id"])
    _create_index_if_missing(connection, "ix_reminder_task_schedules_trigger_time", "reminder_task_schedules", ["trigger_time"])
    _create_index_if_missing(connection, "ix_reminder_task_schedules_status", "reminder_task_schedules", ["status"])

    if not _table_exists(connection, "notifications"):
        op.create_table(
            "notifications",
            sa.Column("message_type", sa.String(length=32), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("receiver_id", sa.Integer(), nullable=False),
            sa.Column("sender_id", sa.Integer(), nullable=True),
            sa.Column("biz_type", sa.String(length=64), nullable=True),
            sa.Column("biz_id", sa.Integer(), nullable=True),
            sa.Column("link_url", sa.String(length=500), nullable=True),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("is_deleted", sa.Boolean(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(connection, "ix_notifications_message_type", "notifications", ["message_type"])
    _create_index_if_missing(connection, "ix_notifications_receiver_id", "notifications", ["receiver_id"])
    _create_index_if_missing(connection, "ix_notifications_biz_type", "notifications", ["biz_type"])
    _create_index_if_missing(connection, "ix_notifications_biz_id", "notifications", ["biz_id"])
    _create_index_if_missing(connection, "ix_notifications_status", "notifications", ["status"])

    if not _table_exists(connection, "notification_delivery_logs"):
        op.create_table(
            "notification_delivery_logs",
            sa.Column("notification_id", sa.Integer(), nullable=False),
            sa.Column("channel", sa.String(length=32), nullable=False),
            sa.Column("send_status", sa.String(length=32), nullable=False),
            sa.Column("receiver_id", sa.Integer(), nullable=True),
            sa.Column("external_receiver", sa.String(length=255), nullable=True),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("response", sa.JSON(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retry_count", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    _create_index_if_missing(connection, "ix_notification_delivery_logs_notification_id", "notification_delivery_logs", ["notification_id"])
    _create_index_if_missing(connection, "ix_notification_delivery_logs_channel", "notification_delivery_logs", ["channel"])
    _create_index_if_missing(connection, "ix_notification_delivery_logs_send_status", "notification_delivery_logs", ["send_status"])
    _create_index_if_missing(connection, "ix_notification_delivery_logs_receiver_id", "notification_delivery_logs", ["receiver_id"])

    op.execute(
        """
        INSERT INTO reminder_tasks (
            task_no, biz_type, biz_id, biz_title, title, content, reminder_time,
            receiver_id, creator_id, status, source_module, is_deleted,
            created_by, updated_by, created_at, updated_at
        )
        SELECT
            'RTL' || l.id::text,
            'c_lead',
            l.id,
            l.lead_name,
            '线索跟进提醒',
            COALESCE(NULLIF(l.reminder_content, ''), '请按计划跟进线索：' || l.lead_name),
            l.next_follow_time,
            COALESCE(l.owner_id, l.created_by),
            COALESCE(l.created_by, l.owner_id),
            'PENDING',
            'crm_c',
            FALSE,
            l.created_by,
            l.updated_by,
            NOW(),
            NOW()
        FROM leads l
        WHERE l.is_deleted = FALSE
          AND l.next_follow_time IS NOT NULL
          AND l.next_follow_time <> ''
          AND COALESCE(l.owner_id, l.created_by) IS NOT NULL
          AND COALESCE(l.created_by, l.owner_id) IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM reminder_tasks rt
              WHERE rt.biz_type = 'c_lead'
                AND rt.biz_id = l.id
                AND rt.source_module = 'crm_c'
          )
        """
    )
    op.execute(
        """
        INSERT INTO reminder_tasks (
            task_no, biz_type, biz_id, biz_title, title, content, reminder_time,
            receiver_id, creator_id, status, source_module, is_deleted,
            created_by, updated_by, created_at, updated_at
        )
        SELECT
            'RTC' || c.id::text,
            'c_customer',
            c.id,
            c.customer_name,
            '客户跟进提醒',
            COALESCE(NULLIF(c.remark, ''), '请按计划跟进客户：' || c.customer_name),
            c.next_follow_time,
            COALESCE(c.owner_id, c.created_by),
            COALESCE(c.created_by, c.owner_id),
            'PENDING',
            'crm_c',
            FALSE,
            c.created_by,
            c.updated_by,
            NOW(),
            NOW()
        FROM customers c
        WHERE c.is_deleted = FALSE
          AND c.next_follow_time IS NOT NULL
          AND c.next_follow_time <> ''
          AND COALESCE(c.owner_id, c.created_by) IS NOT NULL
          AND COALESCE(c.created_by, c.owner_id) IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM reminder_tasks rt
              WHERE rt.biz_type = 'c_customer'
                AND rt.biz_id = c.id
                AND rt.source_module = 'crm_c'
          )
        """
    )
    op.execute(
        """
        INSERT INTO reminder_task_schedules (
            reminder_task_id, trigger_type, trigger_time, status, retry_count, created_at, updated_at
        )
        SELECT rt.id, schedule.trigger_type, schedule.trigger_time, 'PENDING', 0, NOW(), NOW()
        FROM reminder_tasks rt
        CROSS JOIN LATERAL (
            VALUES
                ('BEFORE_1_DAY', to_char(to_timestamp(rt.reminder_time, 'YYYY-MM-DD HH24:MI:SS') - INTERVAL '1 day', 'YYYY-MM-DD HH24:MI:SS')),
                ('BEFORE_1_HOUR', to_char(to_timestamp(rt.reminder_time, 'YYYY-MM-DD HH24:MI:SS') - INTERVAL '1 hour', 'YYYY-MM-DD HH24:MI:SS')),
                ('ON_TIME', rt.reminder_time)
        ) AS schedule(trigger_type, trigger_time)
        WHERE rt.source_module = 'crm_c'
          AND NOT EXISTS (
              SELECT 1 FROM reminder_task_schedules rts
              WHERE rts.reminder_task_id = rt.id
                AND rts.trigger_type = schedule.trigger_type
          )
        """
    )


def downgrade() -> None:
    """Drop independent reminder task and notification tables."""
    connection = op.get_bind()
    if _table_exists(connection, "notification_delivery_logs"):
        op.drop_table("notification_delivery_logs")
    if _table_exists(connection, "notifications"):
        op.drop_table("notifications")
    if _table_exists(connection, "reminder_task_schedules"):
        op.drop_table("reminder_task_schedules")
    if _table_exists(connection, "reminder_tasks"):
        op.drop_table("reminder_tasks")
