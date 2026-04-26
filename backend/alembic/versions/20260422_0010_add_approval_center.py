"""add approval center tables

Revision ID: 20260422_0010
Revises: 20260422_0009
Create Date: 2026-04-22 22:20:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260422_0010"
down_revision = "20260422_0009"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether the table already exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def upgrade() -> None:
    """Create approval center tables."""
    connection = op.get_bind()

    if not _table_exists(connection, "approval_definitions"):
        op.create_table(
            "approval_definitions",
            sa.Column("code", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("biz_type", sa.String(length=64), nullable=False),
            sa.Column("category", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("current_version_id", sa.Integer(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("code", name="uq_approval_definitions_code"),
        )
        op.create_index("ix_approval_definitions_biz_type", "approval_definitions", ["biz_type"])

    if not _table_exists(connection, "approval_definition_versions"):
        op.create_table(
            "approval_definition_versions",
            sa.Column("definition_id", sa.Integer(), nullable=False),
            sa.Column("version_no", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("dsl_json", sa.JSON(), nullable=False),
            sa.Column("variables_schema", sa.JSON(), nullable=False),
            sa.Column("published_at", sa.String(length=64), nullable=True),
            sa.Column("published_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["definition_id"], ["approval_definitions.id"]),
            sa.UniqueConstraint(
                "definition_id",
                "version_no",
                name="uq_approval_definition_versions_definition_version",
            ),
        )
        op.create_index(
            "ix_approval_definition_versions_definition_id",
            "approval_definition_versions",
            ["definition_id"],
        )

    if not _table_exists(connection, "approval_triggers"):
        op.create_table(
            "approval_triggers",
            sa.Column("definition_id", sa.Integer(), nullable=False),
            sa.Column("trigger_type", sa.String(length=32), nullable=False),
            sa.Column("trigger_action", sa.String(length=64), nullable=True),
            sa.Column("trigger_status_from", sa.String(length=32), nullable=True),
            sa.Column("trigger_status_to", sa.String(length=32), nullable=True),
            sa.Column("condition_group", sa.JSON(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["definition_id"], ["approval_definitions.id"]),
        )
        op.create_index("ix_approval_triggers_definition_id", "approval_triggers", ["definition_id"])

    if not _table_exists(connection, "approval_instances"):
        op.create_table(
            "approval_instances",
            sa.Column("instance_no", sa.String(length=64), nullable=False),
            sa.Column("definition_id", sa.Integer(), nullable=False),
            sa.Column("version_id", sa.Integer(), nullable=False),
            sa.Column("biz_type", sa.String(length=64), nullable=False),
            sa.Column("biz_id", sa.Integer(), nullable=False),
            sa.Column("biz_code", sa.String(length=128), nullable=True),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="RUNNING"),
            sa.Column("current_node_key", sa.String(length=64), nullable=True),
            sa.Column("current_node_name", sa.String(length=128), nullable=True),
            sa.Column("applicant_id", sa.Integer(), nullable=False),
            sa.Column("applicant_department_id", sa.Integer(), nullable=True),
            sa.Column("submit_source", sa.String(length=32), nullable=False),
            sa.Column("snapshot_json", sa.JSON(), nullable=False),
            sa.Column("variables_json", sa.JSON(), nullable=False),
            sa.Column("latest_action", sa.String(length=32), nullable=True),
            sa.Column("latest_action_at", sa.String(length=64), nullable=True),
            sa.Column("feishu_approval_code", sa.String(length=128), nullable=True),
            sa.Column("feishu_instance_code", sa.String(length=128), nullable=True),
            sa.Column("submitted_at", sa.String(length=64), nullable=True),
            sa.Column("finished_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["definition_id"], ["approval_definitions.id"]),
            sa.ForeignKeyConstraint(["version_id"], ["approval_definition_versions.id"]),
            sa.UniqueConstraint("instance_no", name="uq_approval_instances_instance_no"),
        )
        op.create_index("ix_approval_instances_biz_type", "approval_instances", ["biz_type"])
        op.create_index("ix_approval_instances_biz_id", "approval_instances", ["biz_id"])
        op.create_index("ix_approval_instances_applicant_id", "approval_instances", ["applicant_id"])
        op.create_index("ix_approval_instances_feishu_instance_code", "approval_instances", ["feishu_instance_code"])

    if not _table_exists(connection, "approval_tasks"):
        op.create_table(
            "approval_tasks",
            sa.Column("instance_id", sa.Integer(), nullable=False),
            sa.Column("node_key", sa.String(length=64), nullable=False),
            sa.Column("node_name", sa.String(length=128), nullable=False),
            sa.Column("assignee_type", sa.String(length=32), nullable=False),
            sa.Column("assignee_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("sequence_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("transfer_from_user_id", sa.Integer(), nullable=True),
            sa.Column("action_comment", sa.Text(), nullable=True),
            sa.Column("acted_at", sa.String(length=64), nullable=True),
            sa.Column("due_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["instance_id"], ["approval_instances.id"]),
        )
        op.create_index("ix_approval_tasks_instance_id", "approval_tasks", ["instance_id"])
        op.create_index("ix_approval_tasks_assignee_id", "approval_tasks", ["assignee_id"])
        op.create_index("ix_approval_tasks_node_key", "approval_tasks", ["node_key"])

    if not _table_exists(connection, "approval_cc_records"):
        op.create_table(
            "approval_cc_records",
            sa.Column("instance_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="UNREAD"),
            sa.Column("read_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["instance_id"], ["approval_instances.id"]),
        )
        op.create_index("ix_approval_cc_records_instance_id", "approval_cc_records", ["instance_id"])
        op.create_index("ix_approval_cc_records_user_id", "approval_cc_records", ["user_id"])

    if not _table_exists(connection, "approval_action_logs"):
        op.create_table(
            "approval_action_logs",
            sa.Column("instance_id", sa.Integer(), nullable=False),
            sa.Column("task_id", sa.Integer(), nullable=True),
            sa.Column("action", sa.String(length=32), nullable=False),
            sa.Column("operator_id", sa.Integer(), nullable=True),
            sa.Column("operator_name", sa.String(length=64), nullable=True),
            sa.Column("from_status", sa.String(length=32), nullable=True),
            sa.Column("to_status", sa.String(length=32), nullable=True),
            sa.Column("comment", sa.Text(), nullable=True),
            sa.Column("extra_json", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["task_id"], ["approval_tasks.id"]),
        )
        op.create_index("ix_approval_action_logs_instance_id", "approval_action_logs", ["instance_id"])

    if not _table_exists(connection, "approval_sync_logs"):
        op.create_table(
            "approval_sync_logs",
            sa.Column("instance_id", sa.Integer(), nullable=True),
            sa.Column("direction", sa.String(length=32), nullable=False),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("request_payload", sa.JSON(), nullable=True),
            sa.Column("response_payload", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="SUCCESS"),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("external_request_id", sa.String(length=128), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["instance_id"], ["approval_instances.id"]),
        )
        op.create_index("ix_approval_sync_logs_instance_id", "approval_sync_logs", ["instance_id"])

    if not _table_exists(connection, "user_feishu_bindings"):
        op.create_table(
            "user_feishu_bindings",
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("feishu_user_id", sa.String(length=128), nullable=True),
            sa.Column("feishu_open_id", sa.String(length=128), nullable=True),
            sa.Column("tenant_key", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("last_synced_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("user_id", "tenant_key", name="uq_user_feishu_bindings_user_tenant"),
        )
        op.create_index("ix_user_feishu_bindings_user_id", "user_feishu_bindings", ["user_id"])


def downgrade() -> None:
    """Drop approval center tables."""
    connection = op.get_bind()
    for table_name in [
        "user_feishu_bindings",
        "approval_sync_logs",
        "approval_action_logs",
        "approval_cc_records",
        "approval_tasks",
        "approval_instances",
        "approval_triggers",
        "approval_definition_versions",
        "approval_definitions",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
