"""supplier expense applications

Revision ID: 20260527_0068
Revises: 20260526_0067
Create Date: 2026-05-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260527_0068"
down_revision = "20260526_0067"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether a table exists in the current database."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names()


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether a column exists in the current database."""
    inspector = sa.inspect(connection)
    return any(column["name"] == column_name for column in inspector.get_columns(table_name))


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether an index exists in the current database."""
    inspector = sa.inspect(connection)
    return any(index["name"] == index_name for index in inspector.get_indexes(table_name))


def _fk_exists(connection, table_name: str, fk_name: str) -> bool:
    """Return whether a foreign key exists in the current database."""
    inspector = sa.inspect(connection)
    return any(fk.get("name") == fk_name for fk in inspector.get_foreign_keys(table_name))


def _create_index_if_missing(connection, table_name: str, index_name: str, columns: list[str]) -> None:
    """Create an index when it does not already exist."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _add_column_if_missing(connection, table_name: str, column_name: str, column: sa.Column) -> None:
    """Add a column when it does not already exist."""
    if not _column_exists(connection, table_name, column_name):
        op.add_column(table_name, column)


def upgrade() -> None:
    """Create supplier account and supplier expense application structures."""
    connection = op.get_bind()
    if not _table_exists(connection, "system_supplier_payment_accounts"):
        op.create_table(
            "system_supplier_payment_accounts",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="更新时间"),
            sa.Column("supplier_id", sa.Integer(), nullable=False, comment="供应商ID"),
            sa.Column("account_name", sa.String(length=128), nullable=False, comment="户名"),
            sa.Column("taxpayer_no", sa.String(length=64), nullable=True, comment="纳税人识别号"),
            sa.Column("account_no", sa.String(length=128), nullable=False, comment="账户"),
            sa.Column("bank_name", sa.String(length=200), nullable=False, comment="开户行"),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否默认"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.ForeignKeyConstraint(["supplier_id"], ["system_suppliers.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="供应商收款账户表",
        )
    if not _table_exists(connection, "finance_supplier_expense_applications"):
        op.create_table(
            "finance_supplier_expense_applications",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="更新时间"),
            sa.Column("application_no", sa.String(length=64), nullable=False, comment="申请单号"),
            sa.Column("supplier_id", sa.Integer(), nullable=False, comment="供应商ID"),
            sa.Column("supplier_name_snapshot", sa.String(length=200), nullable=False, comment="供应商名称快照"),
            sa.Column("payee_account_id", sa.Integer(), nullable=True, comment="收款账户ID"),
            sa.Column("payee_account_snapshot", sa.JSON(), nullable=True, comment="收款账户快照"),
            sa.Column("order_count", sa.Integer(), nullable=False, server_default="0", comment="订单数量"),
            sa.Column("total_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="总金额"),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL", comment="审批状态"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True, comment="审批实例ID"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT", comment="付款状态"),
            sa.Column("owner_id", sa.Integer(), nullable=True, comment="负责人ID"),
            sa.Column("source_snapshot", sa.JSON(), nullable=True, comment="来源快照"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["payee_account_id"], ["system_supplier_payment_accounts.id"]),
            sa.ForeignKeyConstraint(["supplier_id"], ["system_suppliers.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("application_no", name="uq_finance_supplier_expense_applications_no"),
            comment="供应商支出申请表",
        )
    if not _table_exists(connection, "finance_supplier_expense_application_items"):
        op.create_table(
            "finance_supplier_expense_application_items",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True, comment="更新时间"),
            sa.Column("application_id", sa.Integer(), nullable=False, comment="申请单ID"),
            sa.Column("order_id", sa.Integer(), nullable=False, comment="订单ID"),
            sa.Column("order_no", sa.String(length=64), nullable=False, comment="订单编号"),
            sa.Column("student_id", sa.Integer(), nullable=True, comment="学员ID"),
            sa.Column("customer_id", sa.Integer(), nullable=True, comment="客户ID"),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True, comment="学员姓名快照"),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True, comment="手机号快照"),
            sa.Column("product_id", sa.Integer(), nullable=True, comment="产品ID"),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True, comment="产品名称快照"),
            sa.Column("supplier_product_price_id", sa.Integer(), nullable=True, comment="供应商产品价格ID"),
            sa.Column("default_payable_amount", sa.Numeric(18, 2), nullable=False, comment="默认应付金额"),
            sa.Column("actual_payable_amount", sa.Numeric(18, 2), nullable=False, comment="实际应付金额"),
            sa.Column("expense_id", sa.Integer(), nullable=True, comment="供应商支出ID"),
            sa.Column("source_snapshot", sa.JSON(), nullable=True, comment="来源快照"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.ForeignKeyConstraint(["application_id"], ["finance_supplier_expense_applications.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["expense_id"], ["finance_supplier_expenses.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["supplier_product_price_id"], ["system_supplier_product_prices.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="供应商支出申请明细表",
        )

    for table_name, index_name, columns in [
        ("system_supplier_payment_accounts", "ix_system_supplier_payment_accounts_supplier_id", ["supplier_id"]),
        ("system_supplier_payment_accounts", "ix_system_supplier_payment_accounts_status", ["status"]),
        ("system_supplier_payment_accounts", "ix_system_supplier_payment_accounts_is_default", ["is_default"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_supplier_id", ["supplier_id"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_payee_account_id", ["payee_account_id"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_approval_status", ["approval_status"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_approval_instance_id", ["approval_instance_id"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_payment_status", ["payment_status"]),
        ("finance_supplier_expense_applications", "ix_finance_supplier_expense_applications_owner_id", ["owner_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_application_id", ["application_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_order_id", ["order_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_student_id", ["student_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_customer_id", ["customer_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_product_id", ["product_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_supplier_product_price_id", ["supplier_product_price_id"]),
        ("finance_supplier_expense_application_items", "ix_finance_supplier_expense_application_items_expense_id", ["expense_id"]),
    ]:
        _create_index_if_missing(connection, table_name, index_name, columns)

    for column_name, column in [
        ("application_id", sa.Column("application_id", sa.Integer(), nullable=True, comment="申请单ID")),
        ("application_item_id", sa.Column("application_item_id", sa.Integer(), nullable=True, comment="申请明细ID")),
        ("payee_account_id", sa.Column("payee_account_id", sa.Integer(), nullable=True, comment="收款账户ID")),
        ("payee_account_snapshot", sa.Column("payee_account_snapshot", sa.JSON(), nullable=True, comment="收款账户快照")),
    ]:
        _add_column_if_missing(connection, "finance_supplier_expenses", column_name, column)

    for index_name, columns in [
        ("ix_finance_supplier_expenses_application_id", ["application_id"]),
        ("ix_finance_supplier_expenses_application_item_id", ["application_item_id"]),
        ("ix_finance_supplier_expenses_payee_account_id", ["payee_account_id"]),
    ]:
        _create_index_if_missing(connection, "finance_supplier_expenses", index_name, columns)

    for fk_name, source_columns, target_table in [
        ("finance_supplier_expenses_application_id_fkey", ["application_id"], "finance_supplier_expense_applications"),
        ("finance_supplier_expenses_application_item_id_fkey", ["application_item_id"], "finance_supplier_expense_application_items"),
        ("finance_supplier_expenses_payee_account_id_fkey", ["payee_account_id"], "system_supplier_payment_accounts"),
    ]:
        if not _fk_exists(connection, "finance_supplier_expenses", fk_name):
            op.create_foreign_key(fk_name, "finance_supplier_expenses", target_table, source_columns, ["id"])

    permission_rows = [
        ("system:supplier:payment-account:manage", "管理供应商收款账户", "BUTTON", None, None, "system:supplier:menu", 7),
        (
            "crm:c-deal:supplier-expense-apply",
            "申请供应商支出",
            "BUTTON",
            None,
            None,
            "crm:c-deal:list",
            8,
        ),
        (
            "finance:supplier-expense-application:menu",
            "供应商支出申请",
            "MENU",
            "/finance/payables/supplier-expense-applications",
            "FinanceSupplierExpenseApplications",
            "finance:payable:menu",
            4,
        ),
        (
            "finance:supplier-expense-application:detail",
            "查看供应商支出申请详情",
            "BUTTON",
            None,
            None,
            "finance:supplier-expense-application:menu",
            1,
        ),
        (
            "finance:supplier-expense-application:submit",
            "提交供应商支出审批",
            "BUTTON",
            None,
            None,
            "finance:supplier-expense-application:menu",
            2,
        ),
        ("system:supplier:orders", "查看供应商关联订单", "BUTTON", None, None, "system:supplier:menu", 8),
    ]
    for code, name, permission_type, route_path, component, parent_code, sort in permission_rows:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    code, name, permission_type, route_path, component, parent_code, sort,
                    status, is_deleted, created_at, updated_at
                )
                VALUES (
                    :code, :name, :permission_type, :route_path, :component, :parent_code, :sort,
                    'ACTIVE', FALSE, now(), now()
                )
                ON CONFLICT (code) DO UPDATE SET
                    name = EXCLUDED.name,
                    permission_type = EXCLUDED.permission_type,
                    route_path = EXCLUDED.route_path,
                    component = EXCLUDED.component,
                    parent_code = EXCLUDED.parent_code,
                    sort = EXCLUDED.sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_at = now()
                """
            ),
            {
                "code": code,
                "name": name,
                "permission_type": permission_type,
                "route_path": route_path,
                "component": component,
                "parent_code": parent_code,
                "sort": sort,
            },
        )


def downgrade() -> None:
    """Drop supplier expense application structures."""
    connection = op.get_bind()
    for fk_name in [
        "finance_supplier_expenses_payee_account_id_fkey",
        "finance_supplier_expenses_application_item_id_fkey",
        "finance_supplier_expenses_application_id_fkey",
    ]:
        if _fk_exists(connection, "finance_supplier_expenses", fk_name):
            op.drop_constraint(fk_name, "finance_supplier_expenses", type_="foreignkey")
    for index_name in [
        "ix_finance_supplier_expenses_payee_account_id",
        "ix_finance_supplier_expenses_application_item_id",
        "ix_finance_supplier_expenses_application_id",
    ]:
        if _index_exists(connection, "finance_supplier_expenses", index_name):
            op.drop_index(index_name, table_name="finance_supplier_expenses")
    for column_name in ["payee_account_snapshot", "payee_account_id", "application_item_id", "application_id"]:
        if _column_exists(connection, "finance_supplier_expenses", column_name):
            op.drop_column("finance_supplier_expenses", column_name)
    for table_name in [
        "finance_supplier_expense_application_items",
        "finance_supplier_expense_applications",
        "system_supplier_payment_accounts",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
