from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import Notification, NotificationDeliveryLog, OperationNotification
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


OPERATION_NOTIFICATION_BIZ_TYPE = "operation_notification"
OPERATION_NOTIFICATION_TYPES = {"EXAM", "COURSE", "SYSTEM", "MARKETING", "REMINDER"}
OPERATION_NOTIFICATION_TARGETS = {"ALL_USERS", "SPECIFIED_USERS"}
CHINA_TZ = ZoneInfo("Asia/Shanghai")


def _clean_text(value: str | None) -> str:
    """Return one trimmed text value."""
    return (value or "").strip()


def _operation_notice_no(record_id: int, now: datetime | None = None) -> str:
    """Generate a readable operation notification number from its database id."""
    current = now or _now()
    return f"N{current.astimezone(CHINA_TZ).strftime('%Y%m%d')}{record_id:08d}"


def _validate_operation_notification_payload(
    db: Session,
    *,
    message_type: str,
    target_type: str,
    target_user_ids: list[int],
) -> tuple[str, list[int], str]:
    """Validate notification type and resolve its target user snapshot."""
    normalized_type = message_type.upper()
    normalized_target = target_type.upper()
    if normalized_type not in OPERATION_NOTIFICATION_TYPES:
        raise AppError("OPERATION-NOTIFICATION-TYPE-INVALID", "消息类型无效", 400)
    if normalized_target not in OPERATION_NOTIFICATION_TARGETS:
        raise AppError("OPERATION-NOTIFICATION-TARGET-INVALID", "发送对象无效", 400)

    active_user_query = db.query(UnifiedUser.id).filter(
        UnifiedUser.status == "ACTIVE",
        UnifiedUser.is_deleted.is_(False),
    )
    if normalized_target == "ALL_USERS":
        user_ids = [row[0] for row in active_user_query.order_by(UnifiedUser.id.asc()).all()]
        return normalized_type, user_ids, "全部后台用户"

    requested_ids = sorted({user_id for user_id in target_user_ids if user_id > 0})
    if not requested_ids:
        raise AppError("OPERATION-NOTIFICATION-TARGET-EMPTY", "请选择接收用户", 400)
    user_ids = [
        row[0]
        for row in active_user_query.filter(UnifiedUser.id.in_(requested_ids)).order_by(UnifiedUser.id.asc()).all()
    ]
    if len(user_ids) != len(requested_ids):
        raise AppError("OPERATION-NOTIFICATION-TARGET-NOT-FOUND", "部分接收用户不存在或已停用", 400)
    return normalized_type, user_ids, f"指定后台用户（{len(user_ids)}人）"


def _operation_notification_counts(db: Session, notice_ids: list[int]) -> dict[int, dict[str, int]]:
    """Aggregate delivery and read counts for operation notification records."""
    if not notice_ids:
        return {}
    rows = (
        db.query(
            Notification.biz_id,
            func.count(Notification.id).label("delivered_count"),
            func.sum(case((Notification.status == "READ", 1), else_=0)).label("read_count"),
        )
        .filter(
            Notification.biz_type == OPERATION_NOTIFICATION_BIZ_TYPE,
            Notification.biz_id.in_(notice_ids),
            Notification.is_deleted.is_(False),
        )
        .group_by(Notification.biz_id)
        .all()
    )
    return {
        int(row.biz_id): {
            "deliveredCount": int(row.delivered_count or 0),
            "readCount": int(row.read_count or 0),
        }
        for row in rows
        if row.biz_id is not None
    }


def _serialize_operation_notification(
    item: OperationNotification,
    counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Serialize one operation notification management record."""
    metrics = counts or {}
    delivered_count = int(metrics.get("deliveredCount", 0))
    read_count = int(metrics.get("readCount", 0))
    return {
        "id": item.id,
        "noticeNo": item.notice_no,
        "title": item.title,
        "messageType": item.message_type,
        "content": item.content,
        "targetType": item.target_type,
        "targetUserIds": item.target_user_ids or [],
        "targetSummary": item.target_summary,
        "recipientCount": item.recipient_count,
        "deliveredCount": delivered_count,
        "readCount": read_count,
        "status": item.status,
        "sentAt": _serialize_timestamp(item.sent_at),
        "senderId": item.sender_id,
        "linkUrl": item.link_url,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_operation_notifications(
    db: Session,
    *,
    keyword: str | None = None,
    message_type: str | None = None,
    status: str | None = None,
    sent_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List operation notifications with backend filtering and pagination."""
    query = db.query(OperationNotification).filter(OperationNotification.is_deleted.is_(False))
    cleaned_keyword = _clean_text(keyword)
    if cleaned_keyword:
        query = query.filter(
            OperationNotification.title.ilike(f"%{cleaned_keyword}%")
            | OperationNotification.notice_no.ilike(f"%{cleaned_keyword}%")
        )
    if message_type:
        query = query.filter(OperationNotification.message_type == message_type.upper())
    if status:
        query = query.filter(OperationNotification.status == status.upper())
    if sent_date:
        try:
            local_start = datetime.strptime(sent_date, "%Y-%m-%d").replace(tzinfo=CHINA_TZ)
        except ValueError as exc:
            raise AppError("OPERATION-NOTIFICATION-DATE-INVALID", "发送日期格式无效", 400) from exc
        start = local_start.astimezone(UTC)
        query = query.filter(OperationNotification.sent_at >= start, OperationNotification.sent_at < start + timedelta(days=1))

    total = query.count()
    rows = (
        query.order_by(OperationNotification.created_at.desc(), OperationNotification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    counts = _operation_notification_counts(db, [item.id for item in rows])
    return [_serialize_operation_notification(item, counts.get(item.id)) for item in rows], total


def get_operation_notification(db: Session, notification_id: int) -> dict[str, Any]:
    """Return one operation notification detail with live delivery metrics."""
    item = db.query(OperationNotification).filter(
        OperationNotification.id == notification_id,
        OperationNotification.is_deleted.is_(False),
    ).first()
    if item is None:
        raise AppError("OPERATION-NOTIFICATION-NOT-FOUND", "消息通知不存在", 404)
    counts = _operation_notification_counts(db, [item.id])
    return _serialize_operation_notification(item, counts.get(item.id))


def operation_notification_statistics(db: Session) -> dict[str, Any]:
    """Return notification count, today's sends, delivery rate, and read rate."""
    total = db.query(func.count(OperationNotification.id)).filter(
        OperationNotification.is_deleted.is_(False)
    ).scalar() or 0
    local_today = _now().astimezone(CHINA_TZ).date()
    today_start = datetime.combine(local_today, datetime.min.time(), tzinfo=CHINA_TZ).astimezone(UTC)
    today_sent = db.query(func.count(OperationNotification.id)).filter(
        OperationNotification.is_deleted.is_(False),
        OperationNotification.status == "SENT",
        OperationNotification.sent_at >= today_start,
    ).scalar() or 0
    delivery_rows = (
        db.query(
            func.count(Notification.id),
            func.sum(case((Notification.status == "READ", 1), else_=0)),
        )
        .join(OperationNotification, OperationNotification.id == Notification.biz_id)
        .filter(
            Notification.biz_type == OPERATION_NOTIFICATION_BIZ_TYPE,
            Notification.is_deleted.is_(False),
            OperationNotification.is_deleted.is_(False),
        )
        .one()
    )
    delivered = int(delivery_rows[0] or 0)
    read_count = int(delivery_rows[1] or 0)
    expected = db.query(func.sum(OperationNotification.recipient_count)).filter(
        OperationNotification.is_deleted.is_(False),
        OperationNotification.status == "SENT",
    ).scalar() or 0
    return {
        "total": int(total),
        "todaySent": int(today_sent),
        "deliveryRate": round(delivered * 100 / int(expected), 1) if expected else 0.0,
        "readRate": round(read_count * 100 / delivered, 1) if delivered else 0.0,
    }


def save_operation_notification(
    db: Session,
    *,
    current_user: UnifiedUser,
    title: str,
    message_type: str,
    content: str,
    target_type: str,
    target_user_ids: list[int],
    link_url: str | None = None,
    notification_id: int | None = None,
) -> dict[str, Any]:
    """Create or update one operation notification draft."""
    cleaned_title = _clean_text(title)
    cleaned_content = _clean_text(content)
    cleaned_link = _clean_text(link_url) or None
    if not cleaned_title:
        raise AppError("OPERATION-NOTIFICATION-TITLE-EMPTY", "请输入消息标题", 400)
    if not cleaned_content:
        raise AppError("OPERATION-NOTIFICATION-CONTENT-EMPTY", "请输入消息内容", 400)
    normalized_type, resolved_user_ids, target_summary = _validate_operation_notification_payload(
        db,
        message_type=message_type,
        target_type=target_type,
        target_user_ids=target_user_ids,
    )
    item = None
    before: dict[str, Any] | None = None
    if notification_id is not None:
        item = db.query(OperationNotification).filter(
            OperationNotification.id == notification_id,
            OperationNotification.is_deleted.is_(False),
        ).first()
        if item is None:
            raise AppError("OPERATION-NOTIFICATION-NOT-FOUND", "消息通知不存在", 404)
        if item.status != "DRAFT":
            raise AppError("OPERATION-NOTIFICATION-NOT-DRAFT", "仅草稿消息可以编辑", 409)
        before = _serialize_operation_notification(item)
    else:
        item = OperationNotification(
            notice_no=f"TMP{uuid4().hex.upper()}",
            status="DRAFT",
            created_by=current_user.id,
        )

    item.title = cleaned_title
    item.message_type = normalized_type
    item.content = cleaned_content
    item.target_type = target_type.upper()
    item.target_user_ids = resolved_user_ids if target_type.upper() == "SPECIFIED_USERS" else []
    item.target_summary = target_summary
    item.recipient_count = len(resolved_user_ids)
    item.link_url = cleaned_link
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    if item.notice_no.startswith("TMP"):
        item.notice_no = _operation_notice_no(item.id)
        db.add(item)
        db.flush()

    db.commit()
    result = get_operation_notification(db, item.id)
    set_audit_target("operation_notification", item.id, item.title)
    set_audit_content(f"{'编辑' if notification_id else '新建'}消息通知：{item.title}")
    set_audit_diff({"before": before, "after": result})
    return result


def send_operation_notification(
    db: Session,
    *,
    notification_id: int,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Send one existing draft operation notification."""
    item = db.query(OperationNotification).filter(
        OperationNotification.id == notification_id,
        OperationNotification.is_deleted.is_(False),
    ).first()
    if item is None:
        raise AppError("OPERATION-NOTIFICATION-NOT-FOUND", "消息通知不存在", 404)
    if item.status != "DRAFT":
        raise AppError("OPERATION-NOTIFICATION-ALREADY-SENT", "消息已发送，请勿重复操作", 409)
    _, receiver_ids, target_summary = _validate_operation_notification_payload(
        db,
        message_type=item.message_type,
        target_type=item.target_type,
        target_user_ids=item.target_user_ids or [],
    )
    before = _serialize_operation_notification(item)
    item.target_summary = target_summary
    item.recipient_count = len(receiver_ids)
    _send_operation_notification(db, item=item, current_user=current_user, receiver_ids=receiver_ids)
    db.commit()
    result = get_operation_notification(db, item.id)
    set_audit_target("operation_notification", item.id, item.title)
    set_audit_content(f"发送消息通知：{item.title}")
    set_audit_diff({"before": before, "after": result})
    return result


def delete_operation_notification(
    db: Session,
    *,
    notification_id: int,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Soft-delete one operation notification without retracting delivered messages."""
    item = db.query(OperationNotification).filter(
        OperationNotification.id == notification_id,
        OperationNotification.is_deleted.is_(False),
    ).first()
    if item is None:
        raise AppError("OPERATION-NOTIFICATION-NOT-FOUND", "消息通知不存在", 404)
    before = get_operation_notification(db, item.id)
    item.is_deleted = True
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    set_audit_target("operation_notification", item.id, item.title)
    set_audit_content(f"删除消息通知：{item.title}")
    set_audit_diff({"before": before, "after": {"isDeleted": True}})
    return {"deleted": True, "id": item.id}


def _send_operation_notification(
    db: Session,
    *,
    item: OperationNotification,
    current_user: UnifiedUser,
    receiver_ids: list[int],
) -> None:
    """Create one site notification per resolved backend user."""
    if not receiver_ids:
        raise AppError("OPERATION-NOTIFICATION-NO-RECIPIENT", "没有可发送的后台用户", 400)
    notifications = [
        Notification(
            message_type=item.message_type,
            title=item.title,
            content=item.content,
            receiver_id=receiver_id,
            sender_id=current_user.id,
            biz_type=OPERATION_NOTIFICATION_BIZ_TYPE,
            biz_id=item.id,
            link_url=item.link_url,
            status="UNREAD",
            created_by=current_user.id,
            updated_by=current_user.id,
        )
        for receiver_id in receiver_ids
    ]
    db.add_all(notifications)
    db.flush()
    sent_at = _now()
    db.add_all(
        [
            NotificationDeliveryLog(
                notification_id=notification.id,
                channel="SITE",
                send_status="SUCCESS",
                receiver_id=notification.receiver_id,
                payload={"title": item.title, "content": item.content},
                sent_at=sent_at,
                retry_count=0,
            )
            for notification in notifications
        ]
    )
    item.status = "SENT"
    item.sent_at = _now()
    item.sender_id = current_user.id
    item.updated_by = current_user.id
    db.add(item)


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
