"""order channel approval and snapshot cleanup

Revision ID: 20260523_0051
Revises: 20260522_0050
Create Date: 2026-05-23
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260523_0051"
down_revision = "20260522_0050"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("system:order-channel:submit-approval", "提交渠道审核", "BUTTON", None, None, "system:order-channel:menu", 5),
    ("system:order-channel:price-approval", "提交底价审核", "BUTTON", None, None, "system:order-channel:menu", 6),
)


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one FK exists in public schema."""
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed channel approval permissions and grant them to super admin."""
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


def _seed_channel_approval_definition(connection) -> None:
    """Seed the approval definition for order channel changes."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'SYSTEM_ORDER_CHANNEL_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, created_by, updated_by)
                VALUES ('SYSTEM_ORDER_CHANNEL_APPROVAL', '渠道审核', 'system_order_channel', 'system', 'ACTIVE', 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    dsl_json = {
        "meta": {"definitionCode": "SYSTEM_ORDER_CHANNEL_APPROVAL", "version": 1, "bizType": "system_order_channel"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "渠道审核",
                "x": 280,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "DIRECT_MANAGER"},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 500, "y": 120},
        ],
        "edges": [{"source": "start_1", "target": "approve_manager"}, {"source": "approve_manager", "target": "end_1"}],
        "variables": [
            {"field": "requestNo", "label": "申请单号", "type": "string", "required": True},
            {"field": "requestType", "label": "申请类型", "type": "string", "required": True},
            {"field": "channelName", "label": "渠道名称", "type": "string", "required": True},
            {"field": "channelType", "label": "渠道类型", "type": "string", "required": True},
            {"field": "isSpecial", "label": "是否特殊渠道", "type": "boolean", "required": False},
            {"field": "priceCount", "label": "底价数量", "type": "number", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version_id = connection.execute(
        sa.text(
            "SELECT id FROM approval_definition_versions WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE LIMIT 1"
        ),
        {"definition_id": definition_id},
    ).scalar_one_or_none()
    payload = {
        "definition_id": definition_id,
        "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
        "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
    }
    if version_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-23T00:00:00+00:00', 1, 1, 1)
                """
            ),
            payload,
        )
    else:
        connection.execute(
            sa.text(
                """
                UPDATE approval_definition_versions
                SET status = 'PUBLISHED',
                    dsl_json = CAST(:dsl_json AS json),
                    variables_schema = CAST(:variables_schema AS json),
                    updated_by = 1
                WHERE id = :version_id
                """
            ),
            {**payload, "version_id": version_id},
        )
    connection.execute(
        sa.text(
            """
            UPDATE approval_definitions
            SET current_version_id = (
                SELECT id FROM approval_definition_versions
                WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
                LIMIT 1
            ),
                status = 'ACTIVE',
                updated_by = 1
            WHERE id = :definition_id
            """
        ),
        {"definition_id": definition_id},
    )


def _apply_comments(connection) -> None:
    """Apply centralized Chinese table and column comments."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    inspector = sa.inspect(connection)
    for table_name in (
        "c_orders",
        "finance_rebate_application_items",
        "system_order_channels",
        "system_order_channel_product_prices",
        "system_order_channel_change_requests",
    ):
        if table_name not in inspector.get_table_names(schema="public"):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = connection.dialect.identifier_preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                quoted_column = connection.dialect.identifier_preparer.quote(column.name)
                connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def _sql_literal(value: str) -> str:
    """Return a SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    """Add channel approval tables and remove channel name/type snapshots."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    channel_columns = (
        ("legacy_id", sa.Column("legacy_id", sa.Integer(), nullable=True)),
        ("source_type", sa.Column("source_type", sa.String(length=32), nullable=False, server_default="MANUAL")),
        ("source_id", sa.Column("source_id", sa.Integer(), nullable=True)),
        ("is_special", sa.Column("is_special", sa.Boolean(), nullable=False, server_default=sa.text("false"))),
        (
            "requires_transfer_screenshot",
            sa.Column("requires_transfer_screenshot", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        ),
        ("approval_status", sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="APPROVED")),
        ("approval_instance_id", sa.Column("approval_instance_id", sa.Integer(), nullable=True)),
    )
    for column_name, column in channel_columns:
        if not _column_exists(connection, "system_order_channels", column_name):
            op.add_column("system_order_channels", column)
    if not _index_exists(connection, "system_order_channels", "ix_system_order_channels_legacy_id"):
        op.create_index("ix_system_order_channels_legacy_id", "system_order_channels", ["legacy_id"])
    if not _index_exists(connection, "system_order_channels", "ix_system_order_channels_source_id"):
        op.create_index("ix_system_order_channels_source_id", "system_order_channels", ["source_id"])
    if not _index_exists(connection, "system_order_channels", "ix_system_order_channels_approval_status"):
        op.create_index("ix_system_order_channels_approval_status", "system_order_channels", ["approval_status"])
    if not _index_exists(connection, "system_order_channels", "ix_system_order_channels_approval_instance_id"):
        op.create_index("ix_system_order_channels_approval_instance_id", "system_order_channels", ["approval_instance_id"])
    if not _fk_exists(connection, "system_order_channels", "system_order_channels_approval_instance_id_fkey"):
        op.create_foreign_key(
            "system_order_channels_approval_instance_id_fkey",
            "system_order_channels",
            "approval_instances",
            ["approval_instance_id"],
            ["id"],
        )
    connection.execute(
        sa.text(
            """
            UPDATE system_order_channels
            SET source_type = CASE WHEN is_system IS TRUE THEN 'SYSTEM' ELSE COALESCE(source_type, 'MANUAL') END,
                is_special = CASE WHEN channel_type = 'SPECIAL' OR channel_code = 'SPECIAL' THEN TRUE ELSE COALESCE(is_special, FALSE) END,
                requires_transfer_screenshot = CASE WHEN channel_type = 'SPECIAL' OR channel_code = 'SPECIAL' THEN TRUE ELSE COALESCE(requires_transfer_screenshot, FALSE) END,
                approval_status = COALESCE(approval_status, 'APPROVED')
            WHERE is_deleted = FALSE
            """
        )
    )

    price_columns = (
        ("legacy_id", sa.Column("legacy_id", sa.Integer(), nullable=True)),
        ("source_type", sa.Column("source_type", sa.String(length=32), nullable=False, server_default="MANUAL")),
        ("source_id", sa.Column("source_id", sa.Integer(), nullable=True)),
    )
    for column_name, column in price_columns:
        if not _column_exists(connection, "system_order_channel_product_prices", column_name):
            op.add_column("system_order_channel_product_prices", column)
    if not _index_exists(connection, "system_order_channel_product_prices", "ix_system_order_channel_product_prices_legacy_id"):
        op.create_index("ix_system_order_channel_product_prices_legacy_id", "system_order_channel_product_prices", ["legacy_id"])
    if not _index_exists(connection, "system_order_channel_product_prices", "ix_system_order_channel_product_prices_source_id"):
        op.create_index("ix_system_order_channel_product_prices_source_id", "system_order_channel_product_prices", ["source_id"])

    if not inspector.has_table("system_order_channel_change_requests"):
        op.create_table(
            "system_order_channel_change_requests",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("request_no", sa.String(length=64), nullable=False),
            sa.Column("request_type", sa.String(length=32), nullable=False),
            sa.Column("channel_id", sa.Integer(), nullable=True),
            sa.Column("channel_payload", sa.JSON(), nullable=True),
            sa.Column("product_prices_payload", sa.JSON(), nullable=True),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("applicant_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["channel_id"], ["system_order_channels.id"]),
            sa.UniqueConstraint("request_no", name="uq_system_order_channel_change_requests_no"),
        )
    if not _index_exists(connection, "system_order_channel_change_requests", "ix_system_order_channel_change_requests_request_type"):
        op.create_index("ix_system_order_channel_change_requests_request_type", "system_order_channel_change_requests", ["request_type"])
    if not _index_exists(connection, "system_order_channel_change_requests", "ix_system_order_channel_change_requests_channel_id"):
        op.create_index("ix_system_order_channel_change_requests_channel_id", "system_order_channel_change_requests", ["channel_id"])
    if not _index_exists(connection, "system_order_channel_change_requests", "ix_system_order_channel_change_requests_approval_status"):
        op.create_index("ix_system_order_channel_change_requests_approval_status", "system_order_channel_change_requests", ["approval_status"])
    if not _index_exists(connection, "system_order_channel_change_requests", "ix_system_order_channel_change_requests_approval_instance_id"):
        op.create_index("ix_system_order_channel_change_requests_approval_instance_id", "system_order_channel_change_requests", ["approval_instance_id"])
    if not _index_exists(connection, "system_order_channel_change_requests", "ix_system_order_channel_change_requests_applicant_id"):
        op.create_index("ix_system_order_channel_change_requests_applicant_id", "system_order_channel_change_requests", ["applicant_id"])

    for table_name in ("c_orders", "finance_rebate_application_items"):
        for column_name in ("channel_name_snapshot", "channel_type_snapshot"):
            if _column_exists(connection, table_name, column_name):
                op.drop_column(table_name, column_name)

    _seed_permissions(connection)
    _seed_channel_approval_definition(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback channel approval changes."""
    connection = op.get_bind()
    for table_name, columns in {
        "c_orders": (
            ("channel_name_snapshot", sa.Column("channel_name_snapshot", sa.String(length=128), nullable=True)),
            ("channel_type_snapshot", sa.Column("channel_type_snapshot", sa.String(length=32), nullable=True)),
        ),
        "finance_rebate_application_items": (
            ("channel_name_snapshot", sa.Column("channel_name_snapshot", sa.String(length=128), nullable=True)),
            ("channel_type_snapshot", sa.Column("channel_type_snapshot", sa.String(length=32), nullable=True)),
        ),
    }.items():
        for column_name, column in columns:
            if not _column_exists(connection, table_name, column_name):
                op.add_column(table_name, column)
    if sa.inspect(connection).has_table("system_order_channel_change_requests"):
        op.drop_table("system_order_channel_change_requests")
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
