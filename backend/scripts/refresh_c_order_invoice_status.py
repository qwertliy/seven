"""Refresh C-order invoice statuses from current effective invoice amounts."""

from __future__ import annotations

import argparse
import json
from typing import Any

from app.db.session import SessionLocal
from app.models.business import COrder
from app.services.finance import _sync_order_invoice_status


def refresh_order_invoice_statuses(order_nos: list[str], *, apply: bool = False) -> list[dict[str, Any]]:
    """Recalculate invoice_status for selected C-orders and optionally persist the result."""
    normalized_order_nos = [item.strip() for item in order_nos if item.strip()]
    if not normalized_order_nos:
        raise ValueError("至少需要传入一个订单号")
    db = SessionLocal()
    try:
        rows = (
            db.query(COrder)
            .filter(COrder.order_no.in_(normalized_order_nos), COrder.is_deleted.is_(False))
            .order_by(COrder.id.asc())
            .all()
        )
        row_by_no = {row.order_no: row for row in rows}
        results: list[dict[str, Any]] = []
        for order_no in normalized_order_nos:
            order = row_by_no.get(order_no)
            if order is None:
                results.append({"orderNo": order_no, "status": "NOT_FOUND"})
                continue
            before_status = order.invoice_status
            _sync_order_invoice_status(db, order.id)
            db.flush()
            results.append({
                "orderNo": order.order_no,
                "orderId": order.id,
                "beforeInvoiceStatus": before_status,
                "afterInvoiceStatus": order.invoice_status,
                "changed": before_status != order.invoice_status,
            })
        if apply:
            db.commit()
        else:
            db.rollback()
        return results
    finally:
        db.close()


def main() -> None:
    """Run the command-line invoice status refresh utility."""
    parser = argparse.ArgumentParser(description="Refresh C-order invoice_status by order number.")
    parser.add_argument("order_nos", nargs="+", help="C-order numbers, for example DD032567")
    parser.add_argument("--apply", action="store_true", help="Persist changes. Omit for dry-run.")
    args = parser.parse_args()
    results = refresh_order_invoice_statuses(args.order_nos, apply=args.apply)
    print(json.dumps({"apply": args.apply, "items": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
