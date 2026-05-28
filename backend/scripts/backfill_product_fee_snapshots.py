from __future__ import annotations

import argparse
import json

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.db.session import SessionLocal


def backfill_product_fee_snapshots(dry_run: bool = False) -> dict[str, int]:
    """Backfill default product fee components and order fee snapshots."""
    db = SessionLocal()
    try:
        created_product_fees = db.execute(
            sa.text(
                """
                INSERT INTO course_product_fee_components (
                    product_id, component_code, component_name, component_type, amount,
                    pricing_mode, revenue_included, commission_included, refundable,
                    payable_required, payable_type, sort, status, is_deleted,
                    created_by, updated_by, remark, created_at, updated_at
                )
                SELECT
                    p.id,
                    'FJ' || lpad((p.id % 1000000)::text, 6, '0'),
                    '培训费',
                    'COURSE_FEE',
                    p.sale_price,
                    CASE WHEN p.is_agreement_price THEN 'MANUAL' ELSE 'FIXED' END,
                    TRUE,
                    TRUE,
                    TRUE,
                    FALSE,
                    'NONE',
                    0,
                    'ACTIVE',
                    FALSE,
                    p.created_by,
                    p.updated_by,
                    '历史产品默认费用构成回填',
                    now(),
                    now()
                FROM course_products p
                WHERE p.is_deleted = FALSE
                  AND NOT EXISTS (
                      SELECT 1
                      FROM course_product_fee_components f
                      WHERE f.product_id = p.id
                        AND f.is_deleted = FALSE
                  )
                """
            )
        ).rowcount
        created_order_fees = db.execute(
            sa.text(
                """
                INSERT INTO c_order_fee_items (
                    order_id, product_id, source_component_id, component_code,
                    component_name, component_type, amount, paid_amount, refunded_amount,
                    revenue_included, commission_included, refundable, payable_required,
                    payable_type, payable_status, owner_id, is_deleted, created_by,
                    updated_by, remark, snapshot_json, created_at, updated_at
                )
                SELECT
                    o.id,
                    o.product_id,
                    NULL,
                    'OF' || lpad((o.id % 1000000)::text, 6, '0'),
                    '培训费',
                    'COURSE_FEE',
                    o.amount,
                    COALESCE(o.paid_amount, 0),
                    COALESCE(o.refunded_amount, 0),
                    TRUE,
                    TRUE,
                    TRUE,
                    FALSE,
                    'NONE',
                    'NONE',
                    o.owner_id,
                    FALSE,
                    o.created_by,
                    o.updated_by,
                    '历史订单默认费用快照回填',
                    json_build_object('source', 'historicalBackfill', 'orderAmount', o.amount::text),
                    now(),
                    now()
                FROM c_orders o
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM c_order_fee_items f
                    WHERE f.order_id = o.id
                      AND f.is_deleted = FALSE
                )
                """
            )
        ).rowcount
        updated_orders = db.execute(
            sa.text(
                """
                UPDATE c_orders
                SET revenue_amount = amount,
                    commission_base_amount = amount
                WHERE COALESCE(revenue_amount, 0) <> COALESCE(amount, 0)
                   OR COALESCE(commission_base_amount, 0) <> COALESCE(amount, 0)
                """
            )
        ).rowcount

        result = {
            "createdProductFees": created_product_fees,
            "createdOrderFees": created_order_fees,
            "updatedOrders": updated_orders,
        }
        if dry_run:
            db.rollback()
        else:
            db.commit()
        return result
    finally:
        db.close()


def main() -> None:
    """Run the product fee snapshot backfill script."""
    parser = argparse.ArgumentParser(description="Backfill product fee components and C-order fee snapshots")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without committing")
    args = parser.parse_args()
    print(json.dumps(backfill_product_fee_snapshots(dry_run=args.dry_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
