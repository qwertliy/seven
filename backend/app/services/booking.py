from datetime import datetime, time
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.booking import EducationSchedule, EducationSite
from app.schemas.booking import (
    EducationScheduleCreateRequest,
    EducationScheduleUpdateRequest,
    EducationSiteCreateRequest,
    EducationSiteUpdateRequest,
)


def _normalize_text(value: str | None) -> str | None:
    """Return trimmed text or None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _serialize_time(value: datetime | None) -> str | None:
    """Serialize a datetime value for API responses."""
    return value.isoformat() if value else None


def serialize_site(item: EducationSite) -> dict[str, Any]:
    """Serialize one education site row."""
    return {
        "id": item.id,
        "siteCode": item.site_code,
        "siteName": item.site_name,
        "contactPerson": item.contact_person,
        "contactPhone": item.contact_phone,
        "address": item.address,
        "capacity": item.capacity,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def serialize_schedule(item: EducationSchedule) -> dict[str, Any]:
    """Serialize one education schedule row."""
    return {
        "id": item.id,
        "courseName": item.course_name,
        "courseType": item.course_type,
        "teacherName": item.teacher_name,
        "siteId": item.site_id,
        "siteName": item.site_name,
        "startTime": _serialize_time(item.start_time),
        "endTime": _serialize_time(item.end_time),
        "capacity": item.capacity,
        "bookedCount": item.booked_count,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_time(item.created_at),
        "updatedAt": _serialize_time(item.updated_at),
    }


def _get_site_or_404(db: Session, site_id: int) -> EducationSite:
    """Return one active site by ID or raise an error."""
    item = (
        db.query(EducationSite)
        .filter(EducationSite.id == site_id, EducationSite.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-SITE-NOT-FOUND-001", "站点不存在", 404)
    return item


def _get_schedule_or_404(db: Session, schedule_id: int) -> EducationSchedule:
    """Return one schedule by ID or raise an error."""
    item = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.id == schedule_id, EducationSchedule.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-SCHEDULE-NOT-FOUND-001", "排课不存在", 404)
    return item


def _resolve_site_snapshot(db: Session, site_id: int | None) -> tuple[int | None, str | None]:
    """Resolve site ID and name snapshot for a schedule."""
    if site_id is None:
        return None, None
    site = _get_site_or_404(db, site_id)
    if site.status != "ACTIVE":
        raise AppError("EDU-SITE-DISABLED-001", "请选择启用状态的站点", 400)
    return site.id, site.site_name


def _assert_site_code_unique(db: Session, site_code: str, exclude_id: int | None = None) -> None:
    """Ensure one site code is unique among non-deleted sites."""
    query = db.query(EducationSite).filter(
        EducationSite.site_code == site_code,
        EducationSite.is_deleted.is_(False),
    )
    if exclude_id is not None:
        query = query.filter(EducationSite.id != exclude_id)
    if query.first() is not None:
        raise AppError("EDU-SITE-CODE-CONFLICT-001", "站点编码已存在", 409)


def _validate_schedule_time(start_time: datetime, end_time: datetime) -> None:
    """Validate schedule start and end time."""
    if end_time <= start_time:
        raise AppError("EDU-SCHEDULE-TIME-001", "结束时间必须晚于开始时间", 400)


def _site_diff(before: dict[str, Any] | None, after: EducationSite) -> dict[str, Any]:
    """Build a compact site change summary."""
    after_data = serialize_site(after)
    return {"before": before, "after": after_data}


def _schedule_diff(before: dict[str, Any] | None, after: EducationSchedule) -> dict[str, Any]:
    """Build a compact schedule change summary."""
    after_data = serialize_schedule(after)
    return {"before": before, "after": after_data}


def list_sites(
    db: Session,
    *,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationSite], int]:
    """List education sites with pagination."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSite.site_code.ilike(like),
                EducationSite.site_name.ilike(like),
                EducationSite.contact_person.ilike(like),
                EducationSite.contact_phone.ilike(like),
                EducationSite.address.ilike(like),
            )
        )
    if status:
        query = query.filter(EducationSite.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationSite.sort.asc(), EducationSite.created_at.desc(), EducationSite.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def list_site_options(db: Session, *, keyword: str | None = None, status: str = "ACTIVE") -> list[dict[str, Any]]:
    """Return site options for selectors."""
    query = db.query(EducationSite).filter(EducationSite.is_deleted.is_(False))
    if status:
        query = query.filter(EducationSite.status == status)
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationSite.site_code.ilike(like), EducationSite.site_name.ilike(like)))
    rows = query.order_by(EducationSite.sort.asc(), EducationSite.created_at.desc(), EducationSite.id.desc()).limit(100).all()
    return [{"id": item.id, "siteName": item.site_name, "siteCode": item.site_code} for item in rows]


def create_site(db: Session, payload: EducationSiteCreateRequest, operator_id: int) -> EducationSite:
    """Create one education site."""
    _assert_site_code_unique(db, payload.site_code)
    item = EducationSite(
        site_code=payload.site_code,
        site_name=payload.site_name,
        contact_person=_normalize_text(payload.contact_person),
        contact_phone=_normalize_text(payload.contact_phone),
        address=_normalize_text(payload.address),
        capacity=payload.capacity,
        sort=payload.sort,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"新增站点【{item.site_name}】")
    set_audit_diff(_site_diff(None, item))
    return item


def update_site(db: Session, site_id: int, payload: EducationSiteUpdateRequest, operator_id: int) -> EducationSite:
    """Update one education site."""
    item = _get_site_or_404(db, site_id)
    before = serialize_site(item)
    _assert_site_code_unique(db, payload.site_code, exclude_id=site_id)
    item.site_code = payload.site_code
    item.site_name = payload.site_name
    item.contact_person = _normalize_text(payload.contact_person)
    item.contact_phone = _normalize_text(payload.contact_phone)
    item.address = _normalize_text(payload.address)
    item.capacity = payload.capacity
    item.sort = payload.sort
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    db.query(EducationSchedule).filter(
        EducationSchedule.site_id == item.id,
        EducationSchedule.is_deleted.is_(False),
    ).update(
        {EducationSchedule.site_name: item.site_name, EducationSchedule.updated_by: operator_id},
        synchronize_session=False,
    )
    db.commit()
    db.refresh(item)
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"修改站点【{item.site_name}】")
    set_audit_diff(_site_diff(before, item))
    return item


def delete_site(db: Session, site_id: int, operator_id: int) -> None:
    """Soft delete one education site."""
    item = _get_site_or_404(db, site_id)
    has_schedule = (
        db.query(EducationSchedule)
        .filter(EducationSchedule.site_id == site_id, EducationSchedule.is_deleted.is_(False))
        .first()
        is not None
    )
    if has_schedule:
        raise AppError("EDU-SITE-HAS-SCHEDULE-001", "该站点已有排课，不能删除", 400)
    before = serialize_site(item)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_site", item.id, item.site_name)
    set_audit_content(f"删除站点【{item.site_name}】")
    set_audit_diff({"before": before})


def list_schedules(
    db: Session,
    *,
    keyword: str | None = None,
    course_type: str | None = None,
    teacher_name: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationSchedule], int]:
    """List education schedules with pagination."""
    query = db.query(EducationSchedule).filter(EducationSchedule.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(
            or_(
                EducationSchedule.course_name.ilike(like),
                EducationSchedule.teacher_name.ilike(like),
                EducationSchedule.site_name.ilike(like),
            )
        )
    if course_type:
        query = query.filter(EducationSchedule.course_type == course_type)
    if teacher_name:
        query = query.filter(EducationSchedule.teacher_name.ilike(f"%{teacher_name.strip()}%"))
    if site_id is not None:
        query = query.filter(EducationSchedule.site_id == site_id)
    if status:
        query = query.filter(EducationSchedule.status == status)
    if start_date:
        query = query.filter(EducationSchedule.start_time >= datetime.combine(datetime.fromisoformat(start_date).date(), time.min))
    if end_date:
        query = query.filter(EducationSchedule.start_time <= datetime.combine(datetime.fromisoformat(end_date).date(), time.max))
    total = query.count()
    rows = (
        query.order_by(EducationSchedule.created_at.desc(), EducationSchedule.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def get_schedule_stats(db: Session) -> dict[str, int]:
    """Return schedule summary counters."""
    today = datetime.now().date()
    today_start = datetime.combine(today, time.min)
    today_end = datetime.combine(today, time.max)
    base = db.query(EducationSchedule).filter(EducationSchedule.is_deleted.is_(False))
    return {
        "todayCount": base.filter(EducationSchedule.start_time >= today_start, EducationSchedule.start_time <= today_end).count(),
        "totalCount": base.count(),
        "pendingCount": base.filter(EducationSchedule.status == "PENDING").count(),
        "activeSiteCount": db.query(EducationSite).filter(EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE").count(),
    }


def create_schedule(db: Session, payload: EducationScheduleCreateRequest, operator_id: int) -> EducationSchedule:
    """Create one education schedule."""
    _validate_schedule_time(payload.start_time, payload.end_time)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    item = EducationSchedule(
        course_name=payload.course_name,
        course_type=payload.course_type,
        teacher_name=_normalize_text(payload.teacher_name),
        site_id=site_id,
        site_name=site_name,
        start_time=payload.start_time,
        end_time=payload.end_time,
        capacity=payload.capacity,
        booked_count=payload.booked_count,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"新增排课【{item.course_name}】")
    set_audit_diff(_schedule_diff(None, item))
    return item


def update_schedule(db: Session, schedule_id: int, payload: EducationScheduleUpdateRequest, operator_id: int) -> EducationSchedule:
    """Update one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    _validate_schedule_time(payload.start_time, payload.end_time)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    item.course_name = payload.course_name
    item.course_type = payload.course_type
    item.teacher_name = _normalize_text(payload.teacher_name)
    item.site_id = site_id
    item.site_name = site_name
    item.start_time = payload.start_time
    item.end_time = payload.end_time
    item.capacity = payload.capacity
    item.booked_count = payload.booked_count
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    db.refresh(item)
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"修改排课【{item.course_name}】")
    set_audit_diff(_schedule_diff(before, item))
    return item


def delete_schedule(db: Session, schedule_id: int, operator_id: int) -> None:
    """Soft delete one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_schedule", item.id, item.course_name)
    set_audit_content(f"删除排课【{item.course_name}】")
    set_audit_diff({"before": before})
