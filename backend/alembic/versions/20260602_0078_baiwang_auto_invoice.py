"""baiwang automatic invoice integration

Revision ID: 20260602_0078
Revises: 20260601_0077
Create Date: 2026-06-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260602_0078"
down_revision = "20260601_0077"
branch_labels = None
depends_on = None


DEFAULT_SUBJECTS = [
    ("INVSUBHL", "瀚联", 1, True),
    ("INVSUBJH", "锦辉", 2, False),
    ("INVSUBGXX", "公共学校", 3, False),
]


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


def _foreign_key_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one foreign key constraint exists."""
    if not _table_exists(connection, table_name):
        return False
    return constraint_name in {
        foreign_key.get("name")
        for foreign_key in sa.inspect(connection).get_foreign_keys(table_name, schema="public")
    }


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, parent_code: str, sort: int) -> None:
    """Insert or update one permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {"id": existing_id, "parent_id": parent_id, "code": code, "name": name, "sort": sort}
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, 'BUTTON', :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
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
                SET parent_id = :parent_id, name = :name, sort = :sort, status = 'ACTIVE', updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                VALUES (:role_id, :permission_id, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )


def _create_invoice_subject_table(connection) -> None:
    """Create structured invoice subject settings."""
    if _table_exists(connection, "system_invoice_subjects"):
        return
    op.create_table(
        "system_invoice_subjects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("subject_code", sa.String(length=64), nullable=False),
        sa.Column("subject_name", sa.String(length=128), nullable=False),
        sa.Column("seller_tax_no", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("tax_user_name", sa.String(length=64), nullable=True),
        sa.Column("org_code", sa.String(length=64), nullable=True),
        sa.Column("business_code", sa.String(length=64), nullable=True),
        sa.Column("normal_invoice_type_code", sa.String(length=8), nullable=False, server_default="02"),
        sa.Column("special_invoice_type_code", sa.String(length=8), nullable=False, server_default="01"),
        sa.Column("default_tax_rate", sa.Numeric(8, 4), nullable=False, server_default="0"),
        sa.Column("goods_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("invoice_terminal_code", sa.String(length=64), nullable=True),
        sa.Column("tax_disk_no", sa.String(length=64), nullable=True),
        sa.Column("drawer", sa.String(length=128), nullable=True),
        sa.Column("checker", sa.String(length=128), nullable=True),
        sa.Column("payee", sa.String(length=128), nullable=True),
        sa.Column("seller_address", sa.String(length=300), nullable=True),
        sa.Column("seller_phone", sa.String(length=64), nullable=True),
        sa.Column("seller_bank_name", sa.String(length=200), nullable=True),
        sa.Column("seller_bank_account", sa.String(length=128), nullable=True),
        sa.Column("paper_invoice_flag", sa.String(length=2), nullable=False, server_default="N"),
        sa.Column("auto_send_pdf_to_student", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("subject_code", name="uq_system_invoice_subjects_code"),
    )
    op.create_index("ix_system_invoice_subjects_status", "system_invoice_subjects", ["status"])


def _seed_invoice_subjects(connection) -> None:
    """Seed the three known invoice subjects without guessing tax configuration."""
    for code, name, sort_order, is_default in DEFAULT_SUBJECTS:
        connection.execute(
            sa.text(
                """
                INSERT INTO system_invoice_subjects (
                    subject_code, subject_name, seller_tax_no, normal_invoice_type_code,
                    special_invoice_type_code, default_tax_rate, goods_code, paper_invoice_flag,
                    auto_send_pdf_to_student, is_default, sort_order, status, is_deleted,
                    created_by, updated_by
                )
                VALUES (
                    :code, :name, '', '02', '01', 0, '', 'N',
                    FALSE, :is_default, :sort_order, 'ACTIVE', FALSE, 1, 1
                )
                ON CONFLICT (subject_code) DO NOTHING
                """
            ),
            {"code": code, "name": name, "sort_order": sort_order, "is_default": is_default},
        )


def _replace_invoice_subject_foreign_keys(connection) -> None:
    """Point invoice subject references at structured subject settings."""
    for table_name in ["finance_invoice_approval_requests", "finance_invoice_applications"]:
        constraint_name = f"{table_name}_invoice_subject_id_fkey"
        if _foreign_key_exists(connection, table_name, constraint_name):
            op.drop_constraint(constraint_name, table_name, type_="foreignkey")
        connection.execute(sa.text(f"UPDATE {table_name} SET invoice_subject_id = NULL WHERE invoice_subject_id IS NOT NULL"))
        if not _foreign_key_exists(connection, table_name, constraint_name):
            op.create_foreign_key(
                constraint_name,
                table_name,
                "system_invoice_subjects",
                ["invoice_subject_id"],
                ["id"],
            )


def _add_application_columns(connection) -> None:
    """Add Baiwang state fields to formal invoice applications."""
    columns = [
        sa.Column("invoice_subject_snapshot", sa.JSON(), nullable=True),
        sa.Column("external_platform", sa.String(length=32), nullable=True),
        sa.Column("external_serial_no", sa.String(length=64), nullable=True),
        sa.Column("external_request_id", sa.String(length=64), nullable=True),
        sa.Column("external_status", sa.String(length=32), nullable=False, server_default="NOT_SUBMITTED"),
        sa.Column("external_error_code", sa.String(length=128), nullable=True),
        sa.Column("external_error_message", sa.Text(), nullable=True),
        sa.Column("e_invoice_url", sa.Text(), nullable=True),
        sa.Column("invoice_qr_code", sa.Text(), nullable=True),
        sa.Column("pdf_status", sa.String(length=32), nullable=False, server_default="NOT_REQUESTED"),
        sa.Column("pdf_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("student_mobile_snapshot", sa.String(length=64), nullable=True),
        sa.Column("red_confirm_uuid", sa.String(length=64), nullable=True),
        sa.Column("red_info_no", sa.String(length=128), nullable=True),
        sa.Column("red_issue_reason", sa.String(length=16), nullable=True),
    ]
    for column in columns:
        if not _column_exists(connection, "finance_invoice_applications", column.name):
            op.add_column("finance_invoice_applications", column)
    for index_name, columns in [
        ("ix_finance_invoice_applications_external_serial_no", ["external_serial_no"]),
        ("ix_finance_invoice_applications_external_request_id", ["external_request_id"]),
        ("ix_finance_invoice_applications_external_status", ["external_status"]),
        ("ix_finance_invoice_applications_pdf_status", ["pdf_status"]),
    ]:
        existing = {item["name"] for item in sa.inspect(connection).get_indexes("finance_invoice_applications")}
        if index_name not in existing:
            op.create_index(index_name, "finance_invoice_applications", columns)


def _add_request_columns(connection) -> None:
    """Add structured subject snapshot to invoice approval requests."""
    if not _column_exists(connection, "finance_invoice_approval_requests", "invoice_subject_snapshot"):
        op.add_column("finance_invoice_approval_requests", sa.Column("invoice_subject_snapshot", sa.JSON(), nullable=True))


def _add_adjustment_columns(connection) -> None:
    """Add Baiwang state fields to invoice adjustments."""
    columns = [
        sa.Column("external_serial_no", sa.String(length=64), nullable=True),
        sa.Column("external_request_id", sa.String(length=64), nullable=True),
        sa.Column("external_status", sa.String(length=32), nullable=False, server_default="NOT_SUBMITTED"),
        sa.Column("external_error_code", sa.String(length=128), nullable=True),
        sa.Column("external_error_message", sa.Text(), nullable=True),
        sa.Column("red_confirm_uuid", sa.String(length=64), nullable=True),
        sa.Column("red_info_no", sa.String(length=128), nullable=True),
        sa.Column("red_issue_reason", sa.String(length=16), nullable=True),
    ]
    for column in columns:
        if not _column_exists(connection, "finance_invoice_adjustment_records", column.name):
            op.add_column("finance_invoice_adjustment_records", column)


def _create_external_record_table(connection) -> None:
    """Create the invoice third-party call audit table."""
    if _table_exists(connection, "finance_invoice_external_records"):
        return
    op.create_table(
        "finance_invoice_external_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("finance_invoice_applications.id"), nullable=False),
        sa.Column("adjustment_id", sa.Integer(), sa.ForeignKey("finance_invoice_adjustment_records.id"), nullable=True),
        sa.Column("operation_type", sa.String(length=32), nullable=False),
        sa.Column("external_platform", sa.String(length=32), nullable=False, server_default="BAIWANG"),
        sa.Column("serial_no", sa.String(length=64), nullable=False),
        sa.Column("request_id", sa.String(length=64), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=True),
        sa.Column("response_payload", sa.JSON(), nullable=True),
        sa.Column("callback_payload", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("error_code", sa.String(length=128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    for index_name, columns in [
        ("ix_finance_invoice_external_records_application", ["application_id"]),
        ("ix_finance_invoice_external_records_adjustment", ["adjustment_id"]),
        ("ix_finance_invoice_external_records_operation", ["operation_type"]),
        ("ix_finance_invoice_external_records_serial", ["serial_no"]),
        ("ix_finance_invoice_external_records_request", ["request_id"]),
        ("ix_finance_invoice_external_records_status", ["status"]),
    ]:
        op.create_index(index_name, "finance_invoice_external_records", columns)


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for Baiwang invoice objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in [
        "system_invoice_subjects",
        "finance_invoice_approval_requests",
        "finance_invoice_applications",
        "finance_invoice_adjustment_records",
        "finance_invoice_external_records",
    ]:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.comment and _column_exists(connection, table_name, column.name):
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def upgrade() -> None:
    """Add structured invoice subjects and Baiwang automatic invoice state."""
    connection = op.get_bind()
    _create_invoice_subject_table(connection)
    _seed_invoice_subjects(connection)
    _replace_invoice_subject_foreign_keys(connection)
    _add_request_columns(connection)
    _add_application_columns(connection)
    _add_adjustment_columns(connection)
    _create_external_record_table(connection)
    for code, name, sort_order in [
        ("finance:invoice-application:retry-auto-issue", "重试自动开票", 6),
        ("finance:invoice-application:sync-status", "同步开票状态", 7),
        ("finance:invoice-application:external-record", "查看百望调用记录", 8),
        ("finance:invoice-application:retry-auto-red-flush", "重试自动红冲", 9),
    ]:
        _seed_permission(connection, code, name, "finance:invoice-application:menu", sort_order)
    _apply_comments(connection)


def downgrade() -> None:
    """Keep Baiwang invoice records on downgrade to avoid destructive data loss."""
    pass
