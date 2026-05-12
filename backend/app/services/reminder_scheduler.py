from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.business import Notification, ReminderTask, ReminderTaskSchedule
from app.services.notifications import create_notification, send_feishu_notification
from app.services.reminders import _biz_link_url


def dispatch_due_reminder_schedules(
    db: Session,
    *,
    batch_size: int = 50,
    max_retry_count: int = 3,
) -> dict[str, Any]:
    """Dispatch due reminder schedules into site and Feishu notifications."""
    now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = (
        db.query(ReminderTaskSchedule, ReminderTask)
        .join(ReminderTask, ReminderTask.id == ReminderTaskSchedule.reminder_task_id)
        .filter(
            ReminderTaskSchedule.status.in_(["PENDING", "FAILED"]),
            ReminderTaskSchedule.trigger_time <= now_text,
            ReminderTaskSchedule.retry_count < max_retry_count,
            ReminderTask.status == "PENDING",
            ReminderTask.is_deleted.is_(False),
        )
        .order_by(ReminderTaskSchedule.trigger_time.asc(), ReminderTaskSchedule.id.asc())
        .with_for_update(skip_locked=True)
        .limit(batch_size)
        .all()
    )

    stats = {
        "scanned": len(rows),
        "sent": 0,
        "failed": 0,
        "skipped": 0,
    }
    for schedule, task in rows:
        try:
            _dispatch_one_schedule(db, schedule, task)
            stats["sent"] += 1
        except Exception as exc:
            schedule.status = "FAILED"
            schedule.retry_count = (schedule.retry_count or 0) + 1
            schedule.last_error = str(exc)[:2000]
            db.add(schedule)
            db.commit()
            stats["failed"] += 1
    return stats


def _dispatch_one_schedule(db: Session, schedule: ReminderTaskSchedule, task: ReminderTask) -> None:
    """Dispatch one due reminder schedule and update schedule status."""
    notification = None
    if schedule.site_notification_id:
        notification = (
            db.query(Notification)
            .filter(
                Notification.id == schedule.site_notification_id,
                Notification.is_deleted.is_(False),
            )
            .first()
        )
    if notification is None:
        notification = create_notification(
            db,
            message_type="REMINDER",
            title=_schedule_title(task, schedule),
            content=task.content,
            receiver_id=task.receiver_id,
            sender_id=task.creator_id,
            biz_type=task.biz_type,
            biz_id=task.biz_id,
            link_url=_biz_link_url(task.biz_type, task.biz_id),
            operator_id=task.creator_id,
        )
        db.flush()
        schedule.site_notification_id = notification.id

    feishu_result = send_feishu_notification(db, notification)
    schedule.status = "SENT"
    schedule.sent_at = datetime.now(UTC)
    schedule.last_error = None if feishu_result.get("sent") or feishu_result.get("reason") else schedule.last_error
    db.add(schedule)
    db.commit()


def _schedule_title(task: ReminderTask, schedule: ReminderTaskSchedule) -> str:
    """Build notification title for one reminder schedule."""
    prefix_map = {
        "BEFORE_1_DAY": "提前一天提醒",
        "BEFORE_1_HOUR": "提前一小时提醒",
        "ON_TIME": "到点提醒",
    }
    prefix = prefix_map.get(schedule.trigger_type, "提醒")
    return f"{prefix}：{task.title}"
