"""business subject and payment channel config

Revision ID: 20260617_0101
Revises: 20260615_0100
Create Date: 2026-06-17
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260617_0101"
down_revision = "20260615_0100"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint exists."""
    if not _table_exists(connection, table_name):
        return False
    constraints = sa.inspect(connection).get_unique_constraints(table_name, schema="public")
    return constraint_name in {constraint["name"] for constraint in constraints}


def _foreign_key_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one foreign key exists."""
    if not _table_exists(connection, table_name):
        return False
    keys = sa.inspect(connection).get_foreign_keys(table_name, schema="public")
    return constraint_name in {key["name"] for key in keys}


def _add_column(connection, table_name: str, column: sa.Column) -> None:
    """Add one column if missing."""
    if not _column_exists(connection, table_name, column.name):
        op.add_column(table_name, column)


def _create_index(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index if missing."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _create_foreign_key(connection, constraint_name: str, source: str, target: str, columns: list[str], remote: list[str]) -> None:
    """Create one foreign key if missing."""
    if not _foreign_key_exists(connection, source, constraint_name):
        op.create_foreign_key(constraint_name, source, target, columns, remote)


def _business_subject_table(connection) -> None:
    """Rename invoice subjects to business subjects and add base subject fields."""
    if _table_exists(connection, "system_invoice_subjects") and not _table_exists(connection, "system_business_subjects"):
        op.rename_table("system_invoice_subjects", "system_business_subjects")
    if not _table_exists(connection, "system_business_subjects"):
        op.create_table(
            "system_business_subjects",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("subject_code", sa.String(length=64), nullable=False),
            sa.Column("subject_name", sa.String(length=128), nullable=False),
            sa.Column("seller_tax_no", sa.String(length=64), nullable=False, server_default=""),
            sa.Column("normal_invoice_type_code", sa.String(length=8), nullable=False, server_default="02"),
            sa.Column("special_invoice_type_code", sa.String(length=8), nullable=False, server_default="01"),
            sa.Column("default_tax_rate", sa.Numeric(8, 4), nullable=False, server_default="0"),
            sa.Column("goods_code", sa.String(length=64), nullable=False, server_default=""),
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
            sa.UniqueConstraint("subject_code", name="uq_system_business_subjects_code"),
        )
    if _constraint_exists(connection, "system_business_subjects", "uq_system_invoice_subjects_code"):
        op.drop_constraint("uq_system_invoice_subjects_code", "system_business_subjects", type_="unique")
    if not _constraint_exists(connection, "system_business_subjects", "uq_system_business_subjects_code"):
        op.create_unique_constraint("uq_system_business_subjects_code", "system_business_subjects", ["subject_code"])
    if _table_exists(connection, "system_invoice_subjects") and _table_exists(connection, "system_business_subjects"):
        connection.execute(
            sa.text(
                """
                INSERT INTO system_business_subjects (
                    id, subject_code, subject_name, seller_tax_no, tax_user_name, org_code, business_code,
                    normal_invoice_type_code, special_invoice_type_code, default_tax_rate, goods_code,
                    invoice_terminal_code, tax_disk_no, drawer, checker, payee, seller_address, seller_phone,
                    seller_bank_name, seller_bank_account, paper_invoice_flag, auto_send_pdf_to_student,
                    is_default, sort_order, status, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                SELECT
                    id, subject_code, subject_name, seller_tax_no, tax_user_name, org_code, business_code,
                    normal_invoice_type_code, special_invoice_type_code, default_tax_rate, goods_code,
                    invoice_terminal_code, tax_disk_no, drawer, checker, payee, seller_address, seller_phone,
                    seller_bank_name, seller_bank_account, paper_invoice_flag, auto_send_pdf_to_student,
                    is_default, sort_order, status, is_deleted, created_by, updated_by, remark, created_at, updated_at
                FROM system_invoice_subjects
                ON CONFLICT (id) DO NOTHING
                """
            )
        )
    for name, column_type in [
        ("short_name", sa.String(length=64)),
        ("legal_person", sa.String(length=64)),
        ("business_license_no", sa.String(length=64)),
        ("registered_address", sa.String(length=300)),
        ("registered_phone", sa.String(length=64)),
        ("bank_name", sa.String(length=200)),
        ("bank_account", sa.String(length=128)),
        ("bank_account_name", sa.String(length=128)),
        ("tax_user_name", sa.String(length=64)),
        ("org_code", sa.String(length=64)),
        ("business_code", sa.String(length=64)),
        ("invoice_terminal_code", sa.String(length=64)),
        ("tax_disk_no", sa.String(length=64)),
        ("drawer", sa.String(length=128)),
        ("checker", sa.String(length=128)),
        ("payee", sa.String(length=128)),
        ("seller_address", sa.String(length=300)),
        ("seller_phone", sa.String(length=64)),
        ("seller_bank_name", sa.String(length=200)),
        ("seller_bank_account", sa.String(length=128)),
    ]:
        _add_column(connection, "system_business_subjects", sa.Column(name, column_type, nullable=True))
    _create_index(connection, "ix_system_business_subjects_status", "system_business_subjects", ["status"])
    connection.execute(
        sa.text(
            """
            UPDATE system_business_subjects
            SET short_name = COALESCE(short_name, subject_name),
                registered_address = COALESCE(registered_address, seller_address),
                registered_phone = COALESCE(registered_phone, seller_phone),
                bank_name = COALESCE(bank_name, seller_bank_name),
                bank_account = COALESCE(bank_account, seller_bank_account),
                bank_account_name = COALESCE(bank_account_name, subject_name)
            """
        )
    )


def _payment_config_table(connection) -> None:
    """Create online payment channel configuration table."""
    if _table_exists(connection, "system_payment_channel_configs"):
        return
    op.create_table(
        "system_payment_channel_configs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("business_subject_id", sa.Integer(), nullable=False),
        sa.Column("config_code", sa.String(length=64), nullable=False),
        sa.Column("config_name", sa.String(length=128), nullable=False),
        sa.Column("channel_type", sa.String(length=32), nullable=False, server_default="CHINAUMS_BILLS_QR"),
        sa.Column("merchant_no", sa.String(length=128), nullable=True),
        sa.Column("terminal_no", sa.String(length=128), nullable=True),
        sa.Column("msg_src_id", sa.String(length=128), nullable=True),
        sa.Column("notify_url", sa.String(length=500), nullable=True),
        sa.Column("return_url", sa.String(length=500), nullable=True),
        sa.Column("settings", sa.JSON(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["business_subject_id"], ["system_business_subjects.id"]),
        sa.UniqueConstraint("config_code", name="uq_system_payment_channel_configs_code"),
    )
    op.create_index("ix_system_payment_channel_configs_subject_id", "system_payment_channel_configs", ["business_subject_id"])
    op.create_index("ix_system_payment_channel_configs_status", "system_payment_channel_configs", ["status"])


def _business_subject_columns(connection) -> None:
    """Add subject snapshot columns to related business tables."""
    _add_column(connection, "system_receipt_accounts", sa.Column("business_subject_id", sa.Integer(), nullable=True))
    _add_column(connection, "system_receipt_accounts", sa.Column("business_subject_name", sa.String(length=128), nullable=True))
    _add_column(connection, "system_receipt_accounts", sa.Column("business_subject_snapshot", sa.JSON(), nullable=True))
    _create_index(connection, "ix_system_receipt_accounts_business_subject_id", "system_receipt_accounts", ["business_subject_id"])
    _create_foreign_key(
        connection,
        "system_receipt_accounts_business_subject_id_fkey",
        "system_receipt_accounts",
        "system_business_subjects",
        ["business_subject_id"],
        ["id"],
    )
    _add_column(connection, "c_payment_orders", sa.Column("business_subject_id", sa.Integer(), nullable=True))
    _add_column(connection, "c_payment_orders", sa.Column("business_subject_name", sa.String(length=128), nullable=True))
    _add_column(connection, "c_payment_orders", sa.Column("business_subject_snapshot", sa.JSON(), nullable=True))
    _add_column(connection, "c_payment_orders", sa.Column("payment_config_id", sa.Integer(), nullable=True))
    _add_column(connection, "c_payment_orders", sa.Column("payment_config_snapshot", sa.JSON(), nullable=True))
    _create_index(connection, "ix_c_payment_orders_business_subject_id", "c_payment_orders", ["business_subject_id"])
    _create_index(connection, "ix_c_payment_orders_payment_config_id", "c_payment_orders", ["payment_config_id"])
    _create_foreign_key(
        connection,
        "c_payment_orders_business_subject_id_fkey",
        "c_payment_orders",
        "system_business_subjects",
        ["business_subject_id"],
        ["id"],
    )
    _create_foreign_key(
        connection,
        "c_payment_orders_payment_config_id_fkey",
        "c_payment_orders",
        "system_payment_channel_configs",
        ["payment_config_id"],
        ["id"],
    )


def _replace_invoice_foreign_keys(connection) -> None:
    """Point invoice subject foreign keys to business subject table."""
    for table_name in ("finance_invoice_approval_requests", "finance_invoice_applications"):
        constraint_name = f"{table_name}_invoice_subject_id_fkey"
        if _foreign_key_exists(connection, table_name, constraint_name):
            op.drop_constraint(constraint_name, table_name, type_="foreignkey")
        _create_foreign_key(
            connection,
            constraint_name,
            table_name,
            "system_business_subjects",
            ["invoice_subject_id"],
            ["id"],
        )


def _default_subject_id(connection) -> int | None:
    """Return default business subject id."""
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM system_business_subjects
            WHERE is_deleted = false
            ORDER BY is_default DESC, sort_order ASC, id ASC
            LIMIT 1
            """
        )
    ).scalar_one_or_none()


def _backfill_subjects(connection) -> None:
    """Backfill subject columns from existing invoice subject data."""
    subject_id = _default_subject_id(connection)
    if subject_id is None:
        return
    subject = connection.execute(
        sa.text(
            """
            SELECT id, subject_name
            FROM system_business_subjects
            WHERE id = :subject_id
            """
        ),
        {"subject_id": subject_id},
    ).mappings().first()
    if subject is None:
        return
    snapshot_sql = """
        jsonb_build_object(
            'id', s.id,
            'subjectCode', s.subject_code,
            'subjectName', s.subject_name,
            'sellerTaxNo', s.seller_tax_no,
            'defaultTaxRate', s.default_tax_rate,
            'goodsCode', s.goods_code,
            'normalInvoiceTypeCode', s.normal_invoice_type_code,
            'specialInvoiceTypeCode', s.special_invoice_type_code,
            'sellerAddress', s.seller_address,
            'sellerPhone', s.seller_phone,
            'sellerBankName', s.seller_bank_name,
            'sellerBankAccount', s.seller_bank_account
        )
    """
    for table_name in ("system_receipt_accounts", "c_payment_orders"):
        connection.execute(
            sa.text(
                f"""
                UPDATE {table_name} t
                SET business_subject_id = s.id,
                    business_subject_name = s.subject_name,
                    business_subject_snapshot = {snapshot_sql}
                FROM system_business_subjects s
                WHERE s.id = :subject_id
                  AND t.business_subject_id IS NULL
                """
            ),
            {"subject_id": subject_id},
        )


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(connection, code: str, name: str, type_: str, parent_code: str | None, sort: int) -> int:
    """Seed or update one permission."""
    parent_id = _permission_id(connection, parent_code) if parent_code else None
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
                    :parent_id, :type, :code, :name, NULL, NULL, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"parent_id": parent_id, "type": type_, "code": code, "name": name, "sort": sort},
        ).scalar_one()
    else:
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
            {"parent_id": parent_id, "type": type_, "name": name, "sort": sort, "id": permission_id},
        )
    return permission_id


def _copy_role_permissions(connection, old_code: str, new_codes: list[str]) -> None:
    """Copy role grants from one old permission to new permissions."""
    old_id = _permission_id(connection, old_code)
    if old_id is None:
        return
    for new_code in new_codes:
        new_id = _permission_id(connection, new_code)
        if new_id is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :new_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :old_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"old_id": old_id, "new_id": new_id},
        )


def _seed_permissions(connection) -> None:
    """Seed business subject and payment config permissions."""
    _seed_permission(connection, "settings:business-subject", "主体管理", "MENU", "settings:crm-lead-rule", 54)
    _seed_permission(connection, "settings:business-subject:create", "新增主体", "BUTTON", "settings:business-subject", 1)
    _seed_permission(connection, "settings:business-subject:update", "编辑主体", "BUTTON", "settings:business-subject", 2)
    _seed_permission(connection, "settings:business-subject:status", "启停主体", "BUTTON", "settings:business-subject", 3)
    _seed_permission(connection, "settings:business-subject:default", "设置默认主体", "BUTTON", "settings:business-subject", 4)
    _seed_permission(connection, "settings:payment-channel-config", "在线支付配置", "MENU", "settings:crm-lead-rule", 55)
    _seed_permission(connection, "settings:payment-channel-config:create", "新增支付配置", "BUTTON", "settings:payment-channel-config", 1)
    _seed_permission(connection, "settings:payment-channel-config:update", "编辑支付配置", "BUTTON", "settings:payment-channel-config", 2)
    _seed_permission(connection, "settings:payment-channel-config:status", "启停支付配置", "BUTTON", "settings:payment-channel-config", 3)
    _seed_permission(connection, "settings:payment-channel-config:default", "设置默认支付配置", "BUTTON", "settings:payment-channel-config", 4)
    _copy_role_permissions(connection, "settings:invoice-subject", ["settings:business-subject"])
    _copy_role_permissions(
        connection,
        "settings:invoice-subject:update",
        [
            "settings:business-subject:create",
            "settings:business-subject:update",
            "settings:business-subject:status",
            "settings:business-subject:default",
        ],
    )
    old_id = _permission_id(connection, "settings:invoice-subject")
    if old_id is not None:
        connection.execute(sa.text("UPDATE unified_permissions SET status = 'DISABLED', updated_by = 1 WHERE id = :id"), {"id": old_id})


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for subject objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer

    def _sql_literal(value: str | None) -> str:
        return "NULL" if value is None else "'" + value.replace("'", "''") + "'"

    for table_name in [
        "system_business_subjects",
        "system_payment_channel_configs",
        "system_receipt_accounts",
        "c_orders",
        "c_payment_orders",
        "c_payment_records",
        "finance_fund_ledgers",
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
    if _table_exists(connection, "system_business_subjects"):
        connection.exec_driver_sql("COMMENT ON TABLE system_business_subjects IS '经营主体表'")


def upgrade() -> None:
    """Upgrade invoice subjects into business subject management."""
    connection = op.get_bind()
    _business_subject_table(connection)
    _payment_config_table(connection)
    _business_subject_columns(connection)
    _replace_invoice_foreign_keys(connection)
    _backfill_subjects(connection)
    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Keep data intact; this migration is not safely reversible once used by business data."""
    connection = op.get_bind()
    for code in [
        "settings:business-subject",
        "settings:business-subject:create",
        "settings:business-subject:update",
        "settings:business-subject:status",
        "settings:business-subject:default",
        "settings:payment-channel-config",
        "settings:payment-channel-config:create",
        "settings:payment-channel-config:update",
        "settings:payment-channel-config:status",
        "settings:payment-channel-config:default",
    ]:
        permission_id = _permission_id(connection, code)
        if permission_id is not None:
            connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE id = :id"), {"id": permission_id})
