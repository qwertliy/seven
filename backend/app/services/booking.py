from datetime import datetime, time
from typing import Any

from sqlalchemy import String, cast, or_
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.booking import EducationSchedule, EducationSite, EducationTeacher, EducationTeacherSite
from app.schemas.booking import (
    EducationScheduleCreateRequest,
    EducationScheduleUpdateRequest,
    EducationSiteCreateRequest,
    EducationSiteUpdateRequest,
    EducationTeacherCreateRequest,
    EducationTeacherUpdateRequest,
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
        "teacherId": item.teacher_id,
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


def _serialize_teacher_site(item: EducationTeacherSite) -> dict[str, Any]:
    """Serialize one teacher teaching site row."""
    return {"siteId": item.site_id, "siteName": item.site_name}


def serialize_teacher(item: EducationTeacher, sites: list[EducationTeacherSite] | None = None) -> dict[str, Any]:
    """Serialize one education teacher row."""
    site_items = sites if sites is not None else []
    return {
        "id": item.id,
        "teacherName": item.teacher_name,
        "teacherType": item.teacher_type,
        "userId": item.user_id,
        "phone": item.phone,
        "avatarUrl": item.avatar_url,
        "subjects": item.subjects or [],
        "sites": [_serialize_teacher_site(site) for site in site_items],
        "siteIds": [site.site_id for site in site_items],
        "courseCount": item.course_count,
        "studentCount": item.student_count,
        "rating": float(item.rating) if item.rating is not None else None,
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


def _get_teacher_or_404(db: Session, teacher_id: int) -> EducationTeacher:
    """Return one teacher by ID or raise an error."""
    item = (
        db.query(EducationTeacher)
        .filter(EducationTeacher.id == teacher_id, EducationTeacher.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("EDU-TEACHER-NOT-FOUND-001", "讲师不存在", 404)
    return item


def _get_user_or_404(db: Session, user_id: int) -> UnifiedUser:
    """Return one active system user by ID or raise an error."""
    item = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id == user_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .first()
    )
    if item is None:
        raise AppError("EDU-TEACHER-USER-NOT-FOUND-001", "系统老师不存在或已停用", 404)
    return item


def _resolve_site_snapshot(db: Session, site_id: int | None) -> tuple[int | None, str | None]:
    """Resolve site ID and name snapshot for a schedule."""
    if site_id is None:
        return None, None
    site = _get_site_or_404(db, site_id)
    if site.status != "ACTIVE":
        raise AppError("EDU-SITE-DISABLED-001", "请选择启用状态的站点", 400)
    return site.id, site.site_name


def _resolve_teacher_snapshot(db: Session, teacher_id: int | None, teacher_name: str | None) -> tuple[int | None, str | None]:
    """Resolve teacher system user ID and display name for one schedule."""
    if teacher_id is None:
        return None, _normalize_text(teacher_name)
    user = _get_user_or_404(db, teacher_id)
    return user.id, user.real_name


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


def _teacher_diff(before: dict[str, Any] | None, after: EducationTeacher, sites: list[EducationTeacherSite]) -> dict[str, Any]:
    """Build a compact teacher change summary."""
    after_data = serialize_teacher(after, sites)
    return {"before": before, "after": after_data}


def _teacher_site_map(db: Session, teacher_ids: list[int]) -> dict[int, list[EducationTeacherSite]]:
    """Return teacher teaching sites grouped by teacher ID."""
    if not teacher_ids:
        return {}
    rows = (
        db.query(EducationTeacherSite)
        .filter(EducationTeacherSite.teacher_id.in_(teacher_ids))
        .order_by(EducationTeacherSite.id.asc())
        .all()
    )
    result: dict[int, list[EducationTeacherSite]] = {}
    for row in rows:
        result.setdefault(row.teacher_id, []).append(row)
    return result


def get_teacher_sites(db: Session, teacher_id: int) -> list[EducationTeacherSite]:
    """Return one teacher's teaching site rows."""
    return _teacher_site_map(db, [teacher_id]).get(teacher_id, [])


def _replace_teacher_sites(db: Session, teacher: EducationTeacher, site_ids: list[int]) -> list[EducationTeacherSite]:
    """Replace one teacher's selectable teaching sites."""
    normalized_ids = list(dict.fromkeys(site_ids))
    db.query(EducationTeacherSite).filter(EducationTeacherSite.teacher_id == teacher.id).delete(synchronize_session=False)
    if not normalized_ids:
        return []
    sites = (
        db.query(EducationSite)
        .filter(EducationSite.id.in_(normalized_ids), EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE")
        .all()
    )
    site_map = {site.id: site for site in sites}
    missing_ids = [site_id for site_id in normalized_ids if site_id not in site_map]
    if missing_ids:
        raise AppError("EDU-TEACHER-SITE-INVALID-001", "请选择有效的启用教学站点", 400)
    rows: list[EducationTeacherSite] = []
    for site_id in normalized_ids:
        site = site_map[site_id]
        row = EducationTeacherSite(teacher_id=teacher.id, site_id=site.id, site_name=site.site_name)
        db.add(row)
        rows.append(row)
    db.flush()
    return rows


def _course_count_by_teacher(db: Session, teacher_ids: list[int], teacher_names: list[str]) -> dict[str, int]:
    """Return schedule counts grouped by teacher id or fallback teacher name."""
    result: dict[str, int] = {}
    if teacher_ids:
        rows = (
            db.query(EducationSchedule.teacher_id, EducationSchedule.id)
            .filter(
                EducationSchedule.teacher_id.in_(teacher_ids),
                EducationSchedule.is_deleted.is_(False),
            )
            .all()
        )
        for teacher_id, _schedule_id in rows:
            result[f"id:{teacher_id}"] = result.get(f"id:{teacher_id}", 0) + 1
    normalized_names = [name for name in teacher_names if name]
    if normalized_names:
        rows = (
            db.query(EducationSchedule.teacher_name, EducationSchedule.id)
            .filter(
                EducationSchedule.teacher_id.is_(None),
                EducationSchedule.teacher_name.in_(normalized_names),
                EducationSchedule.is_deleted.is_(False),
            )
            .all()
        )
        for teacher_name, _schedule_id in rows:
            result[f"name:{teacher_name}"] = result.get(f"name:{teacher_name}", 0) + 1
    return result


def _apply_teacher_course_counts(db: Session, teachers: list[EducationTeacher]) -> None:
    """Refresh transient teacher course counts from schedules."""
    user_ids = [item.user_id for item in teachers if item.user_id is not None]
    names = [item.teacher_name for item in teachers]
    count_map = _course_count_by_teacher(db, user_ids, names)
    for item in teachers:
        count = 0
        if item.user_id is not None:
            count = count_map.get(f"id:{item.user_id}", 0)
        if count == 0:
            count = count_map.get(f"name:{item.teacher_name}", 0)
        set_committed_value(item, "course_count", count)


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


def list_teachers(
    db: Session,
    *,
    keyword: str | None = None,
    teacher_type: str | None = None,
    subject: str | None = None,
    site_id: int | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[EducationTeacher], int, dict[int, list[EducationTeacherSite]]]:
    """List education teachers with pagination."""
    query = db.query(EducationTeacher).filter(EducationTeacher.is_deleted.is_(False))
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        like = f"%{normalized_keyword}%"
        query = query.filter(or_(EducationTeacher.teacher_name.ilike(like), EducationTeacher.phone.ilike(like)))
    if teacher_type:
        query = query.filter(EducationTeacher.teacher_type == teacher_type)
    normalized_subject = _normalize_text(subject)
    if normalized_subject:
        query = query.filter(cast(EducationTeacher.subjects, String).ilike(f'%"{normalized_subject}"%'))
    if site_id is not None:
        query = query.join(EducationTeacherSite, EducationTeacherSite.teacher_id == EducationTeacher.id).filter(EducationTeacherSite.site_id == site_id)
    if status:
        query = query.filter(EducationTeacher.status == status)
    total = query.count()
    rows = (
        query.order_by(EducationTeacher.created_at.desc(), EducationTeacher.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    _apply_teacher_course_counts(db, rows)
    site_map = _teacher_site_map(db, [item.id for item in rows])
    return rows, total, site_map


def get_teacher_stats(db: Session) -> dict[str, int | float]:
    """Return teacher summary counters."""
    base = db.query(EducationTeacher).filter(EducationTeacher.is_deleted.is_(False))
    teachers = base.all()
    _apply_teacher_course_counts(db, teachers)
    total = base.count()
    rating_rows = [float(row[0]) for row in base.with_entities(EducationTeacher.rating).filter(EducationTeacher.rating.isnot(None)).all()]
    average_rating = round(sum(rating_rows) / len(rating_rows), 1) if rating_rows else 0
    return {
        "totalCount": total,
        "fullTimeCount": base.filter(EducationTeacher.teacher_type == "FULL_TIME").count(),
        "partTimeCount": base.filter(EducationTeacher.teacher_type == "PART_TIME").count(),
        "averageRating": average_rating,
    }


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
    teacher_id, teacher_name = _resolve_teacher_snapshot(db, payload.teacher_id, payload.teacher_name)
    item = EducationSchedule(
        course_name=payload.course_name,
        course_type=payload.course_type,
        teacher_id=teacher_id,
        teacher_name=teacher_name,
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


def create_teacher(db: Session, payload: EducationTeacherCreateRequest, operator_id: int) -> EducationTeacher:
    """Create one education teacher."""
    if payload.user_id is not None:
        _get_user_or_404(db, payload.user_id)
    item = EducationTeacher(
        teacher_name=payload.teacher_name,
        teacher_type=payload.teacher_type,
        user_id=payload.user_id,
        phone=_normalize_text(payload.phone),
        avatar_url=_normalize_text(payload.avatar_url),
        subjects=payload.subjects,
        course_count=0,
        student_count=payload.student_count,
        rating=payload.rating,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    sites = _replace_teacher_sites(db, item, payload.site_ids)
    db.commit()
    db.refresh(item)
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"新增讲师【{item.teacher_name}】")
    set_audit_diff(_teacher_diff(None, item, sites))
    return item


def update_schedule(db: Session, schedule_id: int, payload: EducationScheduleUpdateRequest, operator_id: int) -> EducationSchedule:
    """Update one education schedule."""
    item = _get_schedule_or_404(db, schedule_id)
    before = serialize_schedule(item)
    _validate_schedule_time(payload.start_time, payload.end_time)
    site_id, site_name = _resolve_site_snapshot(db, payload.site_id)
    teacher_id, teacher_name = _resolve_teacher_snapshot(db, payload.teacher_id, payload.teacher_name)
    item.course_name = payload.course_name
    item.course_type = payload.course_type
    item.teacher_id = teacher_id
    item.teacher_name = teacher_name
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


def update_teacher(db: Session, teacher_id: int, payload: EducationTeacherUpdateRequest, operator_id: int) -> EducationTeacher:
    """Update one education teacher."""
    item = _get_teacher_or_404(db, teacher_id)
    before = serialize_teacher(item, _teacher_site_map(db, [teacher_id]).get(teacher_id, []))
    if payload.user_id is not None:
        _get_user_or_404(db, payload.user_id)
    item.teacher_name = payload.teacher_name
    item.teacher_type = payload.teacher_type
    item.user_id = payload.user_id
    item.phone = _normalize_text(payload.phone)
    item.avatar_url = _normalize_text(payload.avatar_url)
    item.subjects = payload.subjects
    item.student_count = payload.student_count
    item.rating = payload.rating
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = operator_id
    db.add(item)
    db.flush()
    sites = _replace_teacher_sites(db, item, payload.site_ids)
    db.commit()
    db.refresh(item)
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"修改讲师【{item.teacher_name}】")
    set_audit_diff(_teacher_diff(before, item, sites))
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


def delete_teacher(db: Session, teacher_id: int, operator_id: int) -> None:
    """Soft delete one education teacher."""
    item = _get_teacher_or_404(db, teacher_id)
    before = serialize_teacher(item, _teacher_site_map(db, [teacher_id]).get(teacher_id, []))
    item.is_deleted = True
    item.updated_by = operator_id
    db.add(item)
    db.commit()
    set_audit_target("education_teacher", item.id, item.teacher_name)
    set_audit_content(f"删除讲师【{item.teacher_name}】")
    set_audit_diff({"before": before})
