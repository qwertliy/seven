"""appraisal fee advance payment documents

Revision ID: 20260527_0070
Revises: 20260527_0069
Create Date: 2026-05-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260527_0070"
down_revision = "20260527_0069"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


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


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index if missing."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized comments for appraisal advance payment objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in [
        "finance_appraisal_fee_advance_payments",
        "finance_appraisal_fee_application_items",
        "c_payment_orders",
        "c_payment_records",
    ]:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if not _column_exists(connection, table_name, column.name) or not column.comment:
                continue
            connection.exec_driver_sql(
                f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
            )


def _seed_legacy_advance_documents(connection) -> None:
    """Copy legacy C-order advance payments into independent documents."""
    if not (_table_exists(connection, "c_orders") and _table_exists(connection, "finance_appraisal_fee_advance_payments")):
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO finance_appraisal_fee_advance_payments (
                advance_no, source_order_id, source_order_no, student_id, customer_id,
                student_name_snapshot, phone_snapshot, certificate_id, certificate_name,
                amount, paid_amount, payment_status, payout_status, payout_count, payout_limit,
                payment_order_id, payment_record_id, paid_at, owner_id, source_snapshot,
                is_deleted, created_by, updated_by, remark, created_at, updated_at
            )
            SELECT
                COALESCE('AFAP' || l.id::text, l.order_no) AS advance_no,
                s.id AS source_order_id,
                s.order_no AS source_order_no,
                COALESCE(s.student_id, l.student_id) AS student_id,
                l.customer_id,
                COALESCE(s.customer_name, l.customer_name) AS student_name_snapshot,
                COALESCE(s.phone, l.phone) AS phone_snapshot,
                COALESCE(s.certificate_id, l.certificate_id) AS certificate_id,
                COALESCE(s.certificate_name, l.certificate_name) AS certificate_name,
                l.amount,
                COALESCE(l.paid_amount, 0),
                CASE WHEN l.payment_status = 'PAID' THEN 'PAID' ELSE 'UNPAID' END AS payment_status,
                CASE WHEN l.payment_status = 'PAID' THEN 'PENDING_PAYOUT' ELSE 'WAIT_PAYMENT' END AS payout_status,
                0,
                1,
                po.id,
                pr.id,
                CASE WHEN l.paid_at IS NULL OR l.paid_at = '' THEN NULL ELSE l.paid_at::timestamptz END,
                l.owner_id,
                json_build_object('legacyOrderId', l.id, 'legacyOrderNo', l.order_no, 'sourceOrderNo', s.order_no),
                FALSE,
                l.created_by,
                l.updated_by,
                COALESCE(l.remark, '历史代缴鉴定费订单迁移'),
                l.created_at,
                l.updated_at
            FROM c_orders l
            JOIN c_orders s ON s.id = l.source_id
            LEFT JOIN LATERAL (
                SELECT id
                FROM c_payment_orders
                WHERE order_id = l.id
                ORDER BY id DESC
                LIMIT 1
            ) po ON TRUE
            LEFT JOIN LATERAL (
                SELECT id
                FROM c_payment_records
                WHERE order_id = l.id AND is_deleted = FALSE
                ORDER BY id DESC
                LIMIT 1
            ) pr ON TRUE
            WHERE (l.source_type = 'APPRAISAL_FEE_ADVANCE' OR l.student_order_type = 'APPRAISAL_FEE_PAYMENT')
              AND l.source_id IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM c_payment_records pr_check
                  WHERE pr_check.order_id = l.id AND pr_check.is_deleted = FALSE
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM finance_appraisal_fee_advance_payments a
                  WHERE a.source_snapshot->>'legacyOrderId' = l.id::text
                     OR a.advance_no = 'AFAP' || l.id::text
              )
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE c_payment_orders po
            SET target_type = 'APPRAISAL_FEE_ADVANCE',
                target_id = a.id,
                target_no = a.advance_no
            FROM finance_appraisal_fee_advance_payments a
            WHERE po.order_id = (a.source_snapshot->>'legacyOrderId')::int
              AND COALESCE(po.target_type, '') = ''
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE c_payment_records pr
            SET target_type = 'APPRAISAL_FEE_ADVANCE',
                target_id = a.id,
                target_no = a.advance_no
            FROM finance_appraisal_fee_advance_payments a
            WHERE pr.order_id = (a.source_snapshot->>'legacyOrderId')::int
              AND COALESCE(pr.target_type, '') = ''
            """
        )
    )


def upgrade() -> None:
    """Create independent appraisal advance payment documents."""
    connection = op.get_bind()

    for table_name in ["c_payment_orders", "c_payment_records"]:
        if _column_exists(connection, table_name, "order_id"):
            try:
                op.alter_column(table_name, "order_id", existing_type=sa.Integer(), nullable=True)
            except Exception:
                pass
        if table_name == "c_payment_records" and _column_exists(connection, table_name, "customer_id"):
            try:
                op.alter_column(table_name, "customer_id", existing_type=sa.Integer(), nullable=True)
            except Exception:
                pass
        for column in [
            sa.Column("target_type", sa.String(length=32), nullable=True),
            sa.Column("target_id", sa.Integer(), nullable=True),
            sa.Column("target_no", sa.String(length=64), nullable=True),
        ]:
            if not _column_exists(connection, table_name, column.name):
                op.add_column(table_name, column)

    if not _table_exists(connection, "finance_appraisal_fee_advance_payments"):
        op.create_table(
            "finance_appraisal_fee_advance_payments",
            sa.Column("advance_no", sa.String(length=64), nullable=False),
            sa.Column("source_order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False),
            sa.Column("source_order_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customers.id"), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=True),
            sa.Column("certificate_name", sa.String(length=200), nullable=True),
            sa.Column("exam_arrangement_id", sa.Integer(), sa.ForeignKey("education_exam_arrangements.id"), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="UNPAID"),
            sa.Column("payout_status", sa.String(length=32), nullable=False, server_default="WAIT_PAYMENT"),
            sa.Column("payout_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("payout_limit", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("payment_order_id", sa.Integer(), sa.ForeignKey("c_payment_orders.id"), nullable=True),
            sa.Column("payment_record_id", sa.Integer(), sa.ForeignKey("c_payment_records.id"), nullable=True),
            sa.Column("fund_ledger_id", sa.Integer(), sa.ForeignKey("finance_fund_ledgers.id"), nullable=True),
            sa.Column("last_appraisal_application_id", sa.Integer(), sa.ForeignKey("finance_appraisal_fee_applications.id"), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("advance_no", name="uq_finance_appraisal_fee_advance_payments_no"),
        )

    for column in [
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="ORDER_FEE_ITEM"),
        sa.Column("advance_payment_id", sa.Integer(), nullable=True),
    ]:
        if not _column_exists(connection, "finance_appraisal_fee_application_items", column.name):
            op.add_column("finance_appraisal_fee_application_items", column)
    if _column_exists(connection, "finance_appraisal_fee_application_items", "order_fee_item_id"):
        try:
            op.alter_column("finance_appraisal_fee_application_items", "order_fee_item_id", existing_type=sa.Integer(), nullable=True)
        except Exception:
            pass

    for index_name, table_name, columns in [
        ("ix_c_payment_orders_target_type", "c_payment_orders", ["target_type"]),
        ("ix_c_payment_orders_target_id", "c_payment_orders", ["target_id"]),
        ("ix_c_payment_records_target_type", "c_payment_records", ["target_type"]),
        ("ix_c_payment_records_target_id", "c_payment_records", ["target_id"]),
        ("ix_finance_appraisal_fee_advance_payments_source_order_id", "finance_appraisal_fee_advance_payments", ["source_order_id"]),
        ("ix_finance_appraisal_fee_advance_payments_student_id", "finance_appraisal_fee_advance_payments", ["student_id"]),
        ("ix_finance_appraisal_fee_advance_payments_customer_id", "finance_appraisal_fee_advance_payments", ["customer_id"]),
        ("ix_finance_appraisal_fee_advance_payments_certificate_id", "finance_appraisal_fee_advance_payments", ["certificate_id"]),
        ("ix_finance_appraisal_fee_advance_payments_exam_arrangement_id", "finance_appraisal_fee_advance_payments", ["exam_arrangement_id"]),
        ("ix_finance_appraisal_fee_advance_payments_payment_status", "finance_appraisal_fee_advance_payments", ["payment_status"]),
        ("ix_finance_appraisal_fee_advance_payments_payout_status", "finance_appraisal_fee_advance_payments", ["payout_status"]),
        ("ix_finance_appraisal_fee_advance_payments_owner_id", "finance_appraisal_fee_advance_payments", ["owner_id"]),
        ("ix_finance_appraisal_fee_application_items_source_type", "finance_appraisal_fee_application_items", ["source_type"]),
        ("ix_finance_appraisal_fee_application_items_advance_payment_id", "finance_appraisal_fee_application_items", ["advance_payment_id"]),
    ]:
        _create_index_if_missing(connection, index_name, table_name, columns)

    connection.execute(
        sa.text(
            """
            UPDATE c_payment_orders
            SET target_type = 'C_ORDER',
                target_id = order_id,
                target_no = o.order_no
            FROM c_orders o
            WHERE c_payment_orders.order_id = o.id
              AND c_payment_orders.target_type IS NULL
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE c_payment_records
            SET target_type = 'C_ORDER',
                target_id = order_id,
                target_no = o.order_no
            FROM c_orders o
            WHERE c_payment_records.order_id = o.id
              AND c_payment_records.target_type IS NULL
            """
        )
    )
    _seed_legacy_advance_documents(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Drop appraisal advance payment document structures."""
    for index_name in [
        "ix_finance_appraisal_fee_application_items_advance_payment_id",
        "ix_finance_appraisal_fee_application_items_source_type",
    ]:
        op.drop_index(index_name, table_name="finance_appraisal_fee_application_items")
    for column_name in ["advance_payment_id", "source_type"]:
        op.drop_column("finance_appraisal_fee_application_items", column_name)
    op.drop_table("finance_appraisal_fee_advance_payments")
    for table_name in ["c_payment_records", "c_payment_orders"]:
        for column_name in ["target_no", "target_id", "target_type"]:
            op.drop_column(table_name, column_name)
