"""backfill rebate pending ledgers

Revision ID: 20260526_0067
Revises: 20260526_0066
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260526_0067"
down_revision = "20260526_0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Backfill approved rebate applications into finance fund ledgers."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE finance_rebate_applications
            SET source_no = application_no
            WHERE (source_no IS NULL OR source_no = '')
              AND is_deleted = FALSE
            """
        )
    )
    connection.execute(
        sa.text(
            """
            INSERT INTO finance_fund_ledgers (
                created_at,
                updated_at,
                ledger_no,
                direction,
                amount,
                occurred_at,
                biz_type,
                source_table,
                source_id,
                source_no,
                counterparty_type,
                counterparty_id,
                counterparty_name,
                pay_method,
                pay_channel,
                account_name,
                match_status,
                confirm_status,
                settled_amount,
                unsettled_amount,
                owner_id,
                is_deleted,
                created_by,
                updated_by,
                remark
            )
            SELECT
                now(),
                now(),
                'FL' || to_char(now(), 'YYYYMMDDHH24MISS') || lpad(a.id::text, 6, '0'),
                'EXPENSE',
                a.rebate_amount,
                COALESCE(a.updated_at, a.created_at, now()),
                'REBATE_PAYMENT',
                'finance_rebate_applications',
                a.id,
                a.application_no,
                COALESCE(a.payee_type, 'CHANNEL'),
                a.payee_id,
                a.payee_name,
                'BANK_TRANSFER',
                'MANUAL',
                a.payee_name,
                CASE WHEN a.payment_status = 'PAID' THEN 'MATCHED' ELSE 'UNMATCHED' END,
                CASE WHEN a.payment_status = 'PAID' THEN 'CONFIRMED' ELSE 'PENDING' END,
                CASE WHEN a.payment_status = 'PAID' THEN a.rebate_amount ELSE 0 END,
                CASE WHEN a.payment_status = 'PAID' THEN 0 ELSE a.rebate_amount END,
                a.owner_id,
                FALSE,
                COALESCE(a.created_by, 1),
                COALESCE(a.updated_by, a.created_by, 1),
                CASE WHEN a.payment_status = 'PAID' THEN '返费付款，申请单号：' || a.application_no ELSE '返费待付款' END
            FROM finance_rebate_applications a
            WHERE a.approval_status = 'APPROVED'
              AND a.is_deleted = FALSE
              AND a.fund_ledger_id IS NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM finance_fund_ledgers l
                  WHERE l.source_table = 'finance_rebate_applications'
                    AND l.source_id = a.id
                    AND l.is_deleted = FALSE
              )
            """
        )
    )
    connection.execute(
        sa.text(
            """
            UPDATE finance_rebate_applications a
            SET fund_ledger_id = l.id
            FROM finance_fund_ledgers l
            WHERE l.source_table = 'finance_rebate_applications'
              AND l.source_id = a.id
              AND l.is_deleted = FALSE
              AND a.fund_ledger_id IS NULL
              AND a.is_deleted = FALSE
            """
        )
    )


def downgrade() -> None:
    """Leave generated rebate ledgers in place on downgrade."""
    return None
