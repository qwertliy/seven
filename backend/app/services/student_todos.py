from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import COrder, Student, StudentTodoDeliveryLog, StudentTodoEvent, StudentTodoTask
from app.schemas.student_todos import (
    StudentTodoCancelRequest,
    StudentTodoConfirmRequest,
    StudentTodoCreateRequest,
    StudentTodoSubmitRequest,
    StudentTodoUrgeRequest,
)
from app.services.crm import _get_scope_user_ids
from app.services.students import _apply_student_scope


STUDENT_TODO_SCOPE_MODULE = "education:student:menu"
STUDENT_TODO_OPEN_STATUSES = {"PENDING", "VIEWED", "IN_PROGRESS", "SUBMITTED", "REJECTED"}
STUDENT_TODO_END_STATUSES = {"COMPLETED", "CANCELED", "EXPIRED"}
STUDENT_TODO_TYPES = {
    "MATERIAL_FILL",
    "MATERIAL_REJECTED",
    "PAYMENT_PENDING",
    "EXAM_NOTICE_CONFIRM",
    "EXAM_REGISTRATION_CONFIRM",
    "COURSE_BOOKING_CONFIRM",
    "INVOICE_RESUBMIT",
    "CERTIFICATE_RECEIVE_CONFIRM",
    "CUSTOM_NOTICE",
}
STUDENT_TODO_PRIORITIES = {"LOW", "NORMAL", "HIGH", "URGENT"}
STUDENT_TODO_ACTION_TYPES = {
    "OPEN_MATERIAL_FORM",
    "OPEN_PAYMENT",
    "CONFIRM_EXAM_NOTICE",
    "OPEN_CUSTOM_URL",
    "CONFIRM_ONLY",
}


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _today_compact() -> str:
    """Return current date as yyyymmdd."""
    return _now().strftime("%Y%m%d")


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an optional datetime text into a timezone-aware datetime."""
    if not value:
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise AppError("STUDENT-TODO-DATETIME-INVALID", "时间格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _normalize_text(value: str | None) -> str | None:
    """Trim text and convert blank strings to None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _generate_task_no(db: Session) -> str:
    """Generate one readable learner todo number."""
    prefix = f"STT{_today_compact()}"
    count = db.query(StudentTodoTask.id).filter(StudentTodoTask.task_no.like(f"{prefix}%")).count()
    return f"{prefix}{count + 1:04d}"


def _actor_name(actor: UnifiedUser | Student | None) -> str | None:
    """Return a readable actor name."""
    if actor is None:
        return None
    if isinstance(actor, Student):
        return actor.student_name
    return actor.real_name or actor.username


def _validate_task_type(value: str) -> str:
    """Validate and normalize one todo task type."""
    normalized = value.strip().upper()
    if normalized not in STUDENT_TODO_TYPES:
        raise AppError("STUDENT-TODO-TYPE-INVALID", "待办类型不支持", 400)
    return normalized


def _validate_priority(value: str | None) -> str:
    """Validate and normalize one todo priority."""
    normalized = (value or "NORMAL").strip().upper()
    if normalized not in STUDENT_TODO_PRIORITIES:
        raise AppError("STUDENT-TODO-PRIORITY-INVALID", "待办优先级不支持", 400)
    return normalized


def _validate_action_type(value: str | None) -> str | None:
    """Validate an optional learner todo action type."""
    normalized = _normalize_text(value)
    if normalized is None:
        return None
    normalized = normalized.upper()
    if normalized not in STUDENT_TODO_ACTION_TYPES:
        raise AppError("STUDENT-TODO-ACTION-TYPE-INVALID", "待办办理动作不支持", 400)
    return normalized


def _validate_action_url(value: str | None) -> str | None:
    """Validate an optional learner-side action URL."""
    normalized = _normalize_text(value)
    if normalized is None:
        return None
    allowed_prefixes = ("/pages/", "/student/", "/profile/", "/orders", "/services", "/quiz")
    if not normalized.startswith(allowed_prefixes):
        raise AppError("STUDENT-TODO-ACTION-URL-INVALID", "待办跳转地址不在允许范围内", 400)
    return normalized


def _visible_student_query(db: Session, current_user: UnifiedUser):
    """Return a visible student query for the current admin user."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_TODO_SCOPE_MODULE)
    return _apply_student_scope(db.query(Student).filter(Student.is_deleted.is_(False)), visible_user_ids)


def _get_visible_student(db: Session, current_user: UnifiedUser, student_id: int) -> Student:
    """Return one admin-visible student or raise."""
    student = _visible_student_query(db, current_user).filter(Student.id == student_id).first()
    if student is None:
        raise AppError("STUDENT-TODO-STUDENT-FORBIDDEN", "学员不存在或无权操作", 403)
    return student


def _get_order_for_student(db: Session, student_id: int, order_id: int | None) -> COrder | None:
    """Return one order belonging to the student when order id is provided."""
    if order_id is None:
        return None
    order = db.query(COrder).filter(COrder.id == order_id, COrder.student_id == student_id, COrder.is_deleted.is_(False)).first()
    if order is None:
        raise AppError("STUDENT-TODO-ORDER-NOT-FOUND", "待办关联订单不存在或不属于该学员", 404)
    return order


def _base_admin_task_query(db: Session, current_user: UnifiedUser):
    """Build an admin-visible todo task query."""
    visible_student_ids = _visible_student_query(db, current_user).with_entities(Student.id).subquery()
    return db.query(StudentTodoTask).filter(
        StudentTodoTask.student_id.in_(visible_student_ids),
        StudentTodoTask.is_deleted.is_(False),
    )


def _get_admin_task(db: Session, current_user: UnifiedUser, task_id: int) -> StudentTodoTask:
    """Return one admin-visible todo task."""
    task = _base_admin_task_query(db, current_user).filter(StudentTodoTask.id == task_id).first()
    if task is None:
        raise AppError("STUDENT-TODO-NOT-FOUND", "学员待办不存在或无权访问", 404)
    return task


def _get_student_task(db: Session, current_student: Student, task_id: int) -> StudentTodoTask:
    """Return one current-student todo task."""
    task = (
        db.query(StudentTodoTask)
        .filter(
            StudentTodoTask.id == task_id,
            StudentTodoTask.student_id == current_student.id,
            StudentTodoTask.is_deleted.is_(False),
        )
        .first()
    )
    if task is None:
        raise AppError("STUDENT-TODO-NOT-FOUND", "待办不存在", 404)
    return task


def _add_event(
    db: Session,
    task: StudentTodoTask,
    *,
    event_type: str,
    content: str,
    actor_type: str,
    actor_id: int | None = None,
    actor_name: str | None = None,
    from_status: str | None = None,
    to_status: str | None = None,
    payload: dict | None = None,
) -> None:
    """Append one learner todo event."""
    db.add(
        StudentTodoEvent(
            task_id=task.id,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            actor_type=actor_type,
            actor_id=actor_id,
            actor_name=actor_name,
            content=content,
            payload=payload,
        )
    )


def _add_site_delivery_log(db: Session, task: StudentTodoTask) -> None:
    """Record the initial site delivery log for one task."""
    db.add(
        StudentTodoDeliveryLog(
            task_id=task.id,
            channel="SITE",
            send_status="SUCCESS",
            receiver_student_id=task.student_id,
            payload={"title": task.title, "content": task.content},
            sent_at=_now(),
            retry_count=0,
        )
    )


def _transition_task(
    db: Session,
    task: StudentTodoTask,
    *,
    to_status: str,
    event_type: str,
    content: str,
    actor_type: str,
    actor_id: int | None = None,
    actor_name: str | None = None,
    payload: dict | None = None,
) -> None:
    """Transition a task and append one event."""
    from_status = task.status
    task.status = to_status
    now = _now()
    if to_status == "VIEWED" and task.read_at is None:
        task.read_at = now
    elif to_status == "SUBMITTED":
        task.submitted_at = now
    elif to_status == "COMPLETED":
        task.completed_at = now
    elif to_status == "CANCELED":
        task.canceled_at = now
    elif to_status == "EXPIRED":
        task.expired_at = now
    _add_event(
        db,
        task,
        event_type=event_type,
        content=content,
        actor_type=actor_type,
        actor_id=actor_id,
        actor_name=actor_name,
        from_status=from_status,
        to_status=to_status,
        payload=payload,
    )
    db.add(task)


def serialize_student_todo_task(task: StudentTodoTask, *, include_payload: bool = True) -> dict[str, Any]:
    """Serialize one learner todo task."""
    data = {
        "id": task.id,
        "taskNo": task.task_no,
        "studentId": task.student_id,
        "orderId": task.order_id,
        "taskType": task.task_type,
        "title": task.title,
        "content": task.content,
        "status": task.status,
        "priority": task.priority,
        "dueAt": _serialize_timestamp(task.due_at),
        "sourceModule": task.source_module,
        "sourceBizType": task.source_biz_type,
        "sourceBizId": task.source_biz_id,
        "actionType": task.action_type,
        "actionUrl": task.action_url,
        "readAt": _serialize_timestamp(task.read_at),
        "submittedAt": _serialize_timestamp(task.submitted_at),
        "completedAt": _serialize_timestamp(task.completed_at),
        "canceledAt": _serialize_timestamp(task.canceled_at),
        "expiredAt": _serialize_timestamp(task.expired_at),
        "cancelReason": task.cancel_reason,
        "lastUrgedAt": _serialize_timestamp(task.last_urged_at),
        "urgeCount": task.urge_count,
        "createdAt": _serialize_timestamp(task.created_at),
        "updatedAt": _serialize_timestamp(task.updated_at),
        "remark": task.remark,
    }
    if include_payload:
        data["payload"] = task.payload
    return data


def serialize_student_todo_event(event: StudentTodoEvent) -> dict[str, Any]:
    """Serialize one learner todo event."""
    return {
        "id": event.id,
        "taskId": event.task_id,
        "eventType": event.event_type,
        "fromStatus": event.from_status,
        "toStatus": event.to_status,
        "actorType": event.actor_type,
        "actorId": event.actor_id,
        "actorName": event.actor_name,
        "content": event.content,
        "payload": event.payload,
        "createdAt": _serialize_timestamp(event.created_at),
    }


def serialize_student_todo_delivery_log(log: StudentTodoDeliveryLog) -> dict[str, Any]:
    """Serialize one learner todo delivery log."""
    return {
        "id": log.id,
        "taskId": log.task_id,
        "channel": log.channel,
        "sendStatus": log.send_status,
        "receiverStudentId": log.receiver_student_id,
        "externalReceiver": log.external_receiver,
        "payload": log.payload,
        "response": log.response,
        "errorMessage": log.error_message,
        "sentAt": _serialize_timestamp(log.sent_at),
        "retryCount": log.retry_count,
        "createdAt": _serialize_timestamp(log.created_at),
    }


def _student_snapshot(student: Student) -> dict[str, Any]:
    """Serialize a small student snapshot for admin todo responses."""
    return {
        "id": student.id,
        "studentNo": student.student_no,
        "studentName": student.student_name,
        "phone": student.phone,
    }


def _order_snapshot(order: COrder | None) -> dict[str, Any] | None:
    """Serialize a small order snapshot for admin todo responses."""
    if order is None:
        return None
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "productName": order.product_name,
        "certificateName": order.certificate_name,
        "paymentStatus": order.payment_status,
        "status": order.status,
    }


def _hydrate_task_refs(db: Session, tasks: list[StudentTodoTask]) -> dict[str, dict[int, Any]]:
    """Return related student and order maps for a task page."""
    student_ids = {task.student_id for task in tasks}
    order_ids = {task.order_id for task in tasks if task.order_id}
    students = db.query(Student).filter(Student.id.in_(student_ids or {-1})).all()
    orders = db.query(COrder).filter(COrder.id.in_(order_ids or {-1})).all()
    return {
        "students": {item.id: item for item in students},
        "orders": {item.id: item for item in orders},
    }


def _serialize_admin_task(db: Session, task: StudentTodoTask, refs: dict[str, dict[int, Any]] | None = None) -> dict[str, Any]:
    """Serialize one admin todo list or detail item."""
    refs = refs or _hydrate_task_refs(db, [task])
    data = serialize_student_todo_task(task)
    data["student"] = _student_snapshot(refs["students"].get(task.student_id)) if refs["students"].get(task.student_id) else None
    data["order"] = _order_snapshot(refs["orders"].get(task.order_id)) if task.order_id else None
    return data


def create_student_todo_from_business(
    db: Session,
    *,
    student_id: int,
    task_type: str,
    title: str,
    content: str,
    order_id: int | None = None,
    source_module: str | None = None,
    source_biz_type: str | None = None,
    source_biz_id: int | None = None,
    action_type: str | None = None,
    action_url: str | None = None,
    priority: str | None = None,
    payload: dict[str, Any] | None = None,
    remark: str | None = None,
) -> StudentTodoTask:
    """Create or refresh one idempotent system-triggered learner todo."""
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-TODO-STUDENT-NOT-FOUND", "学员不存在", 404)
    order = _get_order_for_student(db, student.id, order_id)
    normalized_task_type = _validate_task_type(task_type)
    normalized_priority = _validate_priority(priority)
    normalized_action_type = _validate_action_type(action_type)
    normalized_action_url = _validate_action_url(action_url)
    normalized_source_biz_type = _normalize_text(source_biz_type)
    normalized_source_biz_id = source_biz_id
    query = db.query(StudentTodoTask).filter(
        StudentTodoTask.student_id == student.id,
        StudentTodoTask.order_id == (order.id if order else None),
        StudentTodoTask.task_type == normalized_task_type,
        StudentTodoTask.status.in_(sorted(STUDENT_TODO_OPEN_STATUSES)),
        StudentTodoTask.is_deleted.is_(False),
    )
    if normalized_source_biz_type is None:
        query = query.filter(StudentTodoTask.source_biz_type.is_(None))
    else:
        query = query.filter(StudentTodoTask.source_biz_type == normalized_source_biz_type)
    if normalized_source_biz_id is None:
        query = query.filter(StudentTodoTask.source_biz_id.is_(None))
    else:
        query = query.filter(StudentTodoTask.source_biz_id == normalized_source_biz_id)
    existing = query.order_by(StudentTodoTask.created_at.desc(), StudentTodoTask.id.desc()).first()
    if existing is not None:
        existing.title = title.strip()
        existing.content = content.strip()
        existing.priority = normalized_priority
        existing.source_module = _normalize_text(source_module)
        existing.action_type = normalized_action_type
        existing.action_url = normalized_action_url
        existing.payload = payload
        existing.remark = _normalize_text(remark)
        _add_event(
            db,
            existing,
            event_type="REFRESHED",
            content=f"业务更新待办【{existing.title}】",
            actor_type="SYSTEM",
            from_status=existing.status,
            to_status=existing.status,
            payload=payload,
        )
        db.add(existing)
        return existing

    task = StudentTodoTask(
        task_no=_generate_task_no(db),
        student_id=student.id,
        order_id=order.id if order else None,
        task_type=normalized_task_type,
        title=title.strip(),
        content=content.strip(),
        status="PENDING",
        priority=normalized_priority,
        source_module=_normalize_text(source_module),
        source_biz_type=normalized_source_biz_type,
        source_biz_id=normalized_source_biz_id,
        action_type=normalized_action_type,
        action_url=normalized_action_url,
        payload=payload,
        remark=_normalize_text(remark),
    )
    db.add(task)
    db.flush()
    _add_event(
        db,
        task,
        event_type="CREATED",
        content=f"业务生成学员待办【{task.title}】",
        actor_type="SYSTEM",
        to_status=task.status,
        payload=payload,
    )
    _add_site_delivery_log(db, task)
    _add_event(
        db,
        task,
        event_type="DELIVERED",
        content="学员端站内待办已生成",
        actor_type="SYSTEM",
        to_status=task.status,
        payload={"channel": "SITE"},
    )
    return task


def create_student_todo_task(db: Session, current_user: UnifiedUser, payload: StudentTodoCreateRequest) -> dict[str, Any]:
    """Create one learner-side todo task from admin."""
    student = _get_visible_student(db, current_user, payload.student_id)
    order = _get_order_for_student(db, payload.student_id, payload.order_id)
    task_type = _validate_task_type(payload.task_type)
    priority = _validate_priority(payload.priority)
    action_type = _validate_action_type(payload.action_type)
    action_url = _validate_action_url(payload.action_url)
    due_at = _parse_datetime(payload.due_at)

    task = StudentTodoTask(
        task_no=_generate_task_no(db),
        student_id=student.id,
        order_id=order.id if order else None,
        task_type=task_type,
        title=payload.title.strip(),
        content=payload.content.strip(),
        status="PENDING",
        priority=priority,
        due_at=due_at,
        source_module=_normalize_text(payload.source_module),
        source_biz_type=_normalize_text(payload.source_biz_type),
        source_biz_id=payload.source_biz_id,
        action_type=action_type,
        action_url=action_url,
        payload=payload.payload,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(task)
    db.flush()
    _add_event(
        db,
        task,
        event_type="CREATED",
        content=f"创建学员待办【{task.title}】",
        actor_type="ADMIN",
        actor_id=current_user.id,
        actor_name=_actor_name(current_user),
        to_status=task.status,
    )
    _add_site_delivery_log(db, task)
    _add_event(
        db,
        task,
        event_type="DELIVERED",
        content="学员端站内待办已生成",
        actor_type="SYSTEM",
        to_status=task.status,
        payload={"channel": "SITE"},
    )
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"给学员【{student.student_name}】创建待办：{task.title}")
    set_audit_diff(serialize_student_todo_task(task))
    return _serialize_admin_task(db, task, _hydrate_task_refs(db, [task]))


def list_admin_student_todo_tasks(
    db: Session,
    current_user: UnifiedUser,
    *,
    student_id: int | None = None,
    order_id: int | None = None,
    task_type: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List admin-visible learner todo tasks."""
    query = _base_admin_task_query(db, current_user)
    if student_id:
        query = query.filter(StudentTodoTask.student_id == student_id)
    if order_id:
        query = query.filter(StudentTodoTask.order_id == order_id)
    if task_type:
        query = query.filter(StudentTodoTask.task_type == task_type.strip().upper())
    if status:
        query = query.filter(StudentTodoTask.status == status.strip().upper())
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(or_(StudentTodoTask.title.ilike(like), StudentTodoTask.content.ilike(like), StudentTodoTask.task_no.ilike(like)))
    start_dt = _parse_datetime(start_time)
    end_dt = _parse_datetime(end_time)
    if start_dt:
        query = query.filter(StudentTodoTask.created_at >= start_dt)
    if end_dt:
        query = query.filter(StudentTodoTask.created_at <= end_dt)
    total = query.count()
    rows = query.order_by(StudentTodoTask.created_at.desc(), StudentTodoTask.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    refs = _hydrate_task_refs(db, rows)
    return [_serialize_admin_task(db, row, refs) for row in rows], total


def count_admin_pending_student_todos(db: Session, current_user: UnifiedUser) -> int:
    """Return active learner todo count visible to the current admin user."""
    return (
        _base_admin_task_query(db, current_user)
        .filter(StudentTodoTask.status.in_(sorted(STUDENT_TODO_OPEN_STATUSES)))
        .count()
    )


def get_admin_student_todo_task(db: Session, current_user: UnifiedUser, task_id: int) -> dict[str, Any]:
    """Return one admin-visible todo task detail."""
    task = _get_admin_task(db, current_user, task_id)
    data = _serialize_admin_task(db, task)
    events = db.query(StudentTodoEvent).filter(StudentTodoEvent.task_id == task.id).order_by(StudentTodoEvent.created_at.asc(), StudentTodoEvent.id.asc()).all()
    logs = (
        db.query(StudentTodoDeliveryLog)
        .filter(StudentTodoDeliveryLog.task_id == task.id)
        .order_by(StudentTodoDeliveryLog.created_at.desc(), StudentTodoDeliveryLog.id.desc())
        .all()
    )
    data["events"] = [serialize_student_todo_event(item) for item in events]
    data["deliveryLogs"] = [serialize_student_todo_delivery_log(item) for item in logs]
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"查看学员待办【{task.title}】详情")
    return data


def urge_student_todo_task(db: Session, current_user: UnifiedUser, task_id: int, payload: StudentTodoUrgeRequest) -> dict[str, Any]:
    """Urge one learner todo task."""
    task = _get_admin_task(db, current_user, task_id)
    if task.status in STUDENT_TODO_END_STATUSES:
        raise AppError("STUDENT-TODO-END-STATUS", "已结束的待办不能催办", 400)
    task.urge_count += 1
    task.last_urged_at = _now()
    task.updated_by = current_user.id
    content = _normalize_text(payload.content) or f"催办学员待办【{task.title}】"
    _add_event(
        db,
        task,
        event_type="URGED",
        content=content,
        actor_type="ADMIN",
        actor_id=current_user.id,
        actor_name=_actor_name(current_user),
        from_status=task.status,
        to_status=task.status,
    )
    _add_site_delivery_log(db, task)
    db.add(task)
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"催办学员待办：{task.title}")
    set_audit_diff({"urgeCount": task.urge_count, "lastUrgedAt": _serialize_timestamp(task.last_urged_at)})
    return _serialize_admin_task(db, task)


def cancel_student_todo_task(db: Session, current_user: UnifiedUser, task_id: int, payload: StudentTodoCancelRequest) -> dict[str, Any]:
    """Cancel one learner todo task from admin."""
    task = _get_admin_task(db, current_user, task_id)
    if task.status in STUDENT_TODO_END_STATUSES:
        raise AppError("STUDENT-TODO-END-STATUS", "已结束的待办不能取消", 400)
    reason = _normalize_text(payload.reason)
    task.cancel_reason = reason
    task.updated_by = current_user.id
    _transition_task(
        db,
        task,
        to_status="CANCELED",
        event_type="CANCELED",
        content=reason or f"取消学员待办【{task.title}】",
        actor_type="ADMIN",
        actor_id=current_user.id,
        actor_name=_actor_name(current_user),
    )
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"取消学员待办：{task.title}")
    set_audit_diff({"status": "CANCELED", "reason": reason})
    return _serialize_admin_task(db, task)


def reopen_student_todo_task(db: Session, current_user: UnifiedUser, task_id: int) -> dict[str, Any]:
    """Reopen one canceled or expired learner todo task."""
    task = _get_admin_task(db, current_user, task_id)
    if task.status not in {"CANCELED", "EXPIRED", "REJECTED"}:
        raise AppError("STUDENT-TODO-REOPEN-STATUS-INVALID", "当前状态不能重开", 400)
    task.cancel_reason = None
    task.canceled_at = None
    task.expired_at = None
    task.updated_by = current_user.id
    _transition_task(
        db,
        task,
        to_status="PENDING",
        event_type="REOPENED",
        content=f"重开学员待办【{task.title}】",
        actor_type="ADMIN",
        actor_id=current_user.id,
        actor_name=_actor_name(current_user),
    )
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"重开学员待办：{task.title}")
    set_audit_diff({"status": "PENDING"})
    return _serialize_admin_task(db, task)


def list_current_student_todo_tasks(
    db: Session,
    current_student: Student,
    *,
    status: str | None = None,
    task_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List todo tasks for the current learner."""
    query = db.query(StudentTodoTask).filter(StudentTodoTask.student_id == current_student.id, StudentTodoTask.is_deleted.is_(False))
    if status:
        query = query.filter(StudentTodoTask.status == status.strip().upper())
    if task_type:
        query = query.filter(StudentTodoTask.task_type == task_type.strip().upper())
    total = query.count()
    rows = query.order_by(StudentTodoTask.status.asc(), StudentTodoTask.due_at.asc().nullslast(), StudentTodoTask.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_student_todo_task(row) for row in rows], total


def get_current_student_todo_summary(db: Session, current_student: Student, limit: int = 3) -> dict[str, Any]:
    """Return current learner's active todo summary."""
    query = db.query(StudentTodoTask).filter(
        StudentTodoTask.student_id == current_student.id,
        StudentTodoTask.status.in_(sorted(STUDENT_TODO_OPEN_STATUSES)),
        StudentTodoTask.is_deleted.is_(False),
    )
    total = query.count()
    rows = query.order_by(StudentTodoTask.priority.desc(), StudentTodoTask.due_at.asc().nullslast(), StudentTodoTask.created_at.desc()).limit(limit).all()
    return {"total": total, "items": [serialize_student_todo_task(row, include_payload=False) for row in rows]}


def get_current_student_todo_task(db: Session, current_student: Student, task_id: int) -> dict[str, Any]:
    """Return one learner todo detail and mark it viewed when needed."""
    task = _get_student_task(db, current_student, task_id)
    if task.status == "PENDING":
        _transition_task(
            db,
            task,
            to_status="VIEWED",
            event_type="VIEWED",
            content=f"学员查看待办【{task.title}】",
            actor_type="STUDENT",
            actor_id=current_student.id,
            actor_name=_actor_name(current_student),
        )
        db.commit()
    data = serialize_student_todo_task(task)
    events = db.query(StudentTodoEvent).filter(StudentTodoEvent.task_id == task.id).order_by(StudentTodoEvent.created_at.asc(), StudentTodoEvent.id.asc()).all()
    data["events"] = [serialize_student_todo_event(event) for event in events]
    return data


def mark_student_todo_read(db: Session, current_student: Student, task_id: int) -> dict[str, Any]:
    """Mark one current-student todo as viewed."""
    task = _get_student_task(db, current_student, task_id)
    if task.status == "PENDING":
        _transition_task(
            db,
            task,
            to_status="VIEWED",
            event_type="VIEWED",
            content=f"学员查看待办【{task.title}】",
            actor_type="STUDENT",
            actor_id=current_student.id,
            actor_name=_actor_name(current_student),
        )
        db.commit()
    return serialize_student_todo_task(task)


def start_student_todo_task(db: Session, current_student: Student, task_id: int) -> dict[str, Any]:
    """Mark one current-student todo as in progress."""
    task = _get_student_task(db, current_student, task_id)
    if task.status in STUDENT_TODO_END_STATUSES:
        raise AppError("STUDENT-TODO-END-STATUS", "已结束的待办不能办理", 400)
    if task.status in {"PENDING", "VIEWED", "REJECTED"}:
        _transition_task(
            db,
            task,
            to_status="IN_PROGRESS",
            event_type="STARTED",
            content=f"学员开始办理待办【{task.title}】",
            actor_type="STUDENT",
            actor_id=current_student.id,
            actor_name=_actor_name(current_student),
        )
        db.commit()
    return serialize_student_todo_task(task)


def submit_student_todo_task(db: Session, current_student: Student, task_id: int, payload: StudentTodoSubmitRequest) -> dict[str, Any]:
    """Submit one current-student generic todo."""
    task = _get_student_task(db, current_student, task_id)
    if task.status in STUDENT_TODO_END_STATUSES:
        raise AppError("STUDENT-TODO-END-STATUS", "已结束的待办不能提交", 400)
    _transition_task(
        db,
        task,
        to_status="SUBMITTED",
        event_type="SUBMITTED",
        content=_normalize_text(payload.content) or f"学员提交待办【{task.title}】",
        actor_type="STUDENT",
        actor_id=current_student.id,
        actor_name=_actor_name(current_student),
        payload=payload.payload,
    )
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"学员【{current_student.student_name}】提交待办：{task.title}")
    return serialize_student_todo_task(task)


def confirm_student_todo_task(db: Session, current_student: Student, task_id: int, payload: StudentTodoConfirmRequest) -> dict[str, Any]:
    """Confirm and complete one current-student confirmation todo."""
    task = _get_student_task(db, current_student, task_id)
    if task.status in STUDENT_TODO_END_STATUSES:
        raise AppError("STUDENT-TODO-END-STATUS", "已结束的待办不能确认", 400)
    _transition_task(
        db,
        task,
        to_status="COMPLETED",
        event_type="COMPLETED",
        content=_normalize_text(payload.content) or f"学员确认完成待办【{task.title}】",
        actor_type="STUDENT",
        actor_id=current_student.id,
        actor_name=_actor_name(current_student),
        payload=payload.payload,
    )
    db.commit()
    set_audit_target("student_todo_task", task.id, task.title)
    set_audit_content(f"学员【{current_student.student_name}】确认完成待办：{task.title}")
    return serialize_student_todo_task(task)


def complete_student_todo_by_business(
    db: Session,
    *,
    task_type: str,
    source_biz_type: str | None = None,
    source_biz_id: int | None = None,
    order_id: int | None = None,
    student_id: int | None = None,
    content: str | None = None,
) -> int:
    """Complete open todo tasks by a business key and return changed count."""
    query = db.query(StudentTodoTask).filter(
        StudentTodoTask.task_type == _validate_task_type(task_type),
        StudentTodoTask.status.in_(sorted(STUDENT_TODO_OPEN_STATUSES)),
        StudentTodoTask.is_deleted.is_(False),
    )
    if source_biz_type is not None:
        query = query.filter(StudentTodoTask.source_biz_type == source_biz_type)
    if source_biz_id is not None:
        query = query.filter(StudentTodoTask.source_biz_id == source_biz_id)
    if order_id is not None:
        query = query.filter(StudentTodoTask.order_id == order_id)
    if student_id is not None:
        query = query.filter(StudentTodoTask.student_id == student_id)
    rows = query.all()
    for task in rows:
        _transition_task(
            db,
            task,
            to_status="COMPLETED",
            event_type="COMPLETED",
            content=content or f"业务完成待办【{task.title}】",
            actor_type="SYSTEM",
        )
    return len(rows)
