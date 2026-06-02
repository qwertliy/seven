"""invoice subjects and person id

Revision ID: 20260601_0077
Revises: 20260601_0076
Create Date: 2026-06-01
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260601_0077"
down_revision = "20260601_0076"
branch_labels = None
depends_on = None


DEFAULT_INVOICE_SUBJECTS = ["瀚联", "锦辉", "公共学校"]


def _sql_literal(value: str) -> str:
    """Return one SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, permission_type: str, parent_code: str | None, sort: int) -> None:
    """Insert or update one permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "id": existing_id,
        "parent_id": parent_id,
        "type": permission_type,
        "code": code,
        "name": name,
        "sort": sort,
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, :type, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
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
                    sort = :sort,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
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


def _seed_invoice_subject_config(connection) -> None:
    """Seed default invoice subject settings."""
    payload = {
        "config_key": "finance.invoice_subjects",
        "config_name": "开票主体配置",
        "config_value": json.dumps(DEFAULT_INVOICE_SUBJECTS, ensure_ascii=False),
    }
    connection.execute(
        sa.text(
            """
            INSERT INTO system_configs (
                config_key, config_name, config_value, status, is_encrypted, created_by, updated_by
            )
            VALUES (
                :config_key, :config_name, :config_value, 'ACTIVE', FALSE, 1, 1
            )
            ON CONFLICT (config_key) DO NOTHING
            """
        ),
        payload,
    )


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for changed invoice columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in ["finance_invoice_approval_requests", "finance_invoice_applications"]:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        for column in table.columns:
            if column.comment and _column_exists(connection, table_name, column.name):
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def upgrade() -> None:
    """Add invoice person ID field and invoice subject config seed."""
    connection = op.get_bind()
    for table_name in ["finance_invoice_approval_requests", "finance_invoice_applications"]:
        if _table_exists(connection, table_name) and not _column_exists(connection, table_name, "person_id_no"):
            op.add_column(table_name, sa.Column("person_id_no", sa.String(length=64), nullable=True))
    _seed_permission(connection, "settings:invoice-subject", "开票主体配置", "MENU", "settings:crm-lead-rule", 25)
    _seed_permission(connection, "settings:invoice-subject:update", "编辑开票主体", "BUTTON", "settings:invoice-subject", 1)
    _seed_invoice_subject_config(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback invoice person ID field."""
    connection = op.get_bind()
    for table_name in ["finance_invoice_applications", "finance_invoice_approval_requests"]:
        if _column_exists(connection, table_name, "person_id_no"):
            op.drop_column(table_name, "person_id_no")
