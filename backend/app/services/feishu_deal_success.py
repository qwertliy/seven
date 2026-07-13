from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.auth import UnifiedUser
from app.models.business import COrder, FeishuDealSuccessNotification
from app.models.product import CourseProduct
from app.services.feishu_approval import ensure_feishu_response_success, get_feishu_client, is_feishu_approval_enabled
from lark_oapi.api.im.v1.model.create_message_request import CreateMessageRequest
from lark_oapi.api.im.v1.model.create_message_request_body import CreateMessageRequestBody
from lark_oapi.core import JSON as LarkJSON


DEAL_SUCCESS_EVENT_PREFIX = "c_order_deal_success"
TRIGGER_ONLINE_PAYMENT_PAID = "ONLINE_PAYMENT_PAID"
TRIGGER_BANK_TRANSFER_PAID = "BANK_TRANSFER_PAID"
TRIGGER_SERVICE_FIRST_APPROVED = "SERVICE_FIRST_APPROVED"


def notify_c_order_deal_success(
    db: Session,
    order: COrder,
    *,
    trigger_scene: str,
    operator: UnifiedUser | None = None,
) -> dict[str, Any]:
    """Send one idempotent Feishu group card for a successful C-order deal."""
    if not _is_product_purchase_order(order):
        return {"sent": False, "reason": "non_product_order"}

    settings = get_settings()
    event_key = _event_key(order.id)
    existing = _existing_log(db, event_key)
    if existing is not None:
        return {"sent": False, "reason": "already_recorded", "logId": existing.id}

    log = FeishuDealSuccessNotification(
        order_id=order.id,
        order_no=order.order_no,
        event_key=event_key,
        trigger_scene=trigger_scene,
        chat_id=settings.feishu_deal_success_chat_id,
        template_id=settings.feishu_deal_success_template_id,
        template_version=settings.feishu_deal_success_template_version,
        send_status="PENDING",
        created_by=operator.id if operator else (order.updated_by or order.created_by),
        updated_by=operator.id if operator else (order.updated_by or order.created_by),
    )
    savepoint = db.begin_nested()
    try:
        db.add(log)
        db.flush()
        savepoint.commit()
    except IntegrityError:
        savepoint.rollback()
        existing_after_conflict = _existing_log(db, event_key)
        return {"sent": False, "reason": "already_recorded", "logId": existing_after_conflict.id if existing_after_conflict else None}

    payload = _build_deal_success_template_payload(db, order, settings)
    log.payload = payload

    if not settings.feishu_deal_success_enabled:
        log.send_status = "SKIPPED"
        log.error_message = "feishu_deal_success_disabled"
        db.add(log)
        db.flush()
        return {"sent": False, "reason": "disabled", "logId": log.id}

    if not is_feishu_approval_enabled():
        log.send_status = "SKIPPED"
        log.error_message = "feishu_not_configured"
        db.add(log)
        db.flush()
        return {"sent": False, "reason": "feishu_not_configured", "logId": log.id}

    if not settings.feishu_deal_success_chat_id.strip():
        log.send_status = "SKIPPED"
        log.error_message = "feishu_deal_success_chat_id_empty"
        db.add(log)
        db.flush()
        return {"sent": False, "reason": "chat_id_empty", "logId": log.id}

    try:
        response = _send_feishu_group_interactive_message(
            chat_id=settings.feishu_deal_success_chat_id.strip(),
            content=json.dumps(payload, ensure_ascii=False),
            uuid=_message_uuid(event_key),
        )
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        log.send_status = "FAILED"
        log.error_message = str(exc)
        if isinstance(exc, AppError) and exc.details:
            log.response = exc.details
        db.add(log)
        db.flush()
        return {"sent": False, "reason": "send_failed", "logId": log.id, "error": str(exc)}

    log.send_status = "SUCCESS"
    log.response = response
    log.sent_at = datetime.now(UTC)
    db.add(log)
    db.flush()
    return {"sent": True, "logId": log.id, "response": response}


def _is_product_purchase_order(order: COrder) -> bool:
    """Return whether one order is a normal product purchase that can send deal success cards."""
    if not order.product_id:
        return False
    return order.source_type not in {"SKU_SINGLE_PURCHASE"}


def _event_key(order_id: int) -> str:
    """Build the idempotency key for a C-order deal success notification."""
    return f"{DEAL_SUCCESS_EVENT_PREFIX}:{order_id}"


def _message_uuid(event_key: str) -> str:
    """Build one Feishu-safe uuid string under 50 chars."""
    digest = hashlib.sha1(event_key.encode("utf-8")).hexdigest()[:16]
    return f"deal-{digest}"


def _existing_log(db: Session, event_key: str) -> FeishuDealSuccessNotification | None:
    """Return an existing notification log for one event."""
    return (
        db.query(FeishuDealSuccessNotification)
        .filter(FeishuDealSuccessNotification.event_key == event_key)
        .first()
    )


def _build_deal_success_template_payload(db: Session, order: COrder, settings: Any) -> dict[str, Any]:
    """Build the Feishu template card payload for a successful C-order deal."""
    return {
        "type": "template",
        "data": {
            "template_id": settings.feishu_deal_success_template_id,
            "template_version_name": settings.feishu_deal_success_template_version,
            "template_variable": {
                "username": _resolve_deal_owner_name(db, order),
                "amount": _format_money(_resolve_product_sale_price(db, order)),
                "product": order.product_name or order.course_name or order.certificate_name or order.order_no,
            },
        },
    }


def _resolve_deal_owner_name(db: Session, order: COrder) -> str:
    """Resolve the display name used by the Feishu deal success card."""
    user_id = order.owner_id or order.created_by
    if user_id:
        user = db.query(UnifiedUser).filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False)).first()
        if user is not None:
            return user.real_name or user.username or order.customer_name
    return order.customer_name


def _resolve_product_sale_price(db: Session, order: COrder) -> object | None:
    """Resolve the product sale price for the Feishu deal success card."""
    if order.product_id:
        product = (
            db.query(CourseProduct.sale_price)
            .filter(CourseProduct.id == order.product_id, CourseProduct.is_deleted.is_(False))
            .first()
        )
        if product is not None and product.sale_price is not None:
            return product.sale_price
    return order.amount


def _format_money(value: object | None) -> str:
    """Format one money value with two decimals for Feishu cards."""
    money = Decimal(str(value or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{money:.2f}"


def _serialize_lark_model(value: Any) -> Any:
    """Convert one SDK model object into serializable data."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool, list, dict)):
        return value
    payload = LarkJSON.marshal(value)
    if not payload:
        return None
    return json.loads(payload)


def _send_feishu_group_interactive_message(*, chat_id: str, content: str, uuid: str) -> dict[str, Any]:
    """Send one interactive message to a Feishu group chat."""
    request = (
        CreateMessageRequest.builder()
        .receive_id_type("chat_id")
        .request_body(
            CreateMessageRequestBody.builder()
            .receive_id(chat_id)
            .msg_type("interactive")
            .content(content)
            .uuid(uuid)
            .build()
        )
        .build()
    )
    response = get_feishu_client().im.v1.message.create(request)
    ensure_feishu_response_success(
        response,
        http_error_code="FEISHU-DEAL-SUCCESS-003",
        business_error_code="FEISHU-DEAL-SUCCESS-004",
        http_error_message="飞书成交喜报发送失败",
        business_error_message="飞书成交喜报发送失败",
    )
    return _serialize_lark_model(response.data) or {}
