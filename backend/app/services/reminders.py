from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.auth import UnifiedUser
from app.models.business import Customer, Lead, ReminderTask, ReminderTaskSchedule
from app.schemas.reminders import ReminderTaskCancelRequest, ReminderTaskCreateRequest, ReminderTaskUpdateRequest
from app.services.crm import _get_scope_user_ids, _get_user_profile_map


DEFAULT_SCHEDULE_TYPES = ["BEFORE_1_HOUR", "ON_TIME"]
VALID_SCHEDULE_TYPES = {"BEFORE_1_DAY", "BEFORE_1_HOUR", "ON_TIME"}


def _now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _today_compact() -> str:
    """Return current date as yyyymmdd."""
    return _now().strftime("%Y%m%d")


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _parse_datetime(value: str | None) -> datetime:
    """Parse common datetime text into a timezone-aware datetime."""
    if not value:
        raise AppError("REMINDER-TIME-INVALID-001", "提醒时间不能为空", 400)
    normalized = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise AppError("REMINDER-TIME-INVALID-002", "提醒时间格式不正确", 400) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def _format_datetime(value: datetime) -> str:
    """Format datetime for stable text storage."""
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _normalize_schedule_types(values: list[str] | None) -> list[str]:
    """Normalize selected schedule types and apply defaults."""
    result = [item for item in (values or []) if item in VALID_SCHEDULE_TYPES]
    return result or DEFAULT_SCHEDULE_TYPES


def _trigger_time(reminder_time: datetime, trigger_type: str) -> datetime:
    """Calculate one schedule trigger time."""
    if trigger_type == "BEFORE_1_DAY":
        return reminder_time - timedelta(days=1)
    if trigger_type == "BEFORE_1_HOUR":
        return reminder_time - timedelta(hours=1)
    return reminder_time


def _generate_task_no(db: Session) -> str:
    """Generate one reminder task number."""
    prefix = f"RT{_today_compact()}"
    count = db.query(ReminderTask.id).filter(ReminderTask.task_no.like(f"{prefix}%")).count()
    return f"{prefix}{count + 1:04d}"


def _biz_link_url(biz_type: str, biz_id: int) -> str | None:
    """Return frontend link URL for one supported business type."""
    if biz_type == "c_lead":
        return f"/crm/leads/{biz_id}"
    if biz_type == "c_customer":
        return f"/crm/customers/{biz_id}"
    return None


def _resolve_biz_snapshot(db: Session, biz_type: str, biz_id: int, current_user: UnifiedUser) -> dict:
    """Validate business object visibility and return a reminder snapshot."""
    if biz_type == "c_lead":
        item = db.query(Lead).filter(Lead.id == biz_id, Lead.is_deleted.is_(False)).first()
        if item is None:
            raise AppError("REMINDER-BIZ-NOT_FOUND-001", "线索不存在", 404)
        _assert_related_scope(db, current_user, "crm:c-lead:list", item.owner_id, item.created_by)
        return {"title": item.lead_name, "receiverId": item.owner_id or item.created_by or current_user.id}
    if biz_type == "c_customer":
        item = db.query(Customer).filter(Customer.id == biz_id, Customer.is_deleted.is_(False)).first()
        if item is None:
            raise AppError("REMINDER-BIZ-NOT_FOUND-002", "客户不存在", 404)
        _assert_related_scope(db, current_user, "crm:c-customer:list", item.owner_id, item.created_by)
        return {"title": item.customer_name, "receiverId": item.owner_id or item.created_by or current_user.id}
    raise AppError("REMINDER-BIZ-UNSUPPORTED-001", "暂不支持该业务类型提醒", 400)


def _assert_related_scope(
    db: Session,
    current_user: UnifiedUser,
    module: str,
    owner_id: int | None,
    created_by: int | None,
) -> None:
    """Ensure current user can access one related business object."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    if visible_user_ids is None:
        return
    if not visible_user_ids or not ({owner_id, created_by} - {None}) & visible_user_ids:
        raise AppError("REMINDER-BIZ-FORBIDDEN-001", "无权操作该业务对象提醒", 403)


def _replace_schedules(db: Session, task: ReminderTask, schedule_types: list[str]) -> None:
    """Replace schedules for one reminder task."""
    db.query(ReminderTaskSchedule).filter(ReminderTaskSchedule.reminder_task_id == task.id).delete()
    reminder_time = _parse_datetime(task.reminder_time)
    for trigger_type in _normalize_schedule_types(schedule_types):
        schedule = ReminderTaskSchedule(
            reminder_task_id=task.id,
            trigger_type=trigger_type,
            trigger_time=_format_datetime(_trigger_time(reminder_time, trigger_type)),
            status="PENDING",
            retry_count=0,
        )
        db.add(schedule)


def serialize_reminder_task(task: ReminderTask, schedules: list[ReminderTaskSchedule] | None = None, receiver_name: str | None = None) -> dict:
    """Serialize one reminder task."""
    return {
        "id": task.id,
        "taskNo": task.task_no,
        "bizType": task.biz_type,
        "bizId": task.biz_id,
        "bizTitle": task.biz_title,
        "title": task.title,
        "content": task.content,
        "reminderTime": task.reminder_time,
        "receiverId": task.receiver_id,
        "receiverName": receiver_name,
        "creatorId": task.creator_id,
        "status": task.status,
        "sourceModule": task.source_module,
        "schedules": [serialize_reminder_schedule(item) for item in schedules or []],
        "createdAt": _serialize_timestamp(task.created_at),
        "updatedAt": _serialize_timestamp(task.updated_at),
    }


def serialize_reminder_schedule(item: ReminderTaskSchedule) -> dict:
    """Serialize one reminder schedule."""
    return {
        "id": item.id,
        "reminderTaskId": item.reminder_task_id,
        "triggerType": item.trigger_type,
        "triggerTime": item.trigger_time,
        "status": item.status,
        "siteNotificationId": item.site_notification_id,
        "sentAt": _serialize_timestamp(item.sent_at),
        "retryCount": item.retry_count,
        "lastError": item.last_error,
    }


def create_reminder_task(db: Session, payload: ReminderTaskCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one independent reminder task with schedules."""
    data = payload.model_dump(by_alias=False)
    snapshot = _resolve_biz_snapshot(db, data["biz_type"], data["biz_id"], current_user)
    receiver_id = data.get("receiver_id") or snapshot["receiverId"]
    task = ReminderTask(
        task_no=_generate_task_no(db),
        biz_type=data["biz_type"],
        biz_id=data["biz_id"],
        biz_title=data.get("biz_title") or snapshot["title"],
        title=data["title"],
        content=data["content"],
        reminder_time=_format_datetime(_parse_datetime(data["reminder_time"])),
        receiver_id=receiver_id,
        creator_id=current_user.id,
        status="PENDING",
        source_module=data.get("source_module"),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(task)
    db.flush()
    _replace_schedules(db, task, data.get("schedule_types") or [])
    db.commit()
    return get_reminder_task(db, task.id, current_user)


def update_reminder_task(db: Session, task_id: int, payload: ReminderTaskUpdateRequest, current_user: UnifiedUser) -> dict:
    """Update one reminder task and rebuild schedules."""
    task = _get_task_for_update(db, task_id, current_user)
    data = payload.model_dump(by_alias=False)
    task.title = data["title"]
    task.content = data["content"]
    task.reminder_time = _format_datetime(_parse_datetime(data["reminder_time"]))
    task.receiver_id = data.get("receiver_id") or task.receiver_id
    task.updated_by = current_user.id
    db.add(task)
    db.flush()
    _replace_schedules(db, task, data.get("schedule_types") or [])
    db.commit()
    return get_reminder_task(db, task.id, current_user)


def cancel_reminder_task(db: Session, task_id: int, payload: ReminderTaskCancelRequest, current_user: UnifiedUser) -> dict:
    """Cancel one reminder task."""
    task = _get_task_for_update(db, task_id, current_user)
    task.status = "CANCELED"
    task.canceled_at = _now()
    task.cancel_reason = payload.reason
    task.updated_by = current_user.id
    db.query(ReminderTaskSchedule).filter(
        ReminderTaskSchedule.reminder_task_id == task.id,
        ReminderTaskSchedule.status.in_(["PENDING", "FAILED"]),
    ).update({ReminderTaskSchedule.status: "SKIPPED"}, synchronize_session=False)
    db.add(task)
    db.commit()
    return get_reminder_task(db, task.id, current_user)


def done_reminder_task(db: Session, task_id: int, current_user: UnifiedUser) -> dict:
    """Mark one reminder task as done."""
    task = _get_task_for_update(db, task_id, current_user)
    task.status = "DONE"
    task.done_at = _now()
    task.updated_by = current_user.id
    db.query(ReminderTaskSchedule).filter(
        ReminderTaskSchedule.reminder_task_id == task.id,
        ReminderTaskSchedule.status.in_(["PENDING", "FAILED"]),
    ).update({ReminderTaskSchedule.status: "SKIPPED"}, synchronize_session=False)
    db.add(task)
    db.commit()
    return get_reminder_task(db, task.id, current_user)


def get_reminder_task(db: Session, task_id: int, current_user: UnifiedUser) -> dict:
    """Return one reminder task visible to the current user."""
    task = _get_visible_task(db, task_id, current_user)
    schedules = db.query(ReminderTaskSchedule).filter(ReminderTaskSchedule.reminder_task_id == task.id).order_by(ReminderTaskSchedule.trigger_time.asc()).all()
    receiver_map = _get_user_profile_map(db, {task.receiver_id})
    return serialize_reminder_task(task, schedules, receiver_map.get(task.receiver_id, {}).get("name"))


def list_reminder_tasks(
    db: Session,
    current_user: UnifiedUser,
    biz_type: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    start_time: str | None = None,
    end_time: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List reminder tasks for current user."""
    query = db.query(ReminderTask).filter(ReminderTask.is_deleted.is_(False), ReminderTask.receiver_id == current_user.id)
    if biz_type:
        query = query.filter(ReminderTask.biz_type == biz_type)
    if status:
        query = query.filter(ReminderTask.status == status)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(ReminderTask.title.ilike(pattern), ReminderTask.content.ilike(pattern), ReminderTask.biz_title.ilike(pattern)))
    if start_time:
        query = query.filter(ReminderTask.reminder_time >= start_time)
    if end_time:
        query = query.filter(ReminderTask.reminder_time <= end_time)
    total = query.count()
    rows = query.order_by(ReminderTask.reminder_time.asc(), ReminderTask.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    receiver_map = _get_user_profile_map(db, {row.receiver_id for row in rows})
    return [serialize_reminder_task(row, receiver_name=receiver_map.get(row.receiver_id, {}).get("name")) for row in rows], total


def list_reminder_tasks_for_crm(
    db: Session,
    current_user: UnifiedUser,
    reminder_type: str | None = None,
    biz_type: str | None = None,
    owner_id: int | None = None,
    reminder_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List CRM reminder rows from independent reminder tasks."""
    query = db.query(ReminderTask).filter(
        ReminderTask.is_deleted.is_(False),
        ReminderTask.status == "PENDING",
        ReminderTask.biz_type.in_(["c_lead", "c_customer"]),
    )
    query = query.filter(or_(ReminderTask.receiver_id == current_user.id, ReminderTask.creator_id == current_user.id))
    if biz_type:
        normalized_biz_type = {"lead": "c_lead", "customer": "c_customer"}.get(biz_type, biz_type)
        query = query.filter(ReminderTask.biz_type == normalized_biz_type)
    if owner_id:
        query = query.filter(ReminderTask.receiver_id == owner_id)
    if reminder_date:
        query = query.filter(ReminderTask.reminder_time.like(f"{reminder_date}%"))
    rows = query.order_by(ReminderTask.reminder_time.asc(), ReminderTask.id.asc()).all()
    items = [_crm_reminder_row(row) for row in rows]
    stats = {
        "total": len(items),
        "overdue": sum(1 for row in items if row["reminderType"] == "overdue"),
        "today": sum(1 for row in items if row["reminderType"] == "today"),
        "tomorrow": sum(1 for row in items if row["reminderType"] == "tomorrow"),
        "future": sum(1 for row in items if row["reminderType"] == "future"),
        "week": sum(1 for row in items if row.get("isThisWeek")),
    }
    if reminder_type:
        items = [row for row in items if row["reminderType"] == reminder_type]
    receiver_map = _get_user_profile_map(db, {row["ownerId"] for row in items if row["ownerId"]})
    for row in items:
        row["ownerName"] = receiver_map.get(row["ownerId"], {}).get("name")
    total = len(items)
    return items[(page - 1) * page_size : page * page_size], total, stats


def _crm_reminder_row(task: ReminderTask) -> dict:
    """Convert reminder task into CRM reminder list row."""
    reminder_type, is_this_week = _reminder_type(task.reminder_time)
    return {
        "id": task.id,
        "bizType": "lead" if task.biz_type == "c_lead" else "customer",
        "bizId": task.biz_id,
        "bizName": task.biz_title,
        "title": task.title,
        "phone": None,
        "ownerId": task.receiver_id,
        "nextFollowTime": task.reminder_time,
        "reminderType": reminder_type,
        "reminderContent": task.content,
        "customerStatus": task.status,
        "isThisWeek": is_this_week,
    }


def _reminder_type(reminder_time: str) -> tuple[str, bool]:
    """Return reminder bucket and whether it belongs to this week."""
    parsed = _parse_datetime(reminder_time)
    today = date.today()
    if parsed < _now():
        bucket = "overdue"
    elif parsed.date() == today:
        bucket = "today"
    elif parsed.date() == today + timedelta(days=1):
        bucket = "tomorrow"
    else:
        bucket = "future"
    return bucket, today <= parsed.date() <= today + timedelta(days=7)


def _get_visible_task(db: Session, task_id: int, current_user: UnifiedUser) -> ReminderTask:
    """Return one visible reminder task or raise an error."""
    task = db.query(ReminderTask).filter(ReminderTask.id == task_id, ReminderTask.is_deleted.is_(False)).first()
    if task is None:
        raise AppError("REMINDER-NOT_FOUND-001", "提醒任务不存在", 404)
    if task.receiver_id != current_user.id and task.creator_id != current_user.id:
        _resolve_biz_snapshot(db, task.biz_type, task.biz_id, current_user)
    return task


def _get_task_for_update(db: Session, task_id: int, current_user: UnifiedUser) -> ReminderTask:
    """Return one reminder task that current user can update."""
    task = _get_visible_task(db, task_id, current_user)
    if task.receiver_id != current_user.id and task.creator_id != current_user.id:
        raise AppError("REMINDER-FORBIDDEN-001", "无权修改该提醒任务", 403)
    return task
