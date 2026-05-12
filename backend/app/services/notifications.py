from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auth import UnifiedUser
from app.models.business import Notification, NotificationDeliveryLog
from app.services.feishu_approval import (
    ensure_feishu_response_success,
    find_feishu_user_identity,
    get_feishu_client,
    is_feishu_approval_enabled,
)
from lark_oapi.api.im.v1.model.create_message_request import CreateMessageRequest
from lark_oapi.api.im.v1.model.create_message_request_body import CreateMessageRequestBody
from lark_oapi.core import JSON as LarkJSON


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def create_notification(
    db: Session,
    *,
    message_type: str,
    title: str,
    content: str,
    receiver_id: int,
    sender_id: int | None = None,
    biz_type: str | None = None,
    biz_id: int | None = None,
    link_url: str | None = None,
    operator_id: int | None = None,
) -> Notification:
    """Create one site notification and delivery log."""
    notification = Notification(
        message_type=message_type,
        title=title,
        content=content,
        receiver_id=receiver_id,
        sender_id=sender_id,
        biz_type=biz_type,
        biz_id=biz_id,
        link_url=link_url,
        status="UNREAD",
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(notification)
    db.flush()
    db.add(
        NotificationDeliveryLog(
            notification_id=notification.id,
            channel="SITE",
            send_status="SUCCESS",
            receiver_id=receiver_id,
            payload={"title": title, "content": content},
            sent_at=_now(),
            retry_count=0,
        )
    )
    return notification


def send_feishu_notification(db: Session, notification: Notification) -> dict[str, Any]:
    """Send one existing notification to Feishu and record the delivery result."""
    if not is_feishu_approval_enabled():
        log = _create_delivery_log(
            notification,
            channel="FEISHU",
            send_status="SKIPPED",
            payload={"reason": "feishu_not_configured"},
        )
        db.add(log)
        return {"sent": False, "reason": "feishu_not_configured"}

    receive_open_id = find_feishu_user_identity(db, notification.receiver_id)
    if not receive_open_id:
        log = _create_delivery_log(
            notification,
            channel="FEISHU",
            send_status="SKIPPED",
            payload={"reason": "receiver_not_bound"},
        )
        db.add(log)
        return {"sent": False, "reason": "receiver_not_bound"}

    card_content = _build_feishu_notification_card(notification)
    payload = {
        "receiveId": receive_open_id,
        "msgType": "interactive",
        "content": card_content,
    }
    try:
        response = _send_feishu_interactive_message(
            receive_open_id=receive_open_id,
            content=card_content,
            uuid=f"notification-{notification.id}-{uuid4().hex}",
        )
    except Exception as exc:
        log = _create_delivery_log(
            notification,
            channel="FEISHU",
            send_status="FAILED",
            receiver_id=notification.receiver_id,
            external_receiver=receive_open_id,
            payload=payload,
            error_message=str(exc),
        )
        db.add(log)
        raise

    log = _create_delivery_log(
        notification,
        channel="FEISHU",
        send_status="SUCCESS",
        receiver_id=notification.receiver_id,
        external_receiver=receive_open_id,
        payload=payload,
        response=response,
        sent_at=_now(),
    )
    db.add(log)
    return {"sent": True, "response": response}


def list_notifications(
    db: Session,
    current_user: UnifiedUser,
    status: str | None = None,
    message_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List notifications for current user."""
    query = db.query(Notification).filter(Notification.receiver_id == current_user.id, Notification.is_deleted.is_(False))
    if status:
        query = query.filter(Notification.status == status)
    if message_type:
        query = query.filter(Notification.message_type == message_type)
    total = query.count()
    rows = query.order_by(Notification.created_at.desc(), Notification.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_notification(row) for row in rows], total


def unread_notification_count(db: Session, current_user: UnifiedUser) -> int:
    """Return unread notification count for current user."""
    return db.query(Notification.id).filter(
        Notification.receiver_id == current_user.id,
        Notification.status == "UNREAD",
        Notification.is_deleted.is_(False),
    ).count()


def mark_notification_read(db: Session, notification_id: int, current_user: UnifiedUser) -> dict:
    """Mark one notification as read."""
    item = db.query(Notification).filter(Notification.id == notification_id, Notification.receiver_id == current_user.id, Notification.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("NOTIFICATION-NOT_FOUND-001", "通知不存在", 404)
    item.status = "READ"
    item.read_at = _now()
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    return serialize_notification(item)


def mark_all_notifications_read(db: Session, current_user: UnifiedUser) -> dict:
    """Mark all current user's notifications as read."""
    now = _now()
    count = db.query(Notification).filter(
        Notification.receiver_id == current_user.id,
        Notification.status == "UNREAD",
        Notification.is_deleted.is_(False),
    ).update({"status": "READ", "read_at": now, "updated_by": current_user.id}, synchronize_session=False)
    db.commit()
    return {"updated": count}


def serialize_notification(item: Notification) -> dict:
    """Serialize one notification."""
    return {
        "id": item.id,
        "messageType": item.message_type,
        "title": item.title,
        "content": item.content,
        "receiverId": item.receiver_id,
        "senderId": item.sender_id,
        "bizType": item.biz_type,
        "bizId": item.biz_id,
        "linkUrl": item.link_url,
        "status": item.status,
        "readAt": _serialize_timestamp(item.read_at),
        "createdAt": _serialize_timestamp(item.created_at),
    }


def _create_delivery_log(
    notification: Notification,
    *,
    channel: str,
    send_status: str,
    receiver_id: int | None = None,
    external_receiver: str | None = None,
    payload: dict[str, Any] | None = None,
    response: dict[str, Any] | None = None,
    error_message: str | None = None,
    sent_at: datetime | None = None,
) -> NotificationDeliveryLog:
    """Build one notification delivery log row."""
    return NotificationDeliveryLog(
        notification_id=notification.id,
        channel=channel,
        send_status=send_status,
        receiver_id=receiver_id or notification.receiver_id,
        external_receiver=external_receiver,
        payload=payload,
        response=response,
        error_message=error_message,
        sent_at=sent_at,
        retry_count=0,
    )


def _build_feishu_notification_card(notification: Notification) -> str:
    """Build one simple Feishu interactive card JSON for a site notification."""
    elements: list[dict[str, Any]] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": notification.content,
            },
        }
    ]
    if notification.link_url:
        elements.append(
            {
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "查看详情"},
                        "type": "primary",
                        "url": notification.link_url,
                    }
                ],
            }
        )
    return json.dumps(
        {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {"tag": "plain_text", "content": notification.title},
            },
            "elements": elements,
        },
        ensure_ascii=False,
    )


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


def _send_feishu_interactive_message(
    *,
    receive_open_id: str,
    content: str,
    uuid: str,
) -> dict[str, Any]:
    """Send one Feishu interactive message to a user."""
    request = (
        CreateMessageRequest.builder()
        .receive_id_type("open_id")
        .request_body(
            CreateMessageRequestBody.builder()
            .receive_id(receive_open_id)
            .msg_type("interactive")
            .content(content)
            .uuid(uuid)
            .build()
        )
        .build()
    )
    try:
        response = get_feishu_client().im.v1.message.create(request)
    except Exception as exc:  # pragma: no cover - depends on remote SDK/runtime failures.
        raise AppError("FEISHU-MESSAGE-003", "飞书消息发送失败", 502, {"message": str(exc)}) from exc
    ensure_feishu_response_success(
        response,
        http_error_code="FEISHU-MESSAGE-003",
        business_error_code="FEISHU-MESSAGE-004",
        http_error_message="飞书消息发送失败",
        business_error_message="飞书消息发送失败",
    )
    return _serialize_lark_model(response.data) or {}
