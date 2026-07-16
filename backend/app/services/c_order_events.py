from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.business import COrder, COrderEvent


def order_event_snapshot(order: COrder) -> dict[str, Any]:
    """Build the compact order snapshot stored on each order event."""
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "customerId": order.customer_id,
        "customerName": order.customer_name,
        "phone": order.phone,
        "productId": order.product_id,
        "productName": order.product_name,
        "certificateId": order.certificate_id,
        "certificateName": order.certificate_name,
        "amount": float(order.amount or 0),
        "paidAmount": float(order.paid_amount or 0),
        "unpaidAmount": float(order.unpaid_amount or 0),
        "refundedAmount": float(order.refunded_amount or 0),
        "status": order.status,
        "paymentStatus": order.payment_status,
        "refundStatus": order.refund_status,
        "orderEffectStatus": order.order_effect_status,
        "orderEffectReason": order.order_effect_reason,
        "paidAt": order.paid_at,
        "canceledAt": order.canceled_at.isoformat() if order.canceled_at else None,
        "cancelReason": order.cancel_reason,
    }


def order_status_snapshot(order: COrder) -> dict[str, Any]:
    """Return only mutable order status fields for event before/after comparisons."""
    return {
        "status": order.status,
        "paymentStatus": order.payment_status,
        "refundStatus": order.refund_status,
        "orderEffectStatus": order.order_effect_status,
        "orderEffectReason": order.order_effect_reason,
        "paidAmount": float(order.paid_amount or 0),
        "unpaidAmount": float(order.unpaid_amount or 0),
        "refundedAmount": float(order.refunded_amount or 0),
        "paidAt": order.paid_at,
        "canceledAt": order.canceled_at.isoformat() if order.canceled_at else None,
        "cancelReason": order.cancel_reason,
    }


def _operator_type(operator: UnifiedUser | None, source: str | None) -> str:
    """Resolve the event operator type."""
    if operator is not None:
        return "ADMIN"
    if source and source.upper() in {"PAYMENT_CALLBACK", "SCHEDULER", "SYSTEM"}:
        return "SYSTEM"
    return "SYSTEM"


def record_c_order_event(
    db: Session,
    order: COrder,
    *,
    event_type: str,
    title: str,
    content: str | None = None,
    before: dict[str, Any] | None = None,
    operator: UnifiedUser | None = None,
    operator_type: str | None = None,
    operator_id: int | None = None,
    operator_name: str | None = None,
    source: str | None = None,
    source_table: str | None = None,
    source_id: int | None = None,
    source_no: str | None = None,
    change_summary: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
) -> COrderEvent:
    """Append one business event to an order timeline."""
    after = order_status_snapshot(order)
    before = before or {}
    event = COrderEvent(
        order_id=order.id,
        order_no=order.order_no,
        student_id=order.student_id,
        customer_id=order.customer_id,
        event_type=event_type,
        title=title,
        content=content,
        from_status=before.get("status"),
        to_status=after.get("status"),
        from_payment_status=before.get("paymentStatus"),
        to_payment_status=after.get("paymentStatus"),
        from_refund_status=before.get("refundStatus"),
        to_refund_status=after.get("refundStatus"),
        operator_type=operator_type or _operator_type(operator, source),
        operator_id=operator.id if operator else operator_id,
        operator_name=(operator.real_name or operator.username) if operator else operator_name,
        source=source,
        source_table=source_table,
        source_id=source_id,
        source_no=source_no,
        change_summary=change_summary or {"before": before, "after": after},
        snapshot=order_event_snapshot(order),
        occurred_at=occurred_at or datetime.now(UTC),
    )
    db.add(event)
    return event


def serialize_c_order_event(event: COrderEvent) -> dict[str, Any]:
    """Serialize one order event for APIs."""
    return {
        "id": event.id,
        "eventType": event.event_type,
        "title": event.title,
        "content": event.content,
        "time": event.occurred_at.isoformat() if event.occurred_at else None,
        "operatorType": event.operator_type,
        "operatorName": event.operator_name,
        "source": event.source,
    }


def list_c_order_events(db: Session, order_id: int, limit: int = 50) -> list[dict[str, Any]]:
    """Return latest order timeline events in reverse chronological order."""
    rows = (
        db.query(COrderEvent)
        .filter(COrderEvent.order_id == order_id, COrderEvent.is_deleted.is_(False))
        .order_by(COrderEvent.occurred_at.desc(), COrderEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [serialize_c_order_event(item) for item in rows]
