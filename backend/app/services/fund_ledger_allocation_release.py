from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy.orm import Session

from app.models.business import COrder, FinanceFundLedger, FinanceFundLedgerAllocation


def _to_decimal(value: object | None) -> Decimal:
    """Convert a numeric value into a two-decimal Decimal."""
    return Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _sync_ledger_match_amounts(ledger: FinanceFundLedger, release_amount: Decimal, operator_id: int | None) -> None:
    """Return released allocation amount back to the source income ledger."""
    settled_amount = max(_to_decimal(ledger.settled_amount) - release_amount, Decimal("0.00"))
    ledger.settled_amount = float(settled_amount)
    ledger.unsettled_amount = float(max(_to_decimal(ledger.amount) - settled_amount, Decimal("0.00")))
    if settled_amount <= Decimal("0.00"):
        ledger.match_status = "UNMATCHED"
    elif _to_decimal(ledger.unsettled_amount) <= Decimal("0.00"):
        ledger.match_status = "MATCHED"
    else:
        ledger.match_status = "PARTIAL_MATCHED"
    ledger.updated_by = operator_id


def release_order_fund_ledger_allocations_after_refund(
    db: Session,
    order: COrder,
    refund_amount: object,
    operator_id: int | None,
) -> Decimal:
    """Release matched income ledger allocations after an order refund succeeds."""
    remaining = _to_decimal(refund_amount)
    if remaining <= Decimal("0.00"):
        return Decimal("0.00")
    allocations = (
        db.query(FinanceFundLedgerAllocation)
        .filter(
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.target_id == order.id,
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
        .order_by(FinanceFundLedgerAllocation.allocated_at.desc(), FinanceFundLedgerAllocation.id.desc())
        .all()
    )
    released = Decimal("0.00")
    for allocation in allocations:
        if remaining <= Decimal("0.00"):
            break
        allocation_amount = _to_decimal(allocation.allocated_amount)
        if allocation_amount <= Decimal("0.00"):
            continue
        release_amount = min(allocation_amount, remaining)
        ledger = (
            db.query(FinanceFundLedger)
            .filter(FinanceFundLedger.id == allocation.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False))
            .first()
        )
        if ledger is None:
            continue
        _sync_ledger_match_amounts(ledger, release_amount, operator_id)
        if release_amount >= allocation_amount:
            allocation.is_deleted = True
            allocation.allocated_amount = 0
        else:
            allocation.allocated_amount = float(allocation_amount - release_amount)
            allocation.ledger_unsettled_after = float(_to_decimal(ledger.unsettled_amount))
            allocation.target_outstanding_after = float(_to_decimal(allocation.target_outstanding_after) + release_amount)
        allocation.updated_by = operator_id
        db.add(ledger)
        db.add(allocation)
        released += release_amount
        remaining -= release_amount
    return released
