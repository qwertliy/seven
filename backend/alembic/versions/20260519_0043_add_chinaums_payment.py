"""add chinaums payment tables and permissions

Revision ID: 20260519_0043
Revises: 20260518_0057
Create Date: 2026-05-19
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260519_0043"
down_revision = "20260518_0057"
branch_labels = None
depends_on = None


PAYMENT_PERMISSIONS = [
    ("crm:c-payment:detail", "收款详情", "BUTTON", None, None, "crm:c-payment:list", 3),
    ("crm:c-payment:refund", "退款", "BUTTON", None, None, "crm:c-payment:list", 4),
    ("crm:c-deal:pay-sync", "同步支付状态", "BUTTON", None, None, "crm:c-deal:list", 4),
]


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed Chinaums payment permissions and grant them to super admin."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PAYMENT_PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {"parent_id": parent_id, "type": permission_type, "code": code, "name": name, "path": path, "route_name": route_name, "sort": sort}
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', FALSE, 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            permission_id = existing_id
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


def _sql_literal(value: str | None) -> str:
    """Return one SQL literal for comment statements."""
    if value is None:
        return "NULL"
    return "'" + value.replace("'", "''") + "'"


def upgrade() -> None:
    """Create payment tables and seed permissions."""
    connection = op.get_bind()

    op.create_table(
        "c_payment_orders",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("payment_no", sa.String(length=64), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="CHINAUMS"),
        sa.Column("channel", sa.String(length=32), nullable=False, server_default="BILLS_QR"),
        sa.Column("bill_no", sa.String(length=64), nullable=False),
        sa.Column("bill_date", sa.String(length=32), nullable=False),
        sa.Column("qr_code_id", sa.String(length=64), nullable=False),
        sa.Column("bill_qrcode", sa.Text(), nullable=True),
        sa.Column("amount_cent", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="INIT"),
        sa.Column("expire_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notify_id", sa.String(length=64), nullable=True),
        sa.Column("seq_id", sa.String(length=64), nullable=True),
        sa.Column("pay_seq_id", sa.String(length=64), nullable=True),
        sa.Column("target_order_id", sa.String(length=64), nullable=True),
        sa.Column("target_sys", sa.String(length=32), nullable=True),
        sa.Column("request_payload", sa.JSON(), nullable=True),
        sa.Column("response_payload", sa.JSON(), nullable=True),
        sa.Column("notify_payload", sa.JSON(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.UniqueConstraint("payment_no", name="uq_c_payment_orders_payment_no"),
        sa.UniqueConstraint("bill_no", name="uq_c_payment_orders_bill_no"),
        sa.UniqueConstraint("qr_code_id", name="uq_c_payment_orders_qr_code_id"),
        sa.UniqueConstraint("notify_id", name="uq_c_payment_orders_notify_id"),
    )
    op.create_index("ix_c_payment_orders_order_id", "c_payment_orders", ["order_id"])
    op.create_index("ix_c_payment_orders_status", "c_payment_orders", ["status"])
    op.create_index("ix_c_payment_orders_expire_at", "c_payment_orders", ["expire_at"])

    op.create_table(
        "c_payment_notifications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("payment_order_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="CHINAUMS"),
        sa.Column("notify_id", sa.String(length=64), nullable=False),
        sa.Column("bill_no", sa.String(length=64), nullable=True),
        sa.Column("sign_valid", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("process_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("bill_status", sa.String(length=32), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["payment_order_id"], ["c_payment_orders.id"]),
        sa.UniqueConstraint("notify_id", name="uq_c_payment_notifications_notify_id"),
    )
    op.create_index("ix_c_payment_notifications_payment_order_id", "c_payment_notifications", ["payment_order_id"])
    op.create_index("ix_c_payment_notifications_bill_no", "c_payment_notifications", ["bill_no"])
    op.create_index("ix_c_payment_notifications_process_status", "c_payment_notifications", ["process_status"])

    op.create_table(
        "c_payment_refunds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("payment_order_id", sa.Integer(), nullable=False),
        sa.Column("refund_no", sa.String(length=64), nullable=False),
        sa.Column("refund_amount_cent", sa.Integer(), nullable=False),
        sa.Column("refund_status", sa.String(length=32), nullable=False, server_default="INIT"),
        sa.Column("refund_reason", sa.Text(), nullable=True),
        sa.Column("bill_no", sa.String(length=64), nullable=True),
        sa.Column("refund_bill_no", sa.String(length=64), nullable=True),
        sa.Column("request_payload", sa.JSON(), nullable=True),
        sa.Column("response_payload", sa.JSON(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["payment_order_id"], ["c_payment_orders.id"]),
        sa.UniqueConstraint("refund_no", name="uq_c_payment_refunds_refund_no"),
    )
    op.create_index("ix_c_payment_refunds_payment_order_id", "c_payment_refunds", ["payment_order_id"])
    op.create_index("ix_c_payment_refunds_refund_status", "c_payment_refunds", ["refund_status"])
    op.create_index("ix_c_payment_refunds_bill_no", "c_payment_refunds", ["bill_no"])

    apply_model_comments(Base.metadata)
    if connection.dialect.name == "postgresql":
        inspector = sa.inspect(connection)
        for table_name in ("c_payment_orders", "c_payment_notifications", "c_payment_refunds"):
            table = Base.metadata.tables[table_name]
            if table.comment:
                quoted_table = connection.dialect.identifier_preparer.quote(table_name)
                connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
            existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
            for column in table.columns:
                if column.name in existing_columns and column.comment:
                    quoted_table = connection.dialect.identifier_preparer.quote(table_name)
                    quoted_column = connection.dialect.identifier_preparer.quote(column.name)
                    connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")

    _seed_permissions(connection)


def downgrade() -> None:
    """Drop payment tables and disable permissions."""
    connection = op.get_bind()
    for index_name, table_name in [
        ("ix_c_payment_refunds_bill_no", "c_payment_refunds"),
        ("ix_c_payment_refunds_refund_status", "c_payment_refunds"),
        ("ix_c_payment_refunds_payment_order_id", "c_payment_refunds"),
        ("ix_c_payment_notifications_process_status", "c_payment_notifications"),
        ("ix_c_payment_notifications_bill_no", "c_payment_notifications"),
        ("ix_c_payment_notifications_payment_order_id", "c_payment_notifications"),
        ("ix_c_payment_orders_expire_at", "c_payment_orders"),
        ("ix_c_payment_orders_status", "c_payment_orders"),
        ("ix_c_payment_orders_order_id", "c_payment_orders"),
    ]:
        op.drop_index(index_name, table_name=table_name)

    op.drop_table("c_payment_refunds")
    op.drop_table("c_payment_notifications")
    op.drop_table("c_payment_orders")

    for code, *_ in PAYMENT_PERMISSIONS:
        connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1 WHERE code = :code"), {"code": code})
