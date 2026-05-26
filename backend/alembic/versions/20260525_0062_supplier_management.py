"""supplier management and refund linkage

Revision ID: 20260525_0062
Revises: 20260525_0061
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260525_0062"
down_revision = "20260525_0061"
branch_labels = None
depends_on = None


def _sql_literal(value: str) -> str:
    """Return one SQL string literal for PostgreSQL COMMENT statements."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in public schema."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether one foreign key exists in public schema."""
    if not _table_exists(connection, table_name):
        return False
    return fk_name in {fk["name"] for fk in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for supplier tables and columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    table_names = [
        "system_suppliers",
        "system_supplier_product_prices",
        "finance_supplier_expenses",
        "c_orders",
        "finance_refund_applications",
    ]
    for table_name in table_names:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if not _column_exists(connection, table_name, column.name) or not column.comment:
                continue
            quoted_column = preparer.quote(column.name)
            connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def _seed_permission(connection, code: str, name: str, type_: str, path: str | None, component: str | None, parent_code: str | None, sort: int) -> None:
    """Insert or update one permission seed row."""
    parent_id = None
    if parent_code:
        parent_id = connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": parent_code}).scalar_one_or_none()
    existing_id = connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": code}).scalar_one_or_none()
    payload = {"code": code, "name": name, "type": type_, "path": path, "component": component, "parent_id": parent_id, "sort": sort}
    if existing_id is None:
        columns = {column["name"] for column in sa.inspect(connection).get_columns("unified_permissions", schema="public")}
        if "is_system" in columns:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (code, name, type, path, component, parent_id, sort, status, is_system, created_by, updated_by)
                    VALUES (:code, :name, :type, :path, :component, :parent_id, :sort, 'ACTIVE', TRUE, 1, 1)
                    """
                ),
                payload,
            )
        else:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (code, name, type, path, component, parent_id, sort, status, created_by, updated_by)
                    VALUES (:code, :name, :type, :path, :component, :parent_id, :sort, 'ACTIVE', 1, 1)
                    """
                ),
                payload,
            )
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name, type = :type, path = :path, component = :component, parent_id = :parent_id, sort = :sort, status = 'ACTIVE', updated_by = 1
                WHERE code = :code
                """
            ),
            payload,
        )


def _seed_permissions(connection) -> None:
    """Seed supplier-related permissions."""
    rows = [
        ("system:supplier:menu", "供应商管理", "MENU", "/system/suppliers", "SystemSuppliers", None, 92),
        ("system:supplier:detail", "查看供应商详情", "BUTTON", None, None, "system:supplier:menu", 1),
        ("system:supplier:create", "新增供应商", "BUTTON", None, None, "system:supplier:menu", 2),
        ("system:supplier:update", "编辑供应商", "BUTTON", None, None, "system:supplier:menu", 3),
        ("system:supplier:enable", "启用供应商", "BUTTON", None, None, "system:supplier:menu", 4),
        ("system:supplier:disable", "停用供应商", "BUTTON", None, None, "system:supplier:menu", 5),
        ("system:supplier-product:manage", "管理供应产品价格", "BUTTON", None, None, "system:supplier:menu", 6),
        ("finance:supplier-expense:menu", "供应商支出", "MENU", "/finance/payables/supplier-expenses", "FinanceSupplierExpenses", "finance:payable:menu", 4),
        ("finance:supplier-expense:detail", "查看供应商支出详情", "BUTTON", None, None, "finance:supplier-expense:menu", 1),
        ("finance:supplier-expense:pay", "确认供应商付款", "BUTTON", None, None, "finance:supplier-expense:menu", 2),
        ("finance:supplier-expense:export", "导出供应商支出", "BUTTON", None, None, "finance:supplier-expense:menu", 3),
        ("finance:supplier-refund-receivable:confirm", "确认供应商退款", "BUTTON", None, None, "finance:receivable:menu", 8),
        ("crm:c-deal:ledger-records", "查看订单流水", "BUTTON", None, None, "crm:c-deal:list", 8),
    ]
    for row in rows:
        _seed_permission(connection, *row)


def upgrade() -> None:
    """Add supplier management tables and order/refund linkage fields."""
    connection = op.get_bind()
    if not _table_exists(connection, "system_suppliers"):
        op.create_table(
            "system_suppliers",
            sa.Column("supplier_code", sa.String(length=64), nullable=False),
            sa.Column("supplier_name", sa.String(length=200), nullable=False),
            sa.Column("supplier_type", sa.String(length=32), nullable=False),
            sa.Column("unified_social_credit_code", sa.String(length=64), nullable=True),
            sa.Column("contact_name", sa.String(length=64), nullable=True),
            sa.Column("contact_phone", sa.String(length=32), nullable=True),
            sa.Column("address", sa.String(length=500), nullable=True),
            sa.Column("settlement_cycle", sa.String(length=32), nullable=True),
            sa.Column("payment_account_snapshot", sa.JSON(), nullable=True),
            sa.Column("qualification_files", sa.JSON(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("supplier_code", name="uq_system_suppliers_supplier_code"),
        )
    if not _table_exists(connection, "system_supplier_product_prices"):
        op.create_table(
            "system_supplier_product_prices",
            sa.Column("supplier_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=False),
            sa.Column("supply_price", sa.Numeric(18, 2), nullable=False),
            sa.Column("price_unit", sa.String(length=32), nullable=True),
            sa.Column("effective_start_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_end_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["supplier_id"], ["system_suppliers.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("supplier_id", "product_id", "effective_start_at", name="uq_system_supplier_product_prices_supplier_product_start"),
        )
    if not _table_exists(connection, "finance_supplier_expenses"):
        op.create_table(
            "finance_supplier_expenses",
            sa.Column("expense_no", sa.String(length=64), nullable=False),
            sa.Column("source_table", sa.String(length=64), nullable=False, server_default="c_orders"),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("order_id", sa.Integer(), nullable=True),
            sa.Column("order_no", sa.String(length=64), nullable=True),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("product_id", sa.Integer(), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("supplier_id", sa.Integer(), nullable=True),
            sa.Column("supplier_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("supplier_product_price_id", sa.Integer(), nullable=True),
            sa.Column("default_payable_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("actual_payable_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT"),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("processor_id", sa.Integer(), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["supplier_id"], ["system_suppliers.id"]),
            sa.ForeignKeyConstraint(["supplier_product_price_id"], ["system_supplier_product_prices.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("source_table", "source_id", name="uq_finance_supplier_expenses_source"),
        )
    indexes = [
        ("system_suppliers", "ix_system_suppliers_owner_id", ["owner_id"]),
        ("system_suppliers", "ix_system_suppliers_status", ["status"]),
        ("system_supplier_product_prices", "ix_system_supplier_product_prices_supplier_id", ["supplier_id"]),
        ("system_supplier_product_prices", "ix_system_supplier_product_prices_product_id", ["product_id"]),
        ("system_supplier_product_prices", "ix_system_supplier_product_prices_status", ["status"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_source_id", ["source_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_order_id", ["order_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_student_id", ["student_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_customer_id", ["customer_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_product_id", ["product_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_supplier_id", ["supplier_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_supplier_product_price_id", ["supplier_product_price_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_payment_status", ["payment_status"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_processor_id", ["processor_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_fund_ledger_id", ["fund_ledger_id"]),
        ("finance_supplier_expenses", "ix_finance_supplier_expenses_owner_id", ["owner_id"]),
    ]
    for table_name, index_name, columns in indexes:
        if not _index_exists(connection, table_name, index_name):
            op.create_index(index_name, table_name, columns)

    order_columns = [
        ("supplier_id", sa.Column("supplier_id", sa.Integer(), nullable=True)),
        ("supplier_product_price_id", sa.Column("supplier_product_price_id", sa.Integer(), nullable=True)),
        ("supplier_name_snapshot", sa.Column("supplier_name_snapshot", sa.String(length=200), nullable=True)),
        ("supplier_product_name_snapshot", sa.Column("supplier_product_name_snapshot", sa.String(length=200), nullable=True)),
        ("supplier_price_snapshot", sa.Column("supplier_price_snapshot", sa.Numeric(18, 2), nullable=True)),
        ("supplier_price_unit_snapshot", sa.Column("supplier_price_unit_snapshot", sa.String(length=32), nullable=True)),
        ("supplier_bound_at", sa.Column("supplier_bound_at", sa.DateTime(timezone=True), nullable=True)),
        ("supplier_bound_by", sa.Column("supplier_bound_by", sa.Integer(), nullable=True)),
    ]
    for column_name, column in order_columns:
        if not _column_exists(connection, "c_orders", column_name):
            op.add_column("c_orders", column)
    order_indexes = [
        ("ix_c_orders_supplier_id", ["supplier_id"]),
        ("ix_c_orders_supplier_product_price_id", ["supplier_product_price_id"]),
    ]
    for index_name, columns in order_indexes:
        if not _index_exists(connection, "c_orders", index_name):
            op.create_index(index_name, "c_orders", columns)
    if not _fk_exists(connection, "c_orders", "c_orders_supplier_id_fkey"):
        op.create_foreign_key("c_orders_supplier_id_fkey", "c_orders", "system_suppliers", ["supplier_id"], ["id"])
    if not _fk_exists(connection, "c_orders", "c_orders_supplier_product_price_id_fkey"):
        op.create_foreign_key("c_orders_supplier_product_price_id_fkey", "c_orders", "system_supplier_product_prices", ["supplier_product_price_id"], ["id"])

    refund_columns = [
        ("supplier_id", sa.Column("supplier_id", sa.Integer(), nullable=True)),
        ("supplier_name_snapshot", sa.Column("supplier_name_snapshot", sa.String(length=200), nullable=True)),
        ("supplier_expense_id", sa.Column("supplier_expense_id", sa.Integer(), nullable=True)),
        ("supplier_refund_receivable_id", sa.Column("supplier_refund_receivable_id", sa.Integer(), nullable=True)),
        ("supplier_price_snapshot", sa.Column("supplier_price_snapshot", sa.Numeric(18, 2), nullable=True)),
        ("supplier_refund_default_amount", sa.Column("supplier_refund_default_amount", sa.Numeric(18, 2), nullable=True)),
        ("supplier_refund_actual_amount", sa.Column("supplier_refund_actual_amount", sa.Numeric(18, 2), nullable=True)),
        ("supplier_refund_confirmed_at", sa.Column("supplier_refund_confirmed_at", sa.DateTime(timezone=True), nullable=True)),
        ("supplier_refund_processor_id", sa.Column("supplier_refund_processor_id", sa.Integer(), nullable=True)),
    ]
    for column_name, column in refund_columns:
        if not _column_exists(connection, "finance_refund_applications", column_name):
            op.add_column("finance_refund_applications", column)
    refund_indexes = [
        ("ix_finance_refund_applications_supplier_id", ["supplier_id"]),
        ("ix_finance_refund_applications_supplier_expense_id", ["supplier_expense_id"]),
        ("ix_finance_refund_applications_supplier_refund_receivable_id", ["supplier_refund_receivable_id"]),
    ]
    for index_name, columns in refund_indexes:
        if not _index_exists(connection, "finance_refund_applications", index_name):
            op.create_index(index_name, "finance_refund_applications", columns)
    if not _fk_exists(connection, "finance_refund_applications", "finance_refund_applications_supplier_id_fkey"):
        op.create_foreign_key("finance_refund_applications_supplier_id_fkey", "finance_refund_applications", "system_suppliers", ["supplier_id"], ["id"])
    if not _fk_exists(connection, "finance_refund_applications", "finance_refund_applications_supplier_expense_id_fkey"):
        op.create_foreign_key("finance_refund_applications_supplier_expense_id_fkey", "finance_refund_applications", "finance_supplier_expenses", ["supplier_expense_id"], ["id"])
    if not _fk_exists(connection, "finance_refund_applications", "finance_refund_applications_supplier_refund_receivable_id_fkey"):
        op.create_foreign_key(
            "finance_refund_applications_supplier_refund_receivable_id_fkey",
            "finance_refund_applications",
            "finance_receivables",
            ["supplier_refund_receivable_id"],
            ["id"],
        )

    _seed_permissions(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Rollback supplier management tables and linkage fields."""
    connection = op.get_bind()
    for fk_name in [
        "finance_refund_applications_supplier_refund_receivable_id_fkey",
        "finance_refund_applications_supplier_expense_id_fkey",
        "finance_refund_applications_supplier_id_fkey",
    ]:
        if _fk_exists(connection, "finance_refund_applications", fk_name):
            op.drop_constraint(fk_name, "finance_refund_applications", type_="foreignkey")
    for index_name in [
        "ix_finance_refund_applications_supplier_refund_receivable_id",
        "ix_finance_refund_applications_supplier_expense_id",
        "ix_finance_refund_applications_supplier_id",
    ]:
        if _index_exists(connection, "finance_refund_applications", index_name):
            op.drop_index(index_name, table_name="finance_refund_applications")
    for column_name in [
        "supplier_refund_processor_id",
        "supplier_refund_confirmed_at",
        "supplier_refund_actual_amount",
        "supplier_refund_default_amount",
        "supplier_price_snapshot",
        "supplier_refund_receivable_id",
        "supplier_expense_id",
        "supplier_name_snapshot",
        "supplier_id",
    ]:
        if _column_exists(connection, "finance_refund_applications", column_name):
            op.drop_column("finance_refund_applications", column_name)

    for fk_name in ["c_orders_supplier_product_price_id_fkey", "c_orders_supplier_id_fkey"]:
        if _fk_exists(connection, "c_orders", fk_name):
            op.drop_constraint(fk_name, "c_orders", type_="foreignkey")
    for index_name in ["ix_c_orders_supplier_product_price_id", "ix_c_orders_supplier_id"]:
        if _index_exists(connection, "c_orders", index_name):
            op.drop_index(index_name, table_name="c_orders")
    for column_name in [
        "supplier_bound_by",
        "supplier_bound_at",
        "supplier_price_unit_snapshot",
        "supplier_price_snapshot",
        "supplier_product_name_snapshot",
        "supplier_name_snapshot",
        "supplier_product_price_id",
        "supplier_id",
    ]:
        if _column_exists(connection, "c_orders", column_name):
            op.drop_column("c_orders", column_name)

    for table_name in ["finance_supplier_expenses", "system_supplier_product_prices", "system_suppliers"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
