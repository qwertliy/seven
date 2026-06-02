"""order product change and performance attribution

Revision ID: 20260528_0072
Revises: 20260528_0071
Create Date: 2026-05-28
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260528_0072"
down_revision = "20260528_0071"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_names: list[str]) -> None:
    """Apply centralized comments for new tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    inspector = sa.inspect(connection)
    for table_name in table_names:
        if not _table_exists(connection, table_name) or table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def upgrade() -> None:
    """Create order product change and performance attribution tables."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_order_product_change_applications"):
        op.create_table(
            "c_order_product_change_applications",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("source_product_id", sa.Integer(), nullable=True),
            sa.Column("source_product_name", sa.String(length=200), nullable=True),
            sa.Column("source_certificate_id", sa.Integer(), nullable=True),
            sa.Column("source_certificate_name", sa.String(length=200), nullable=True),
            sa.Column("target_product_id", sa.Integer(), nullable=False),
            sa.Column("target_product_name", sa.String(length=200), nullable=False),
            sa.Column("target_certificate_id", sa.Integer(), nullable=True),
            sa.Column("target_certificate_name", sa.String(length=200), nullable=True),
            sa.Column("source_fee_items_snapshot", sa.JSON(), nullable=True),
            sa.Column("target_fee_items_snapshot", sa.JSON(), nullable=True),
            sa.Column("fee_diff_items", sa.JSON(), nullable=True),
            sa.Column("source_total_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("target_total_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("total_diff_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("revenue_diff_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("commission_diff_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("refundable_diff_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("extra_payment_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("actual_refundable_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("blocked_refund_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("performance_base_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("internal_referrer_id", sa.Integer(), nullable=True),
            sa.Column("internal_referrer_name_snapshot", sa.String(length=100), nullable=True),
            sa.Column("internal_referrer_department_id", sa.Integer(), nullable=True),
            sa.Column("internal_referrer_department_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("special_approval_required", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("change_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("extra_payment_order_id", sa.Integer(), nullable=True),
            sa.Column("extra_fund_ledger_id", sa.Integer(), nullable=True),
            sa.Column("refund_application_id", sa.Integer(), nullable=True),
            sa.Column("payment_refund_id", sa.Integer(), nullable=True),
            sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("applied_by", sa.Integer(), nullable=True),
            sa.Column("change_reason", sa.Text(), nullable=False),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["extra_fund_ledger_id"], ["finance_fund_ledgers.id"]),
            sa.ForeignKeyConstraint(["extra_payment_order_id"], ["c_payment_orders.id"]),
            sa.ForeignKeyConstraint(["internal_referrer_id"], ["unified_users.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["refund_application_id"], ["finance_refund_applications.id"]),
            sa.ForeignKeyConstraint(["source_certificate_id"], ["certificates.id"]),
            sa.ForeignKeyConstraint(["source_product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["target_certificate_id"], ["certificates.id"]),
            sa.ForeignKeyConstraint(["target_product_id"], ["course_products.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("application_no", name="uq_c_order_product_change_applications_no"),
        )
        for column in (
            "order_id",
            "student_id",
            "customer_id",
            "source_product_id",
            "target_product_id",
            "internal_referrer_id",
            "approval_status",
            "change_status",
            "approval_instance_id",
            "extra_payment_order_id",
            "extra_fund_ledger_id",
            "refund_application_id",
            "payment_refund_id",
            "owner_id",
        ):
            op.create_index(f"ix_c_order_product_change_applications_{column}", "c_order_product_change_applications", [column])

    if not _table_exists(connection, "c_order_performance_attributions"):
        op.create_table(
            "c_order_performance_attributions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("attribution_no", sa.String(length=64), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("source_type", sa.String(length=32), nullable=False),
            sa.Column("source_id", sa.Integer(), nullable=False),
            sa.Column("source_no", sa.String(length=64), nullable=True),
            sa.Column("attribution_role", sa.String(length=32), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("user_name_snapshot", sa.String(length=100), nullable=True),
            sa.Column("department_id_snapshot", sa.Integer(), nullable=True),
            sa.Column("department_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("product_id", sa.Integer(), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("amount_base", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("signed_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("reversal_of_id", sa.Integer(), nullable=True),
            sa.Column("snapshot_json", sa.JSON(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("attribution_no", name="uq_c_order_performance_attributions_no"),
            sa.UniqueConstraint(
                "source_type",
                "source_id",
                "attribution_role",
                "user_id",
                "reversal_of_id",
                name="uq_c_order_performance_attributions_source_user",
            ),
        )
        for column in (
            "order_id",
            "student_id",
            "customer_id",
            "source_type",
            "source_id",
            "attribution_role",
            "user_id",
            "product_id",
            "effective_at",
            "status",
            "reversal_of_id",
            "owner_id",
        ):
            op.create_index(f"ix_c_order_performance_attributions_{column}", "c_order_performance_attributions", [column])

    _apply_comments(connection, ["c_order_product_change_applications", "c_order_performance_attributions"])


def downgrade() -> None:
    """Drop order product change and performance attribution tables."""
    connection = op.get_bind()
    if _table_exists(connection, "c_order_performance_attributions"):
        op.drop_table("c_order_performance_attributions")
    if _table_exists(connection, "c_order_product_change_applications"):
        op.drop_table("c_order_product_change_applications")
