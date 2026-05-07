from datetime import datetime

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.auth import UnifiedUser
from app.models.business import COrder, Student
from app.models.certificate import Certificate
from app.services.crm import _get_scope_user_ids, _get_user_profile_map


STUDENT_SCOPE_MODULE = "education:student:menu"


def _money(value: object | None) -> float:
    """Convert a nullable amount into a JSON-safe float."""
    return float(value or 0)


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _apply_student_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data permission to a student query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(Student.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(
        or_(
            Student.owner_id.in_(sorted_ids),
            Student.source_owner_id.in_(sorted_ids),
            Student.recruiter_id.in_(sorted_ids),
            Student.created_by.in_(sorted_ids),
        )
    )


def _student_order_counts(db: Session, student_ids: list[int]) -> dict[int, int]:
    """Return non-deleted order counts keyed by student id."""
    if not student_ids:
        return {}
    rows = (
        db.query(COrder.student_id, func.count(COrder.id))
        .filter(COrder.student_id.in_(student_ids), COrder.is_deleted.is_(False))
        .group_by(COrder.student_id)
        .all()
    )
    return {int(student_id): int(count) for student_id, count in rows if student_id is not None}


def student_order_preview_map(db: Session, student_ids: list[int]) -> dict[int, list[dict]]:
    """Return compact order previews grouped by student id."""
    if not student_ids:
        return {}
    rows = (
        db.query(COrder)
        .filter(COrder.student_id.in_(student_ids), COrder.is_deleted.is_(False))
        .order_by(COrder.student_id.asc(), COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        if row.student_id is None:
            continue
        grouped.setdefault(row.student_id, []).append(serialize_student_order_preview(row))
    return grouped


def _latest_order_map(db: Session, students: list[Student]) -> dict[int, COrder]:
    """Return latest orders keyed by order id."""
    order_ids = [item.latest_order_id for item in students if item.latest_order_id]
    if not order_ids:
        return {}
    return {
        item.id: item
        for item in db.query(COrder)
        .filter(COrder.id.in_(order_ids), COrder.is_deleted.is_(False))
        .all()
    }


def serialize_student_order_preview(item: COrder) -> dict:
    """Serialize one compact student order preview."""
    return {
        "id": item.id,
        "orderNo": item.order_no,
        "productId": item.product_id,
        "productName": item.product_name,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "paymentStatus": item.payment_status,
        "status": item.status,
        "enrollmentStatus": item.enrollment_status,
        "examStatus": item.exam_status,
        "refundStatus": item.refund_status,
        "createdAt": _serialize_timestamp(item.created_at),
    }


def serialize_student_list_item(
    item: Student,
    latest_order: COrder | None,
    owner_name: str | None,
    source_owner_name: str | None,
    order_count: int,
    order_previews: list[dict],
) -> dict:
    """Serialize one student master record for the admin list page."""
    return {
        "id": item.id,
        "studentNo": item.student_no,
        "studentName": item.student_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "gender": item.gender,
        "age": item.age,
        "wechat": item.wechat,
        "studentStatus": item.student_status,
        "orderCount": order_count,
        "orderPreviews": order_previews,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "sourceOwnerId": item.source_owner_id,
        "sourceOwnerName": source_owner_name,
        "latestOrderId": latest_order.id if latest_order else None,
        "latestOrderNo": latest_order.order_no if latest_order else None,
        "latestProductId": latest_order.product_id if latest_order else None,
        "latestProductName": latest_order.product_name if latest_order else None,
        "latestCertificateId": latest_order.certificate_id if latest_order else None,
        "latestCertificateName": latest_order.certificate_name if latest_order else None,
        "latestPaymentStatus": latest_order.payment_status if latest_order else None,
        "latestOrderStatus": latest_order.status if latest_order else None,
        "latestEnrollmentStatus": latest_order.enrollment_status if latest_order else None,
        "latestExamStatus": latest_order.exam_status if latest_order else None,
        "latestRefundStatus": latest_order.refund_status if latest_order else None,
        "latestAmount": _money(latest_order.amount) if latest_order else 0,
        "latestPaidAmount": _money(latest_order.paid_amount) if latest_order else 0,
        "firstEnrolledAt": _serialize_timestamp(item.first_enrolled_at),
        "lastEnrolledAt": _serialize_timestamp(item.last_enrolled_at),
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_students(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    student_status: str | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    enrolled_start: str | None = None,
    enrolled_end: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int, dict]:
    """List student master records with backend pagination and filters."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    query = db.query(Student).filter(Student.is_deleted.is_(False))
    summary_query = db.query(Student).filter(Student.is_deleted.is_(False))
    query = _apply_student_scope(query, visible_user_ids)
    summary_query = _apply_student_scope(summary_query, visible_user_ids)

    if keyword:
        like = f"%{keyword}%"
        keyword_filter = or_(
            Student.student_name.ilike(like),
            Student.phone.ilike(like),
            Student.id_card_no.ilike(like),
            Student.student_no.ilike(like),
        )
        query = query.filter(keyword_filter)
        summary_query = summary_query.filter(keyword_filter)
    if student_status:
        query = query.filter(Student.student_status == student_status)
        summary_query = summary_query.filter(Student.student_status == student_status)
    if enrolled_start:
        query = query.filter(Student.first_enrolled_at >= enrolled_start)
        summary_query = summary_query.filter(Student.first_enrolled_at >= enrolled_start)
    if enrolled_end:
        query = query.filter(Student.first_enrolled_at <= enrolled_end)
        summary_query = summary_query.filter(Student.first_enrolled_at <= enrolled_end)
    if product_id or certificate_id or work_type_id or work_level_id or work_direction_id:
        order_filter = db.query(COrder.student_id).filter(COrder.is_deleted.is_(False))
        if product_id:
            order_filter = order_filter.filter(COrder.product_id == product_id)
        if certificate_id:
            order_filter = order_filter.filter(COrder.certificate_id == certificate_id)
        if work_type_id or work_level_id or work_direction_id:
            order_filter = order_filter.join(Certificate, COrder.certificate_id == Certificate.id).filter(
                Certificate.is_deleted.is_(False),
                Certificate.status == "ACTIVE",
            )
            if work_type_id:
                order_filter = order_filter.filter(Certificate.work_type_id == work_type_id)
            if work_level_id:
                order_filter = order_filter.filter(Certificate.work_level_id == work_level_id)
            if work_direction_id:
                order_filter = order_filter.filter(Certificate.work_direction_id == work_direction_id)
        student_id_subquery = order_filter.distinct().subquery()
        query = query.filter(Student.id.in_(student_id_subquery))
        summary_query = summary_query.filter(Student.id.in_(student_id_subquery))

    total = query.count()
    rows = query.order_by(Student.created_at.desc(), Student.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    latest_order_map = _latest_order_map(db, rows)
    order_count_map = _student_order_counts(db, [item.id for item in rows])
    order_preview_map = student_order_preview_map(db, [item.id for item in rows])
    user_ids = {item.owner_id for item in rows if item.owner_id} | {item.source_owner_id for item in rows if item.source_owner_id}
    owner_map = _get_user_profile_map(db, user_ids)
    stats = {
        "total": summary_query.count(),
        "activeCount": summary_query.filter(Student.student_status == "ACTIVE").count(),
        "pendingCount": summary_query.filter(Student.student_status == "PENDING").count(),
        "completedCount": summary_query.filter(Student.student_status == "COMPLETED").count(),
        "refundedCount": summary_query.filter(Student.student_status == "REFUNDED").count(),
    }
    return [
        serialize_student_list_item(
            item,
            latest_order_map.get(item.latest_order_id or -1),
            owner_map.get(item.owner_id or -1, {}).get("name"),
            owner_map.get(item.source_owner_id or -1, {}).get("name"),
            order_count_map.get(item.id, item.order_count),
            order_preview_map.get(item.id, []),
        )
        for item in rows
    ], total, stats
