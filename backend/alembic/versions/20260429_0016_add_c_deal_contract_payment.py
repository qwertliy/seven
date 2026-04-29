"""add c-end deal contract payment tables

Revision ID: 20260429_0016
Revises: 20260427_0015
Create Date: 2026-04-29 10:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260429_0016"
down_revision = "20260427_0015"
branch_labels = None
depends_on = None


C_DEAL_PERMISSIONS = [
    ("crm:c-deal", "成交管理", "MENU", None, None, None, 13),
    ("crm:c-deal:list", "成交列表", "MENU", "/crm/deals", "CrmCDealList", "crm:c-deal", 1),
    ("crm:c-contract:list", "合同管理", "MENU", "/crm/c-contracts", "CrmCContractList", "crm:c-deal", 2),
    ("crm:c-payment:list", "收款记录", "MENU", "/crm/c-payments", "CrmCPaymentList", "crm:c-deal", 3),
    ("crm:c-deal:create", "确认成交", "BUTTON", None, None, "crm:c-deal:list", 1),
    ("crm:c-deal:export", "导出成交", "BUTTON", None, None, "crm:c-deal:list", 2),
    ("crm:c-contract:submit-approval", "提交审批", "BUTTON", None, None, "crm:c-contract:list", 1),
    ("crm:c-contract:sign", "电子签署", "BUTTON", None, None, "crm:c-contract:list", 2),
    ("crm:c-contract:template", "查看合同模板", "BUTTON", None, None, "crm:c-contract:list", 3),
    ("crm:c-contract:template:update", "编辑合同模板", "BUTTON", None, None, "crm:c-contract:list", 4),
    ("crm:c-payment:create", "登记收款", "BUTTON", None, None, "crm:c-payment:list", 1),
    ("crm:c-payment:export", "导出收款", "BUTTON", None, None, "crm:c-payment:list", 2),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether the target table exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether the target index exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch a non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed C-end deal permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in C_DEAL_PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "code": code,
            "name": name,
            "type": permission_type,
            "path": path,
            "route_name": route_name,
            "parent_id": parent_id,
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


def _create_index_if_missing(connection, table_name: str, index_name: str, columns: list[str]) -> None:
    """Create one index when it is missing."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def upgrade() -> None:
    """Create C-end deal tables and seed related permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_contract_templates"):
        op.create_table(
            "c_contract_templates",
            sa.Column("template_code", sa.String(length=64), nullable=False),
            sa.Column("template_name", sa.String(length=128), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("template_code"),
        )

    if not _table_exists(connection, "c_orders"):
        op.create_table(
            "c_orders",
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("lead_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("customer_name", sa.String(length=128), nullable=False),
            sa.Column("phone", sa.String(length=32), nullable=True),
            sa.Column("product_name", sa.String(length=200), nullable=False),
            sa.Column("course_name", sa.String(length=200), nullable=True),
            sa.Column("certificate_type", sa.String(length=128), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="UNPAID"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING_PAY"),
            sa.Column("source_type", sa.String(length=32), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"]),
            sa.UniqueConstraint("order_no"),
        )
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_customer_id", ["customer_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_lead_id", ["lead_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_owner_id", ["owner_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_phone", ["phone"])

    if not _table_exists(connection, "c_contracts"):
        op.create_table(
            "c_contracts",
            sa.Column("contract_no", sa.String(length=64), nullable=False),
            sa.Column("contract_name", sa.String(length=200), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("lead_id", sa.Integer(), nullable=True),
            sa.Column("template_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("standard_amount", sa.Numeric(18, 2), nullable=True),
            sa.Column("has_special_terms", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("special_terms", sa.Text(), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("sign_method", sa.String(length=32), nullable=False, server_default="E_SIGN"),
            sa.Column("sign_status", sa.String(length=32), nullable=False, server_default="UNSIGNED"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("approved_at", sa.String(length=64), nullable=True),
            sa.Column("signed_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"]),
            sa.ForeignKeyConstraint(["template_id"], ["c_contract_templates.id"]),
            sa.UniqueConstraint("contract_no"),
        )
    _create_index_if_missing(connection, "c_contracts", "ix_c_contracts_order_id", ["order_id"])
    _create_index_if_missing(connection, "c_contracts", "ix_c_contracts_customer_id", ["customer_id"])
    _create_index_if_missing(connection, "c_contracts", "ix_c_contracts_lead_id", ["lead_id"])
    _create_index_if_missing(connection, "c_contracts", "ix_c_contracts_owner_id", ["owner_id"])

    if not _table_exists(connection, "c_payment_records"):
        op.create_table(
            "c_payment_records",
            sa.Column("payment_no", sa.String(length=64), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("contract_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("pay_method", sa.String(length=32), nullable=True),
            sa.Column("transaction_no", sa.String(length=128), nullable=True),
            sa.Column("paid_at", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PAID"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
            sa.UniqueConstraint("payment_no"),
        )
    _create_index_if_missing(connection, "c_payment_records", "ix_c_payment_records_order_id", ["order_id"])
    _create_index_if_missing(connection, "c_payment_records", "ix_c_payment_records_customer_id", ["customer_id"])
    _create_index_if_missing(connection, "c_payment_records", "ix_c_payment_records_contract_id", ["contract_id"])
    _create_index_if_missing(connection, "c_payment_records", "ix_c_payment_records_owner_id", ["owner_id"])

    _seed_permissions(connection)


def downgrade() -> None:
    """Drop C-end deal tables and remove related permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(C_DEAL_PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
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
    for table_name in ["c_payment_records", "c_contracts", "c_orders", "c_contract_templates"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
