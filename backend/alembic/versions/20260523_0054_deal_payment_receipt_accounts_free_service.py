"""deal payment receipt accounts free service

Revision ID: 20260523_0054
Revises: 20260523_0053
Create Date: 2026-05-23
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260523_0054"
down_revision = "20260523_0053"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("settings:receipt-account", "收款账户", "MENU", "/settings?tab=receipt-account", "SystemReceiptAccount", "settings:crm-lead-rule", 54),
    ("settings:receipt-account:create", "新增收款账户", "BUTTON", None, None, "settings:receipt-account", 1),
    ("settings:receipt-account:update", "编辑收款账户", "BUTTON", None, None, "settings:receipt-account", 2),
    ("settings:receipt-account:status", "启停收款账户", "BUTTON", None, None, "settings:receipt-account", 3),
)


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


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
    """Seed receipt account permissions and grant them to super admin."""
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
            permission_id = existing_id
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
                        updated_by = 1,
                        updated_at = NOW()
                    WHERE id = :permission_id
                    """
                ),
                {**payload, "permission_id": permission_id},
            )
        if super_admin_role_id:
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


def _seed_free_service_approval_definition(connection) -> None:
    """Seed the approval definition for C-end free service orders."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'CRM_C_FREE_SERVICE_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, created_by, updated_by)
                VALUES ('CRM_C_FREE_SERVICE_APPROVAL', '免费服务审批', 'crm_c_free_service', 'crm', 'ACTIVE', 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    dsl_json = {
        "meta": {"definitionCode": "CRM_C_FREE_SERVICE_APPROVAL", "version": 1, "bizType": "crm_c_free_service"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "免费服务审批",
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
            {"field": "amount", "label": "订单金额", "type": "number", "required": True},
            {"field": "orderId", "label": "订单ID", "type": "number", "required": True},
            {"field": "customerId", "label": "客户ID", "type": "number", "required": True},
            {"field": "channelId", "label": "渠道ID", "type": "number", "required": False},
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
    for table_name in ("system_receipt_accounts", "c_orders"):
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


def upgrade() -> None:
    """Add receipt accounts, deal payment fields, permissions, and free approval definition."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    if not inspector.has_table("system_receipt_accounts", schema="public"):
        op.create_table(
            "system_receipt_accounts",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("account_name", sa.String(length=128), nullable=False),
            sa.Column("bank_name", sa.String(length=128), nullable=True),
            sa.Column("account_no", sa.String(length=128), nullable=False),
            sa.Column("account_no_masked", sa.String(length=64), nullable=True),
            sa.Column("account_type", sa.String(length=32), nullable=False, server_default="BANK"),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
        )
    if not _index_exists(connection, "system_receipt_accounts", "ix_system_receipt_accounts_status"):
        op.create_index("ix_system_receipt_accounts_status", "system_receipt_accounts", ["status"])
    if not _index_exists(connection, "system_receipt_accounts", "ix_system_receipt_accounts_is_default"):
        op.create_index("ix_system_receipt_accounts_is_default", "system_receipt_accounts", ["is_default"])

    order_columns = (
        ("deal_pay_method", sa.Column("deal_pay_method", sa.String(length=32), nullable=True)),
        ("receipt_account_id", sa.Column("receipt_account_id", sa.Integer(), nullable=True)),
        ("receipt_account_snapshot", sa.Column("receipt_account_snapshot", sa.JSON(), nullable=True)),
        ("free_service_approval_status", sa.Column("free_service_approval_status", sa.String(length=32), nullable=True)),
        ("free_service_approval_instance_id", sa.Column("free_service_approval_instance_id", sa.Integer(), nullable=True)),
    )
    for column_name, column in order_columns:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)
    if not _index_exists(connection, "c_orders", "ix_c_orders_receipt_account_id"):
        op.create_index("ix_c_orders_receipt_account_id", "c_orders", ["receipt_account_id"])
    if not _index_exists(connection, "c_orders", "ix_c_orders_free_service_approval_status"):
        op.create_index("ix_c_orders_free_service_approval_status", "c_orders", ["free_service_approval_status"])
    if not _index_exists(connection, "c_orders", "ix_c_orders_free_service_approval_instance_id"):
        op.create_index("ix_c_orders_free_service_approval_instance_id", "c_orders", ["free_service_approval_instance_id"])
    if not _fk_exists(connection, "c_orders", "c_orders_free_service_approval_instance_id_fkey"):
        op.create_foreign_key(
            "c_orders_free_service_approval_instance_id_fkey",
            "c_orders",
            "approval_instances",
            ["free_service_approval_instance_id"],
            ["id"],
        )

    _seed_permissions(connection)
    _seed_free_service_approval_definition(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback deal payment receipt account changes."""
    connection = op.get_bind()
    if _fk_exists(connection, "c_orders", "c_orders_free_service_approval_instance_id_fkey"):
        op.drop_constraint("c_orders_free_service_approval_instance_id_fkey", "c_orders", type_="foreignkey")
    for index_name in (
        "ix_c_orders_free_service_approval_instance_id",
        "ix_c_orders_free_service_approval_status",
        "ix_c_orders_receipt_account_id",
    ):
        if _index_exists(connection, "c_orders", index_name):
            op.drop_index(index_name, table_name="c_orders")
    for column_name in (
        "free_service_approval_instance_id",
        "free_service_approval_status",
        "receipt_account_snapshot",
        "receipt_account_id",
        "deal_pay_method",
    ):
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)
    if sa.inspect(connection).has_table("system_receipt_accounts", schema="public"):
        op.drop_table("system_receipt_accounts")
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
