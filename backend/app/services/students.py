from datetime import UTC, datetime, time
import re
from zoneinfo import ZoneInfo

from sqlalchemy import String, case, cast, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalInstance
from app.models.auth import UnifiedUser
from app.models.booking import EducationClass
from app.models.business import (
    COrder,
    CContract,
    COrderProductChangeApplication,
    FinanceInvoiceApplication,
    FinanceSupplierExpense,
    FinanceSupplierExpenseApplication,
    FinanceSupplierExpenseApplicationItem,
    Student,
    SystemSupplier,
    SystemSupplierProductPrice,
)
from app.models.certificate import Certificate
from app.models.product import CourseProduct, EducationCourse, EducationCourseChapter, EducationCourseLesson, EducationCourseStudyRecord
from app.schemas.students import StudentOrderSupplierAssignRequest, StudentSaveRequest, StudentUpdateRequest
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.storage import create_private_access_url


STUDENT_SCOPE_MODULE = "education:student:menu"
STUDENT_STATUSES = {"ACTIVE", "PENDING", "COMPLETED", "REFUNDED"}
GENDERS = {"0", "1", "2"}
STUDENT_STATUS_LABELS = {
    "ACTIVE": "在学",
    "PENDING": "待入学",
    "COMPLETED": "已结业",
    "REFUNDED": "已退费",
}
GENDER_LABELS = {"0": "未知", "1": "男", "2": "女"}
STUDENT_REGION_OPTIONS = {"主城", "区县", "省外"}
ID_CARD_PATTERN = r"(^\d{15}$)|(^\d{17}[\dXx]$)"
EFFECTIVE_ORDER_STATUSES = {"PAID", "PARTIAL_PAID", "FREE_SERVICE", "EFFECTIVE_PENDING_PAYMENT", "PENDING_EXTRA_PAYMENT"}
DETAIL_ENROLLED_PENDING_STATUSES = {"PENDING_PAY"}
DETAIL_ENROLLED_PENDING_PAYMENT_STATUSES = {"UNPAID", "PENDING_PAY"}
DETAIL_ENROLLED_EXCLUDED_STATUSES = {"CANCELLED", "CANCELED", "REFUNDED"}
LOCAL_TIMEZONE = ZoneInfo("Asia/Shanghai")
ACTIVE_PRODUCT_CHANGE_STATUSES = {
    "PENDING_APPROVAL",
    "APPROVING",
    "PENDING_EXTRA_PAYMENT",
    "EXTRA_PAYMENT_PENDING_CONFIRM",
    "PENDING_REFUND",
    "REFUNDING",
    "FINANCE_PENDING",
    "READY_TO_APPLY",
}
C_ORDER_APPROVAL_BIZ_TYPE_LABELS = {
    "crm_c_free_service": "免费服务审批",
    "crm_c_service_first": "先服务后收费审批",
    "crm_c_order_fund_ledger": "订单流水确认审批",
    "crm_c_order_product_change": "产品变更审批",
    "crm_c_order_student_replacement": "订单换人审批",
}


def _is_legacy_student_order_expr():
    """Return SQL condition that identifies orders migrated from legacy students."""
    return or_(COrder.source_type == "legacy_student", COrder.legacy_student_id.isnot(None), COrder.legacy_student_num.isnot(None))


def _is_legacy_student_order(item: COrder) -> bool:
    """Return whether one order was migrated from a legacy student row."""
    return item.source_type == "legacy_student" or item.legacy_student_id is not None or bool(item.legacy_student_num)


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


def _student_order_contract_map(db: Session, order_ids: list[int]) -> dict[int, CContract]:
    """Return active C-contracts keyed by order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    rows = (
        db.query(CContract)
        .filter(CContract.order_id.in_(normalized_order_ids), CContract.is_deleted.is_(False))
        .order_by(CContract.created_at.desc(), CContract.id.desc())
        .all()
    )
    result: dict[int, CContract] = {}
    for row in rows:
        result.setdefault(row.order_id, row)
    return result


def _student_order_class_name_map(db: Session, class_ids: list[int]) -> dict[int, str]:
    """Return active education class names keyed by class id."""
    normalized_class_ids = [int(class_id) for class_id in dict.fromkeys(class_ids) if class_id]
    if not normalized_class_ids:
        return {}
    rows = (
        db.query(EducationClass.id, EducationClass.class_name)
        .filter(EducationClass.id.in_(normalized_class_ids), EducationClass.is_deleted.is_(False))
        .all()
    )
    return {row.id: row.class_name for row in rows}


def _student_order_product_change_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict]:
    """Return latest product-change state keyed by order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    rows = (
        db.query(
            COrderProductChangeApplication.order_id,
            COrderProductChangeApplication.application_no,
            COrderProductChangeApplication.approval_status,
            COrderProductChangeApplication.change_status,
        )
        .filter(
            COrderProductChangeApplication.order_id.in_(normalized_order_ids),
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .order_by(COrderProductChangeApplication.created_at.desc(), COrderProductChangeApplication.id.desc())
        .all()
    )
    result: dict[int, dict] = {}
    for row in rows:
        item = result.setdefault(
            row.order_id,
            {
                "latestProductChangeStatus": row.change_status,
                "latestProductChangeApprovalStatus": row.approval_status,
                "latestProductChangeApplicationNo": row.application_no,
                "hasActiveProductChange": False,
            },
        )
        if row.change_status in ACTIVE_PRODUCT_CHANGE_STATUSES:
            item["hasActiveProductChange"] = True
    return result


def _student_order_invoice_amount_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, float]]:
    """Return effective and approving invoice amounts keyed by order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    rows = (
        db.query(
            FinanceInvoiceApplication.order_id,
            FinanceInvoiceApplication.status,
            func.coalesce(func.sum(FinanceInvoiceApplication.invoice_amount), 0),
        )
        .filter(
            FinanceInvoiceApplication.order_id.in_(normalized_order_ids),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["APPROVING", "PENDING_ISSUE", "ISSUED"]),
        )
        .group_by(FinanceInvoiceApplication.order_id, FinanceInvoiceApplication.status)
        .all()
    )
    result: dict[int, dict[str, float]] = {}
    for order_id, status, amount in rows:
        item = result.setdefault(order_id, {"issued": 0.0, "approving": 0.0})
        if status == "ISSUED":
            item["issued"] += _money(amount)
        else:
            item["approving"] += _money(amount)
    return result


def _serialize_student_order_approval(instance: ApprovalInstance | None) -> dict | None:
    """Serialize one latest order-related approval summary."""
    if not instance:
        return None
    return {
        "id": instance.id,
        "instanceNo": instance.instance_no,
        "bizType": instance.biz_type,
        "bizTypeLabel": C_ORDER_APPROVAL_BIZ_TYPE_LABELS.get(instance.biz_type, instance.biz_type),
        "bizId": instance.biz_id,
        "bizCode": instance.biz_code,
        "title": instance.title,
        "status": instance.status,
        "currentNodeName": instance.current_node_name,
        "submittedAt": instance.submitted_at,
        "finishedAt": instance.finished_at,
        "createdAt": _serialize_timestamp(instance.created_at),
        "updatedAt": _serialize_timestamp(instance.updated_at),
    }


def _student_order_latest_approval_map(db: Session, order_ids: list[int]) -> dict[int, dict | None]:
    """Return latest direct order approval summary keyed by order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    rows = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type.in_(list(C_ORDER_APPROVAL_BIZ_TYPE_LABELS.keys())),
            ApprovalInstance.biz_id.in_(normalized_order_ids),
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    result: dict[int, dict | None] = {}
    for row in rows:
        result.setdefault(row.biz_id, _serialize_student_order_approval(row))
    return result


def _parse_date_boundary(value: str | None, *, end: bool = False) -> datetime | None:
    """Parse an ISO date or datetime into a query boundary."""
    if not value:
        return None
    normalized = value.strip()
    try:
        if len(normalized) <= 10:
            parsed_date = datetime.fromisoformat(normalized).date()
            return datetime.combine(parsed_date, time.max if end else time.min)
        return datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AppError("STUDENT-QUERY-DATE-INVALID", "注册时间格式不正确", 400) from exc


def _normalize_text(value: str | None) -> str | None:
    """Trim text and convert blank strings to None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_json(value: object | None) -> object | None:
    """Return JSON-compatible payloads while converting empty values to None."""
    if value in (None, "", [], {}):
        return None
    return value


def _is_temporary_file_url(value: object | None) -> bool:
    """Return whether a URL is a browser-only temporary object URL."""
    return isinstance(value, str) and value.startswith("blob:")


def _file_asset_payload(value: object | None) -> dict | None:
    """Convert a validated file asset model or dict into JSON payload."""
    if value in (None, "", {}, []):
        return None
    if hasattr(value, "model_dump"):
        data = value.model_dump(by_alias=True, exclude_none=True)
    elif isinstance(value, dict):
        data = {key: item for key, item in value.items() if item is not None}
    else:
        return None
    if not data.get("key"):
        return None
    preview_url = data.pop("preview_url", None)
    if preview_url and not data.get("previewUrl"):
        data["previewUrl"] = preview_url
    if _is_temporary_file_url(data.get("url")):
        data.pop("url", None)
    if _is_temporary_file_url(data.get("previewUrl")):
        data.pop("previewUrl", None)
    uploaded_by = data.get("uploadedBy")
    if isinstance(uploaded_by, dict):
        uploaded_by = {key: item for key, item in uploaded_by.items() if item is not None}
        if uploaded_by.get("id") and uploaded_by.get("name"):
            data["uploadedBy"] = uploaded_by
        else:
            data.pop("uploadedBy", None)
    return data


def _file_asset_view_payload(value: object | None, *, expires_seconds: int = 600) -> dict | None:
    """Convert one stored file asset into a response payload with an accessible URL."""
    data = _file_asset_payload(value)
    if not data:
        return None
    if not data.get("url"):
        data["url"] = create_private_access_url(
            key=str(data["key"]),
            visibility=str(data.get("visibility") or "PRIVATE"),
            expires_seconds=expires_seconds,
        )["url"]
    if not data.get("previewUrl"):
        data["previewUrl"] = data["url"]
    return data


def _normalize_phone(value: str) -> str:
    """Normalize phone for uniqueness checks."""
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or value.strip()


def _today_compact() -> str:
    """Return current date as yyyymmdd for student numbers."""
    return datetime.now(UTC).strftime("%Y%m%d")


def _generate_student_no(db: Session) -> str:
    """Generate one readable student number."""
    prefix = f"STU{_today_compact()}"
    count = db.query(Student.id).filter(Student.student_no.like(f"{prefix}%")).count()
    return f"{prefix}{count + 1:04d}"


def _validate_student_payload(db: Session, payload: StudentSaveRequest, student_id: int | None = None) -> str:
    """Validate common student save fields and return normalized phone."""
    if payload.student_status not in STUDENT_STATUSES:
        raise AppError("STUDENT-STATUS-INVALID", "学员状态不正确", 400)
    if payload.gender not in GENDERS:
        raise AppError("STUDENT-GENDER-INVALID", "性别不正确", 400)
    if payload.region and payload.region not in STUDENT_REGION_OPTIONS:
        raise AppError("STUDENT-REGION-INVALID", "所在地区不正确", 400)
    id_card_no = payload.id_card_no.strip().upper()
    if not re.fullmatch(ID_CARD_PATTERN, id_card_no):
        raise AppError("STUDENT-ID-CARD-INVALID", "请输入正确的身份证号", 400)
    normalized_phone = _normalize_phone(payload.phone)
    duplicated_query = db.query(Student.id).filter(Student.phone == normalized_phone, Student.is_deleted.is_(False))
    if student_id is not None:
        duplicated_query = duplicated_query.filter(Student.id != student_id)
    if duplicated_query.first() is not None:
        raise AppError("STUDENT-PHONE-DUPLICATED", "手机号已被其他学员使用", 400)
    id_card_query = db.query(Student.id).filter(Student.id_card_no == id_card_no, Student.is_deleted.is_(False))
    if student_id is not None:
        id_card_query = id_card_query.filter(Student.id != student_id)
    if id_card_query.first() is not None:
        raise AppError("STUDENT-ID-CARD-DUPLICATED", "身份证号已被其他学员使用", 400)
    return normalized_phone


def _display_value(value: object | None, labels: dict[str, str] | None = None) -> str:
    """Convert one audit value into readable Chinese text."""
    if value is None or value == "":
        return "空"
    if isinstance(value, bool):
        return "是" if value else "否"
    text = str(value)
    return labels.get(text, text) if labels else text


def _student_change_diff(before: dict[str, object | None], after: dict[str, object | None]) -> list[dict[str, str]]:
    """Build changed student fields for operation audit."""
    field_labels: list[tuple[str, str, dict[str, str] | None]] = [
        ("student_name", "姓名", None),
        ("phone", "手机号", None),
        ("id_card_no", "身份证号", None),
        ("gender", "性别", GENDER_LABELS),
        ("age", "年龄", None),
        ("wechat", "微信", None),
        ("education_level", "学历", None),
        ("region", "地区", None),
        ("nation", "民族", None),
        ("household_region", "户口所在地", None),
        ("id_card_address", "身份证地址", None),
        ("id_card_front_file", "身份证正面", None),
        ("id_card_back_file", "身份证反面", None),
        ("school_name", "所在学校", None),
        ("graduation_date", "毕业时间", None),
        ("education_certificate_file", "学历证明附件", None),
        ("is_employed", "是否在职", None),
        ("company_name", "公司名称", None),
        ("company_post", "岗位", None),
        ("contact_address", "联系地址", None),
        ("student_status", "学员状态", STUDENT_STATUS_LABELS),
        ("remark", "备注", None),
    ]
    changes: list[dict[str, str]] = []
    for field_name, label, labels in field_labels:
        old_value = before.get(field_name)
        new_value = after.get(field_name)
        if old_value != new_value:
            changes.append(
                {
                    "field": field_name,
                    "fieldName": label,
                    "oldValue": _display_value(old_value, labels),
                    "newValue": _display_value(new_value, labels),
                }
            )
    return changes


def _student_snapshot(item: Student) -> dict[str, object | None]:
    """Return auditable student fields."""
    return {
        "student_name": item.student_name,
        "phone": item.phone,
        "id_card_no": item.id_card_no,
        "gender": item.gender,
        "age": item.age,
        "wechat": item.wechat,
        "education_level": item.education_level,
        "region": item.region,
        "nation": item.nation,
        "household_region": item.household_region,
        "id_card_address": item.id_card_address,
        "id_card_front_file": item.id_card_front_file,
        "id_card_back_file": item.id_card_back_file,
        "school_name": item.school_name,
        "graduation_date": item.graduation_date,
        "education_certificate_file": item.education_certificate_file,
        "is_employed": item.is_employed,
        "company_name": item.company_name,
        "company_post": item.company_post,
        "contact_address": item.contact_address,
        "student_status": item.student_status,
        "remark": item.remark,
    }


def _audit_student_update(item: Student, changes: list[dict[str, str]]) -> None:
    """Set student update audit content and diff."""
    set_audit_target("education_student", item.id, item.student_name)
    if changes:
        summary = "、".join(
            f"{change['fieldName']}由【{change['oldValue']}】改为【{change['newValue']}】"
            for change in changes[:6]
        )
        suffix = f"等{len(changes)}项" if len(changes) > 6 else ""
        set_audit_content(f"修改学员【{item.student_name}】{summary}{suffix}")
        set_audit_diff(changes)
    else:
        set_audit_content(f"编辑学员【{item.student_name}】，未变更字段")
        set_audit_diff([])


def _apply_student_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data permission to a student query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(Student.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    related_order_student_ids = (
        query.session.query(COrder.student_id)
        .filter(
            COrder.student_id.isnot(None),
            COrder.is_deleted.is_(False),
            or_(
                COrder.owner_id.in_(sorted_ids),
                COrder.created_by.in_(sorted_ids),
                COrder.recruiter_id.in_(sorted_ids),
                COrder.source_owner_id.in_(sorted_ids),
                COrder.teacher_id.in_(sorted_ids),
            ),
        )
        .distinct()
    )
    return query.filter(
        or_(
            Student.owner_id.in_(sorted_ids),
            Student.source_owner_id.in_(sorted_ids),
            Student.recruiter_id.in_(sorted_ids),
            Student.created_by.in_(sorted_ids),
            Student.id.in_(related_order_student_ids),
        )
    )


def _can_access_student(student: Student, visible_user_ids: set[int] | None) -> bool:
    """Return whether one student is visible under the current data scope."""
    if visible_user_ids is None:
        return True
    if not visible_user_ids:
        return False
    related_ids = {
        student.owner_id,
        student.source_owner_id,
        student.recruiter_id,
        student.created_by,
    }
    return any(user_id in visible_user_ids for user_id in related_ids if user_id is not None)


def _can_access_student_by_related_order(db: Session, student_id: int, visible_user_ids: set[int] | None) -> bool:
    """Return whether a student has at least one order related to the current user scope."""
    if visible_user_ids is None:
        return True
    if not visible_user_ids:
        return False
    sorted_ids = sorted(visible_user_ids)
    exists = (
        db.query(COrder.id)
        .filter(
            COrder.student_id == student_id,
            COrder.is_deleted.is_(False),
            or_(
                COrder.owner_id.in_(sorted_ids),
                COrder.created_by.in_(sorted_ids),
                COrder.recruiter_id.in_(sorted_ids),
                COrder.source_owner_id.in_(sorted_ids),
                COrder.teacher_id.in_(sorted_ids),
            ),
        )
        .first()
    )
    return exists is not None


def _student_related_order_conditions(student: Student) -> list:
    """Return order identity conditions related to one student profile."""
    conditions = [COrder.student_id == student.id]
    normalized_phone = (student.phone or "").strip()
    if normalized_phone:
        conditions.append(COrder.phone == normalized_phone)
    return conditions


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


def student_order_preview_map(
    db: Session,
    student_ids: list[int],
    teacher_name_map: dict[int, str] | None = None,
    rows: list[COrder] | None = None,
) -> dict[int, list[dict]]:
    """Return compact order previews grouped by student id."""
    if not student_ids:
        return {}
    if rows is None:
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
        grouped.setdefault(row.student_id, []).append(serialize_student_order_preview(row, teacher_name_map))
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


def serialize_student_order_preview(item: COrder, teacher_name_map: dict[int, str] | None = None) -> dict:
    """Serialize one compact student order preview."""
    return {
        "id": item.id,
        "orderNo": item.order_no,
        "productId": item.product_id,
        "productName": item.product_name,
        "productType": getattr(item, "product_type", None),
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "paymentStatus": item.payment_status,
        "status": item.status,
        "orderEffectStatus": item.order_effect_status,
        "orderEffectReason": item.order_effect_reason,
        "enrollmentStatus": item.enrollment_status,
        "examStatus": item.exam_status,
        "examNextAction": item.exam_next_action,
        "refundStatus": item.refund_status,
        "teacherId": item.teacher_id,
        "teacherName": (teacher_name_map or {}).get(item.teacher_id or -1),
        "expireAt": _serialize_timestamp(item.expire_at),
        "createdAt": _serialize_timestamp(item.created_at),
    }


def _detail_enrolled_order_condition():
    """Return the order condition for products shown on a student detail preview."""
    return (
        or_(
            COrder.order_effect_status == "VALID",
            COrder.status.in_(sorted(DETAIL_ENROLLED_PENDING_STATUSES)),
            COrder.payment_status.in_(sorted(DETAIL_ENROLLED_PENDING_PAYMENT_STATUSES)),
        ),
        or_(COrder.status.is_(None), COrder.status.notin_(sorted(DETAIL_ENROLLED_EXCLUDED_STATUSES))),
        or_(COrder.payment_status.is_(None), COrder.payment_status.notin_(sorted(DETAIL_ENROLLED_EXCLUDED_STATUSES))),
    )


def _effective_student_order_query(db: Session):
    """Return base query for effective student orders."""
    return db.query(COrder).filter(
        COrder.is_deleted.is_(False),
        COrder.product_id.isnot(None),
        COrder.student_id.isnot(None),
        COrder.order_effect_status == "VALID",
        COrder.status.in_(sorted(EFFECTIVE_ORDER_STATUSES)),
    )


def _student_order_effective_at_expr():
    """Return the best available timestamp expression for order effect time."""
    return case(
        (
            _is_legacy_student_order_expr(),
            cast(COrder.created_at, String),
        ),
        (
            (COrder.service_first.is_(True)) & (COrder.service_first_approval_status == "APPROVED"),
            cast(COrder.service_first_approved_at, String),
        ),
        (
            (COrder.status == "FREE_SERVICE") | (COrder.payment_status == "FREE_SERVICE"),
            cast(COrder.updated_at, String),
        ),
        else_=COrder.paid_at,
    )


def _apply_student_order_scope(query, visible_user_ids: set[int] | None):
    """Apply related-user data permission to student orders."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(COrder.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(
        or_(
            COrder.owner_id.in_(sorted_ids),
            COrder.created_by.in_(sorted_ids),
            COrder.recruiter_id.in_(sorted_ids),
            COrder.source_owner_id.in_(sorted_ids),
            COrder.teacher_id.in_(sorted_ids),
        )
    )


def _supplier_price_option(row: SystemSupplierProductPrice, supplier: SystemSupplier) -> dict:
    """Serialize one supplier product price option for order supplier assignment."""
    return {
        "id": row.id,
        "supplierId": supplier.id,
        "supplierName": supplier.supplier_name,
        "productId": row.product_id,
        "productNameSnapshot": row.product_name_snapshot,
        "supplyPrice": _money(row.supply_price),
        "priceUnit": row.price_unit,
    }


def _supplier_expense_order_status_map(db: Session, order_ids: list[int]) -> dict[int, dict]:
    """Return supplier expense application status keyed by order id."""
    if not order_ids:
        return {}
    rows = (
        db.query(FinanceSupplierExpenseApplicationItem, FinanceSupplierExpenseApplication)
        .join(FinanceSupplierExpenseApplication, FinanceSupplierExpenseApplicationItem.application_id == FinanceSupplierExpenseApplication.id)
        .filter(
            FinanceSupplierExpenseApplicationItem.order_id.in_(order_ids),
            FinanceSupplierExpenseApplicationItem.is_deleted.is_(False),
            FinanceSupplierExpenseApplication.is_deleted.is_(False),
        )
        .order_by(FinanceSupplierExpenseApplicationItem.id.desc())
        .all()
    )
    result: dict[int, dict] = {}
    for item, application in rows:
        result.setdefault(
            item.order_id,
            {
                "supplierExpenseApplicationId": application.id,
                "supplierExpenseApplicationNo": application.application_no,
                "supplierExpenseApprovalStatus": application.approval_status,
                "supplierExpenseApprovalInstanceId": application.approval_instance_id,
                "supplierExpenseLocked": True,
            },
        )
    expense_rows = (
        db.query(FinanceSupplierExpense.order_id, FinanceSupplierExpense.id, FinanceSupplierExpense.expense_no, FinanceSupplierExpense.payment_status)
        .filter(
            FinanceSupplierExpense.order_id.in_(order_ids),
            FinanceSupplierExpense.is_deleted.is_(False),
            FinanceSupplierExpense.order_id.isnot(None),
        )
        .all()
    )
    for order_id, expense_id, expense_no, payment_status in expense_rows:
        result.setdefault(
            order_id,
            {
                "supplierExpenseId": expense_id,
                "supplierExpenseNo": expense_no,
                "supplierExpensePaymentStatus": payment_status,
                "supplierExpenseLocked": True,
            },
        )
    return result


def _supplier_assignment_locked_order_ids(db: Session, order_ids: list[int]) -> set[int]:
    """Return order ids whose supplier assignment can no longer be changed."""
    if not order_ids:
        return set()
    status_map = _supplier_expense_order_status_map(db, order_ids)
    source_expense_ids = {
        int(row[0])
        for row in db.query(FinanceSupplierExpense.source_id)
        .filter(
            FinanceSupplierExpense.source_table == "c_orders",
            FinanceSupplierExpense.source_id.in_(order_ids),
            FinanceSupplierExpense.is_deleted.is_(False),
        )
        .all()
        if row[0] is not None
    }
    return set(status_map) | source_expense_ids


def _student_order_can_assign_supplier(order: COrder) -> bool:
    """Return whether one effective order has reached supplier assignment conditions."""
    if order.order_effect_status and order.order_effect_status != "VALID":
        return False
    if order.payment_status in {"PAID", "FREE_SERVICE"}:
        return True
    if _money(order.paid_amount) > 0:
        return True
    if order.service_first and order.service_first_approval_status == "APPROVED":
        return True
    if order.free_service_approval_status == "APPROVED":
        return True
    if order.fund_ledger_id and order.fund_ledger_approval_status in {None, "APPROVED"}:
        return True
    return False


def _serialize_student_order_list_item(
    item: COrder,
    student: Student | None,
    owner_name: str | None,
    teacher_name: str | None,
    class_name: str | None = None,
    supplier_expense_status: dict | None = None,
    contract: CContract | None = None,
    invoice_amounts: dict[str, float] | None = None,
    product_change_summary: dict | None = None,
    latest_approval: dict | None = None,
) -> dict:
    """Serialize one effective student order for the order management page."""
    supplier_status = supplier_expense_status or {}
    issued_invoice_amount = _money((invoice_amounts or {}).get("issued"))
    approving_invoice_amount = _money((invoice_amounts or {}).get("approving"))
    available_invoice_amount = max(0, _money(item.paid_amount) - issued_invoice_amount - approving_invoice_amount)
    invoice_status = item.invoice_status if item.invoice_status not in {None, "", "NONE"} else "NOT_INVOICED"
    return {
        "id": item.id,
        "orderNo": item.order_no,
        "customerId": item.customer_id,
        "customerName": item.customer_name,
        "studentId": item.student_id,
        "studentName": student.student_name if student else item.customer_name,
        "phone": student.phone if student else item.phone,
        "idCardNo": student.id_card_no if student else None,
        "gender": student.gender if student else None,
        "companyId": item.company_id,
        "companyName": item.company_name_snapshot,
        "siteId": item.site_id,
        "siteName": item.site_name_snapshot,
        "productId": item.product_id,
        "productName": item.product_name,
        "channelId": item.channel_id,
        "supplierId": item.supplier_id,
        "supplierProductPriceId": item.supplier_product_price_id,
        "supplierNameSnapshot": item.supplier_name_snapshot,
        "supplierProductNameSnapshot": item.supplier_product_name_snapshot,
        "supplierPriceSnapshot": _money(item.supplier_price_snapshot),
        "supplierPriceUnitSnapshot": item.supplier_price_unit_snapshot,
        "supplierBoundAt": _serialize_timestamp(item.supplier_bound_at),
        "supplierBoundBy": item.supplier_bound_by,
        "channelAssignedAt": _serialize_timestamp(item.channel_assigned_at),
        "channelAssignedBy": item.channel_assigned_by,
        "receiptAccountId": item.receipt_account_id,
        "receiptAccountSnapshot": item.receipt_account_snapshot,
        "fundLedgerId": item.fund_ledger_id,
        "fundLedgerApprovalStatus": item.fund_ledger_approval_status,
        "fundLedgerApprovalInstanceId": item.fund_ledger_approval_instance_id,
        "fundLedgerSnapshot": item.fund_ledger_snapshot,
        "freeServiceApprovalStatus": item.free_service_approval_status,
        "freeServiceApprovalInstanceId": item.free_service_approval_instance_id,
        "serviceFirst": item.service_first,
        "serviceFirstApprovalStatus": item.service_first_approval_status,
        "serviceFirstApprovalInstanceId": item.service_first_approval_instance_id,
        "serviceFirstApprovedAt": _serialize_timestamp(item.service_first_approved_at),
        "serviceFirstReason": item.service_first_reason,
        "courseName": item.course_name,
        "certificateType": item.certificate_type,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "availableInvoiceAmount": available_invoice_amount,
        "revenueAmount": _money(item.revenue_amount),
        "commissionBaseAmount": _money(item.commission_base_amount),
        "refundedAmount": _money(item.refunded_amount),
        "paymentStatus": item.payment_status,
        "status": item.status,
        "dealPayMethod": item.deal_pay_method,
        "orderEffectStatus": item.order_effect_status,
        "orderEffectReason": item.order_effect_reason,
        "enrollmentStatus": item.enrollment_status,
        "examStatus": item.exam_status,
        "examNextAction": item.exam_next_action,
        "refundStatus": item.refund_status,
        "invoiceStatus": invoice_status,
        "issuedInvoiceAmount": issued_invoice_amount,
        "approvingInvoiceAmount": approving_invoice_amount,
        "hasActiveProductChange": bool((product_change_summary or {}).get("hasActiveProductChange")),
        "latestProductChangeStatus": (product_change_summary or {}).get("latestProductChangeStatus"),
        "latestProductChangeApprovalStatus": (product_change_summary or {}).get("latestProductChangeApprovalStatus"),
        "latestProductChangeApplicationNo": (product_change_summary or {}).get("latestProductChangeApplicationNo"),
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "teacherId": item.teacher_id,
        "teacherName": teacher_name,
        "classId": item.teaching_class_id,
        "className": class_name,
        "sourceType": item.source_type,
        "sourceId": item.source_id,
        "supplierId": item.supplier_id,
        "supplierProductPriceId": item.supplier_product_price_id,
        "supplierNameSnapshot": item.supplier_name_snapshot,
        "supplierProductNameSnapshot": item.supplier_product_name_snapshot,
        "supplierPriceSnapshot": _money(item.supplier_price_snapshot),
        "supplierPriceUnitSnapshot": item.supplier_price_unit_snapshot,
        "supplierBoundAt": _serialize_timestamp(item.supplier_bound_at),
        "supplierBoundBy": item.supplier_bound_by,
        "supplierExpenseId": supplier_status.get("supplierExpenseId"),
        "supplierExpenseNo": supplier_status.get("supplierExpenseNo"),
        "supplierExpensePaymentStatus": supplier_status.get("supplierExpensePaymentStatus"),
        "supplierExpenseApplicationId": supplier_status.get("supplierExpenseApplicationId"),
        "supplierExpenseApplicationNo": supplier_status.get("supplierExpenseApplicationNo"),
        "supplierExpenseApprovalStatus": supplier_status.get("supplierExpenseApprovalStatus"),
        "supplierExpenseApprovalInstanceId": supplier_status.get("supplierExpenseApprovalInstanceId"),
        "supplierExpenseLocked": bool(supplier_status.get("supplierExpenseLocked")),
        "contractId": contract.id if contract else None,
        "contractNo": contract.contract_no if contract else None,
        "contractStatus": contract.status if contract else None,
        "signStatus": contract.sign_status if contract else None,
        "latestApproval": latest_approval,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
        "paidAt": item.paid_at,
        "effectiveAt": _serialize_timestamp(
            item.created_at
            if _is_legacy_student_order(item)
            else item.service_first_approved_at
            if item.service_first and item.service_first_approval_status == "APPROVED"
            else item.updated_at
            if item.status == "FREE_SERVICE" or item.payment_status == "FREE_SERVICE"
            else item.paid_at
        ),
    }


def list_student_orders(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    teacher_id: int | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    effective_start: str | None = None,
    effective_end: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List effective student orders with backend pagination and filters."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-order:menu")
    query = _apply_student_order_scope(_effective_student_order_query(db), visible_user_ids)
    summary_query = _apply_student_order_scope(_effective_student_order_query(db), visible_user_ids)
    if keyword:
        like = f"%{keyword}%"
        student_ids = db.query(Student.id).filter(
            Student.is_deleted.is_(False),
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
                Student.student_no.ilike(like),
            ),
        )
        keyword_filter = or_(
            COrder.order_no.ilike(like),
            COrder.customer_name.ilike(like),
            COrder.phone.ilike(like),
            COrder.student_id.in_(student_ids),
        )
        query = query.filter(keyword_filter)
        summary_query = summary_query.filter(keyword_filter)
    if teacher_id is not None:
        query = query.filter(COrder.teacher_id == teacher_id)
        summary_query = summary_query.filter(COrder.teacher_id == teacher_id)
    if product_id:
        query = query.filter(COrder.product_id == product_id)
        summary_query = summary_query.filter(COrder.product_id == product_id)
    if certificate_id:
        query = query.filter(COrder.certificate_id == certificate_id)
        summary_query = summary_query.filter(COrder.certificate_id == certificate_id)
    if work_type_id or work_level_id or work_direction_id:
        query = query.join(Certificate, COrder.certificate_id == Certificate.id).filter(Certificate.is_deleted.is_(False))
        summary_query = summary_query.join(Certificate, COrder.certificate_id == Certificate.id).filter(Certificate.is_deleted.is_(False))
        if work_type_id:
            query = query.filter(Certificate.work_type_id == work_type_id)
            summary_query = summary_query.filter(Certificate.work_type_id == work_type_id)
        if work_level_id:
            query = query.filter(Certificate.work_level_id == work_level_id)
            summary_query = summary_query.filter(Certificate.work_level_id == work_level_id)
        if work_direction_id:
            query = query.filter(Certificate.work_direction_id == work_direction_id)
            summary_query = summary_query.filter(Certificate.work_direction_id == work_direction_id)
    effective_at_expr = _student_order_effective_at_expr()
    if effective_start:
        query = query.filter(effective_at_expr >= effective_start)
        summary_query = summary_query.filter(effective_at_expr >= effective_start)
    if effective_end:
        end_value = effective_end if "T" in effective_end or len(effective_end) > 10 else f"{effective_end}T23:59:59"
        query = query.filter(effective_at_expr <= end_value)
        summary_query = summary_query.filter(effective_at_expr <= end_value)

    total = query.count()
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    student_map = {
        row.id: row
        for row in db.query(Student)
        .filter(Student.id.in_([item.student_id for item in rows if item.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    user_ids = {row.owner_id for row in rows if row.owner_id} | {row.teacher_id for row in rows if row.teacher_id}
    user_map = _get_user_profile_map(db, user_ids)
    class_name_map = _student_order_class_name_map(db, [row.teaching_class_id for row in rows if row.teaching_class_id])
    supplier_expense_status_map = _supplier_expense_order_status_map(db, [row.id for row in rows])
    order_ids = [row.id for row in rows]
    contract_map = _student_order_contract_map(db, order_ids)
    invoice_amount_map = _student_order_invoice_amount_map(db, order_ids)
    product_change_map = _student_order_product_change_summary_map(db, order_ids)
    approval_map = _student_order_latest_approval_map(db, order_ids)
    stats = {
        "total": summary_query.count(),
        "paidCount": summary_query.filter(COrder.payment_status == "PAID").count(),
        "freeServiceCount": summary_query.filter(COrder.payment_status == "FREE_SERVICE").count(),
        "totalAmount": _money(summary_query.with_entities(func.coalesce(func.sum(COrder.amount), 0)).scalar()),
        "paidAmount": _money(summary_query.with_entities(func.coalesce(func.sum(COrder.paid_amount), 0)).scalar()),
    }
    return [
        _serialize_student_order_list_item(
            row,
            student_map.get(row.student_id or -1),
            user_map.get(row.owner_id or -1, {}).get("name"),
            user_map.get(row.teacher_id or -1, {}).get("name"),
            class_name=class_name_map.get(row.teaching_class_id or -1),
            supplier_expense_status=supplier_expense_status_map.get(row.id),
            contract=contract_map.get(row.id),
            invoice_amounts=invoice_amount_map.get(row.id),
            product_change_summary=product_change_map.get(row.id),
            latest_approval=approval_map.get(row.id),
        )
        for row in rows
    ], total, stats


def _serialize_supplier_assignable_order(item: COrder, student: Student | None) -> dict:
    """Serialize one order that can be assigned to a supplier."""
    return {
        "id": item.id,
        "orderNo": item.order_no,
        "studentId": item.student_id,
        "studentName": student.student_name if student else item.customer_name,
        "phone": student.phone if student else item.phone,
        "idCardNo": student.id_card_no if student else None,
        "gender": student.gender if student else None,
        "productId": item.product_id,
        "productName": item.product_name,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "paymentStatus": item.payment_status,
        "status": item.status,
        "ownerId": item.owner_id,
        "teacherId": item.teacher_id,
        "supplierId": item.supplier_id,
        "supplierProductPriceId": item.supplier_product_price_id,
        "supplierNameSnapshot": item.supplier_name_snapshot,
        "supplierProductNameSnapshot": item.supplier_product_name_snapshot,
        "supplierPriceSnapshot": _money(item.supplier_price_snapshot) if item.supplier_price_snapshot is not None else None,
        "supplierPriceUnitSnapshot": item.supplier_price_unit_snapshot,
        "createdAt": _serialize_timestamp(item.created_at),
        "effectiveAt": _serialize_timestamp(
            item.created_at
            if _is_legacy_student_order(item)
            else item.service_first_approved_at
            if item.service_first and item.service_first_approval_status == "APPROVED"
            else item.updated_at
            if item.status == "FREE_SERVICE" or item.payment_status == "FREE_SERVICE"
            else item.paid_at
        ),
    }


def _supplier_price_options_by_product(db: Session, product_ids: list[int]) -> dict[int, list[dict]]:
    """Return active supplier price options grouped by product id."""
    if not product_ids:
        return {}
    rows = (
        db.query(SystemSupplierProductPrice, SystemSupplier)
        .join(SystemSupplier, SystemSupplierProductPrice.supplier_id == SystemSupplier.id)
        .filter(
            SystemSupplierProductPrice.product_id.in_(product_ids),
            SystemSupplierProductPrice.status == "ACTIVE",
            SystemSupplierProductPrice.is_deleted.is_(False),
            SystemSupplier.status == "ACTIVE",
            SystemSupplier.is_deleted.is_(False),
        )
        .order_by(SystemSupplierProductPrice.product_id.asc(), SystemSupplier.supplier_name.asc(), SystemSupplierProductPrice.id.desc())
        .all()
    )
    grouped: dict[int, list[dict]] = {}
    for price, supplier in rows:
        grouped.setdefault(price.product_id, []).append(_supplier_price_option(price, supplier))
    return grouped


def list_student_order_supplier_assignable(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    product_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict:
    """List effective orders that can be assigned to supplier product prices."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-order:menu")
    price_product_ids_query = (
        db.query(SystemSupplierProductPrice.product_id)
        .join(SystemSupplier, SystemSupplierProductPrice.supplier_id == SystemSupplier.id)
        .filter(
            SystemSupplierProductPrice.status == "ACTIVE",
            SystemSupplierProductPrice.is_deleted.is_(False),
            SystemSupplier.status == "ACTIVE",
            SystemSupplier.is_deleted.is_(False),
        )
        .distinct()
    )
    query = _apply_student_order_scope(_effective_student_order_query(db), visible_user_ids)
    query = query.filter(COrder.product_id.in_(price_product_ids_query))
    if keyword:
        like = f"%{keyword.strip()}%"
        student_ids = db.query(Student.id).filter(
            Student.is_deleted.is_(False),
            or_(
                Student.student_name.ilike(like),
                Student.phone.ilike(like),
                Student.id_card_no.ilike(like),
                Student.student_no.ilike(like),
            ),
        )
        query = query.filter(
            or_(
                COrder.order_no.ilike(like),
                COrder.customer_name.ilike(like),
                COrder.phone.ilike(like),
                COrder.product_name.ilike(like),
                COrder.student_id.in_(student_ids),
            )
        )
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    locked_order_ids = _supplier_assignment_locked_order_ids(db, [row.id for row in rows])
    filtered_rows = [
        row
        for row in rows
        if row.id not in locked_order_ids and row.product_id is not None and _student_order_can_assign_supplier(row)
    ]
    group_product_ids: list[int] = []
    group_counts: dict[int, int] = {}
    group_names: dict[int, str | None] = {}
    for row in filtered_rows:
        if row.product_id is None:
            continue
        if row.product_id not in group_counts:
            group_product_ids.append(row.product_id)
            group_names[row.product_id] = row.product_name
        group_counts[row.product_id] = group_counts.get(row.product_id, 0) + 1

    active_product_id = product_id if product_id in group_counts else (group_product_ids[0] if group_product_ids else product_id)
    table_rows = [row for row in filtered_rows if active_product_id and row.product_id == active_product_id]
    total = len(table_rows)
    page_rows = table_rows[(page - 1) * page_size : page * page_size]
    student_map = {
        row.id: row
        for row in db.query(Student)
        .filter(Student.id.in_([item.student_id for item in page_rows if item.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    price_options_map = _supplier_price_options_by_product(db, group_product_ids)
    items = [_serialize_supplier_assignable_order(row, student_map.get(row.student_id or -1)) for row in page_rows]
    groups = [
        {
            "productId": group_product_id,
            "productName": group_names.get(group_product_id),
            "orderCount": group_counts.get(group_product_id, 0),
            "priceOptions": price_options_map.get(group_product_id, []),
        }
        for group_product_id in group_product_ids
    ]
    return {"items": items, "groups": groups, "page": page, "pageSize": page_size, "total": total}


def _supplier_assignment_before_snapshot(order: COrder) -> dict:
    """Build supplier assignment snapshot before or after mutation."""
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "supplierId": order.supplier_id,
        "supplierProductPriceId": order.supplier_product_price_id,
        "supplierName": order.supplier_name_snapshot,
        "supplierProductName": order.supplier_product_name_snapshot,
        "supplierPrice": _money(order.supplier_price_snapshot) if order.supplier_price_snapshot is not None else None,
        "supplierPriceUnit": order.supplier_price_unit_snapshot,
    }


def assign_student_order_suppliers(
    db: Session,
    current_user: UnifiedUser,
    payload: StudentOrderSupplierAssignRequest,
) -> dict:
    """Assign supplier product prices to selected student orders."""
    assignment_items = payload.assignments or []
    order_to_price: dict[int, int] = {}
    order_to_product: dict[int, int] = {}
    skipped_items: list[dict] = []
    for assignment in assignment_items:
        for order_id in assignment.order_ids:
            if order_id in order_to_price:
                raise AppError("STUDENT-ORDER-SUPPLIER-ASSIGN-DUP-001", "同一订单不能重复分配供应商", 400)
            order_to_price[int(order_id)] = int(assignment.supplier_product_price_id)
            order_to_product[int(order_id)] = int(assignment.product_id)
    if not order_to_price:
        raise AppError("STUDENT-ORDER-SUPPLIER-ASSIGN-EMPTY-001", "请选择需要分配供应商的订单", 400)

    price_ids = sorted(set(order_to_price.values()))
    price_rows = (
        db.query(SystemSupplierProductPrice, SystemSupplier)
        .join(SystemSupplier, SystemSupplierProductPrice.supplier_id == SystemSupplier.id)
        .filter(
            SystemSupplierProductPrice.id.in_(price_ids),
            SystemSupplierProductPrice.status == "ACTIVE",
            SystemSupplierProductPrice.is_deleted.is_(False),
            SystemSupplier.status == "ACTIVE",
            SystemSupplier.is_deleted.is_(False),
        )
        .all()
    )
    price_map = {price.id: (price, supplier) for price, supplier in price_rows}
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student-order:menu")
    visible_orders = _apply_student_order_scope(_effective_student_order_query(db), visible_user_ids).filter(COrder.id.in_(list(order_to_price))).all()
    order_map = {order.id: order for order in visible_orders}
    locked_order_ids = _supplier_assignment_locked_order_ids(db, list(order_to_price))
    assigned_rows: list[COrder] = []
    audit_changes: list[dict] = []
    now = datetime.now(UTC)

    for order_id, supplier_product_price_id in order_to_price.items():
        order = order_map.get(order_id)
        if order is None:
            skipped_items.append({"orderId": order_id, "reason": "订单不存在、不可访问或不是有效订单"})
            continue
        price_pair = price_map.get(supplier_product_price_id)
        if price_pair is None:
            skipped_items.append({"orderId": order_id, "orderNo": order.order_no, "reason": "供应商产品价格不可用"})
            continue
        price, supplier = price_pair
        expected_product_id = order_to_product.get(order_id)
        if order.product_id != expected_product_id or price.product_id != order.product_id:
            skipped_items.append({"orderId": order_id, "orderNo": order.order_no, "reason": "供应商产品价格与订单产品不一致"})
            continue
        if order.id in locked_order_ids:
            skipped_items.append({"orderId": order_id, "orderNo": order.order_no, "reason": "订单已提交供应商支出申请，不可重新分配"})
            continue
        if not _student_order_can_assign_supplier(order):
            skipped_items.append({"orderId": order_id, "orderNo": order.order_no, "reason": "订单当前状态不可分配供应商"})
            continue

        before = _supplier_assignment_before_snapshot(order)
        order.supplier_id = supplier.id
        order.supplier_product_price_id = price.id
        order.supplier_name_snapshot = supplier.supplier_name
        order.supplier_product_name_snapshot = price.product_name_snapshot
        order.supplier_price_snapshot = price.supply_price
        order.supplier_price_unit_snapshot = price.price_unit
        order.supplier_bound_at = now
        order.supplier_bound_by = current_user.id
        order.updated_by = current_user.id
        db.add(order)
        assigned_rows.append(order)
        audit_changes.append({"before": before, "after": _supplier_assignment_before_snapshot(order)})

    if assigned_rows:
        db.commit()
        for row in assigned_rows:
            db.refresh(row)
    assigned_items = [
        {
            "orderId": row.id,
            "orderNo": row.order_no,
            "supplierId": row.supplier_id,
            "supplierName": row.supplier_name_snapshot,
            "supplierProductPriceId": row.supplier_product_price_id,
            "supplierPrice": _money(row.supplier_price_snapshot),
        }
        for row in assigned_rows
    ]
    set_audit_target("c_order", assigned_rows[0].id if len(assigned_rows) == 1 else None, "订单供应商分配")
    set_audit_content(f"分配供应商，成功 {len(assigned_rows)} 单，跳过 {len(skipped_items)} 单")
    set_audit_diff({"assignedItems": assigned_items, "skippedItems": skipped_items, "changes": audit_changes, "remark": _normalize_text(payload.remark)})
    return {"assignedCount": len(assigned_rows), "items": assigned_items, "skippedItems": skipped_items}


def _certificate_summary_from_orders(orders: list[COrder]) -> list[dict]:
    """Build certificate summaries from student orders."""
    grouped: dict[int, dict] = {}
    for order in orders:
        if order.certificate_id is None:
            continue
        item = grouped.setdefault(
            order.certificate_id,
            {
                "certificateId": order.certificate_id,
                "certificateName": order.certificate_name,
                "certificateNumber": order.certificate_number,
                "latestExamStatus": order.exam_status,
                "latestExamNextAction": order.exam_next_action,
                "latestCertificateStatus": order.certificate_status,
                "latestOrderId": order.id,
                "orderCount": 0,
            },
        )
        item["orderCount"] += 1
        if order.certificate_number:
            item["certificateNumber"] = order.certificate_number
        item["latestExamStatus"] = order.exam_status or item["latestExamStatus"]
        item["latestExamNextAction"] = order.exam_next_action or item.get("latestExamNextAction")
        item["latestCertificateStatus"] = order.certificate_status or item["latestCertificateStatus"]
        item["latestOrderId"] = order.id
    return list(grouped.values())


def _seconds_to_hours(seconds: int | None) -> float:
    """Convert seconds to rounded hours for student learning stats."""
    return round(float(seconds or 0) / 3600, 2)


def _record_completed(record: EducationCourseStudyRecord) -> bool:
    """Return whether one migrated video study record means the lesson is completed."""
    return bool(record.is_complete_watch) or int(record.study_num or 0) >= 1


def _learning_natural_day(value: datetime | None):
    """Return the local natural day used for learning-day statistics."""
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.date()
    return value.astimezone(LOCAL_TIMEZONE).date()


def _learning_stats_payload(records: list[EducationCourseStudyRecord]) -> dict:
    """Build learning stats from study records."""
    learning_dates = {
        learning_day
        for record in records
        if (learning_day := _learning_natural_day(record.last_studied_at)) is not None
    }
    lesson_ids = {record.lesson_id for record in records}
    completed_lesson_ids = {record.lesson_id for record in records if _record_completed(record)}
    study_time_seconds = sum(int(record.study_time_seconds or 0) for record in records)
    return {
        "learningDays": len(learning_dates),
        "lessonHours": len(lesson_ids),
        "learningDurationHours": _seconds_to_hours(study_time_seconds),
        "averageScore": 0,
        "studiedLessons": len(lesson_ids),
        "completedLessons": len(completed_lesson_ids),
        "reviewCount": sum(int(record.study_num or 0) for record in records),
    }


def _empty_learning_stats() -> dict:
    """Return an empty learning stats payload."""
    return {
        "learningDays": 0,
        "lessonHours": 0,
        "learningDurationHours": 0,
        "averageScore": 0,
        "studiedLessons": 0,
        "completedLessons": 0,
        "reviewCount": 0,
        "progressPercent": 0,
    }


def _certificate_learning_item(certificate_id: int | None, certificate_name: str | None) -> dict:
    """Build one certificate learning tab payload shell."""
    return {
        "certificateId": certificate_id,
        "certificateName": certificate_name or "未绑定证书",
        "learningCourses": [],
        "learningRecords": [],
        "learningStats": _empty_learning_stats(),
    }


def _student_learning_payload(db: Session, student_id: int, certificate_summaries: list[dict] | None = None) -> dict:
    """Build course learning summary and recent records for one student."""
    records_filter = (
        EducationCourseStudyRecord.student_id == student_id,
        EducationCourseStudyRecord.is_deleted.is_(False),
    )
    rows = (
        db.query(EducationCourseStudyRecord, EducationCourse, EducationCourseChapter, EducationCourseLesson, Certificate)
        .join(EducationCourse, EducationCourse.id == EducationCourseStudyRecord.course_id)
        .join(EducationCourseChapter, EducationCourseChapter.id == EducationCourseStudyRecord.chapter_id)
        .join(EducationCourseLesson, EducationCourseLesson.id == EducationCourseStudyRecord.lesson_id)
        .outerjoin(Certificate, Certificate.id == EducationCourse.certificate_id)
        .filter(
            *records_filter,
            EducationCourse.is_deleted.is_(False),
            EducationCourseChapter.is_deleted.is_(False),
            EducationCourseLesson.is_deleted.is_(False),
        )
        .order_by(
            Certificate.certificate_name.asc().nullslast(),
            EducationCourse.course_name.asc(),
            EducationCourseChapter.sort.asc(),
            EducationCourseLesson.sort.asc(),
            EducationCourseStudyRecord.id.desc(),
        )
        .all()
    )
    course_map: dict[int, dict] = {}
    records_by_course: dict[int, list[EducationCourseStudyRecord]] = {}
    lesson_counts: dict[int, int] = {}
    records_payload: list[dict] = []
    certificate_map: dict[str, dict] = {}

    for certificate in certificate_summaries or []:
        certificate_id = certificate.get("certificateId")
        if certificate_id is None:
            continue
        certificate_map.setdefault(str(certificate_id), _certificate_learning_item(certificate_id, certificate.get("certificateName")))

    for record, course, chapter, lesson, certificate in rows:
        completed = _record_completed(record)
        lesson_total_seconds = int(lesson.duration_seconds or (lesson.duration_minutes or 0) * 60 or 0)
        certificate_key = str(certificate.id if certificate is not None else f"course-{course.id}")
        certificate_item = certificate_map.setdefault(
            certificate_key,
            _certificate_learning_item(
                certificate.id if certificate is not None else None,
                certificate.certificate_name if certificate is not None else None,
            ),
        )
        course_item = course_map.setdefault(
            course.id,
            {
                "courseId": course.id,
                "courseName": course.course_name,
                "courseType": course.course_type,
                "certificateId": course.certificate_id,
                "certificateName": certificate.certificate_name if certificate is not None else None,
                "totalLessons": int(course.lesson_count or 0),
                "studiedLessons": 0,
                "completedLessons": 0,
                "studyTimeSeconds": 0,
                "progressPercent": 0,
                "lastStudiedAt": None,
                "reviewCount": 0,
            },
        )
        records_by_course.setdefault(course.id, []).append(record)
        lesson_counts[course.id] = lesson_counts.get(course.id, 0) + 1
        course_item["studyTimeSeconds"] += int(record.study_time_seconds or 0)
        course_item["reviewCount"] += int(record.study_num or 0)
        if record.last_studied_at and (
            course_item["lastStudiedAt"] is None or str(record.last_studied_at) > str(course_item["lastStudiedAt"])
        ):
            course_item["lastStudiedAt"] = record.last_studied_at
        display_max_progress_seconds = int(record.max_progress_seconds or 0)
        if completed and lesson_total_seconds > 0:
            display_max_progress_seconds = max(display_max_progress_seconds, lesson_total_seconds)
        record_payload = {
            "id": record.id,
            "certificateId": course.certificate_id,
            "certificateName": certificate.certificate_name if certificate is not None else None,
            "courseId": course.id,
            "courseName": course.course_name,
            "chapterId": chapter.id,
            "chapterName": chapter.chapter_name,
            "lessonId": lesson.id,
            "lessonTitle": lesson.lesson_title,
            "lessonDurationSeconds": lesson_total_seconds,
            "progressSeconds": record.progress_seconds,
            "maxProgressSeconds": display_max_progress_seconds,
            "studyTimeSeconds": record.study_time_seconds,
            "studyNum": record.study_num,
            "addStudyNum": record.add_study_num,
            "watchCount": record.watch_count,
            "allowNum": record.allow_num,
            "isCompleteWatch": completed,
            "rawIsCompleteWatch": record.is_complete_watch,
            "lastStudiedAt": _serialize_timestamp(record.last_studied_at),
        }
        records_payload.append(record_payload)
        certificate_item["learningRecords"].append(record_payload)

    learning_courses: list[dict] = []
    for course_id, course_item in course_map.items():
        total_lessons = int(course_item["totalLessons"] or lesson_counts.get(course_id, 0))
        studied_lessons = len({record.lesson_id for record in records_by_course.get(course_id, [])})
        completed_lessons = len({record.lesson_id for record in records_by_course.get(course_id, []) if _record_completed(record)})
        progress_base = total_lessons or studied_lessons
        progress_percent = round(completed_lessons * 100 / progress_base, 2) if progress_base else 0
        course_item["studiedLessons"] = studied_lessons
        course_item["totalLessons"] = total_lessons
        course_item["progressPercent"] = progress_percent
        course_item["lastStudiedAt"] = _serialize_timestamp(course_item["lastStudiedAt"])
        learning_courses.append(course_item)
    learning_courses.sort(key=lambda item: (item.get("certificateName") or "", item["courseName"]))
    records_payload.sort(key=lambda item: item.get("lastStudiedAt") or "", reverse=True)
    course_items_by_certificate: dict[str, list[dict]] = {}
    for course_item in learning_courses:
        key = str(course_item["certificateId"] if course_item.get("certificateId") is not None else f"course-{course_item['courseId']}")
        course_items_by_certificate.setdefault(key, []).append(course_item)
    records_by_certificate: dict[str, list[EducationCourseStudyRecord]] = {}
    for record, course, _chapter, _lesson, _certificate in rows:
        key = str(course.certificate_id if course.certificate_id is not None else f"course-{course.id}")
        records_by_certificate.setdefault(key, []).append(record)
    for certificate_key, certificate_item in certificate_map.items():
        certificate_item["learningCourses"] = course_items_by_certificate.get(certificate_key, [])
        certificate_item["learningRecords"].sort(key=lambda item: item.get("lastStudiedAt") or "", reverse=True)
        certificate_item["learningStats"] = _learning_stats_payload(records_by_certificate.get(certificate_key, []))
        stats = certificate_item["learningStats"]
        total_lessons = sum(int(course["totalLessons"] or course["studiedLessons"] or 0) for course in certificate_item["learningCourses"])
        stats["progressPercent"] = round(int(stats["completedLessons"] or 0) * 100 / total_lessons, 2) if total_lessons else 0
    all_records = [record for record, _course, _chapter, _lesson, _certificate in rows]
    overall_stats = _learning_stats_payload(all_records)
    total_lessons = sum(int(course["totalLessons"] or course["studiedLessons"] or 0) for course in learning_courses)
    overall_stats["progressPercent"] = round(int(overall_stats["completedLessons"] or 0) * 100 / total_lessons, 2) if total_lessons else 0
    return {
        "learningCourses": learning_courses,
        "learningRecords": records_payload,
        "learningCertificates": sorted(certificate_map.values(), key=lambda item: item["certificateName"] or ""),
        "learningStats": overall_stats,
    }


def serialize_student_detail(
    item: Student,
    orders: list[COrder],
    owner_name: str | None,
    source_owner_name: str | None,
    recruiter_name: str | None,
    user_name_map: dict[int, str] | None = None,
    learning_payload: dict | None = None,
) -> dict:
    """Serialize one student detail page payload."""
    latest_order = orders[0] if orders else None
    learning_data = learning_payload or {
        "learningCourses": [],
        "learningRecords": [],
        "learningCertificates": [],
        "learningStats": _empty_learning_stats(),
    }
    return {
        "id": item.id,
        "studentNo": item.student_no,
        "studentName": item.student_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "gender": item.gender,
        "age": item.age,
        "wechat": item.wechat,
        "educationLevel": item.education_level,
        "region": item.region,
        "nation": item.nation,
        "householdRegion": item.household_region,
        "idCardAddress": item.id_card_address,
        "idCardFrontFile": _file_asset_view_payload(item.id_card_front_file),
        "idCardBackFile": _file_asset_view_payload(item.id_card_back_file),
        "idCardOcrStatus": item.id_card_ocr_status,
        "idCardOcrRaw": item.id_card_ocr_raw,
        "idCardOcrAt": _serialize_timestamp(item.id_card_ocr_at),
        "schoolName": item.school_name,
        "graduationDate": item.graduation_date,
        "educationCertificateFile": _file_asset_view_payload(item.education_certificate_file),
        "educationCertificateOcrStatus": item.education_certificate_ocr_status,
        "educationCertificateOcrRaw": item.education_certificate_ocr_raw,
        "educationCertificateOcrAt": _serialize_timestamp(item.education_certificate_ocr_at),
        "isEmployed": item.is_employed,
        "companyName": item.company_name,
        "companyPost": item.company_post,
        "contactAddress": item.contact_address,
        "studentStatus": item.student_status,
        "orderCount": len(orders),
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "sourceOwnerId": item.source_owner_id,
        "sourceOwnerName": source_owner_name,
        "recruiterId": item.recruiter_id,
        "recruiterName": recruiter_name,
        "sourceType": item.source_type,
        "sourceDetail": item.source_detail,
        "remark": item.remark,
        "latestOrderId": latest_order.id if latest_order else None,
        "latestProductName": latest_order.product_name if latest_order else None,
        "firstEnrolledAt": _serialize_timestamp(item.first_enrolled_at),
        "lastEnrolledAt": _serialize_timestamp(item.last_enrolled_at),
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
        "orders": [serialize_student_order_preview(order, user_name_map) for order in orders],
        "certificates": _certificate_summary_from_orders(orders),
        "learningCourses": learning_data["learningCourses"],
        "learningRecords": learning_data["learningRecords"],
        "learningCertificates": learning_data.get("learningCertificates", []),
        "learningStats": learning_data["learningStats"],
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
        "region": item.region,
        "nation": item.nation,
        "householdRegion": item.household_region,
        "idCardAddress": item.id_card_address,
        "idCardFrontFile": _file_asset_view_payload(item.id_card_front_file),
        "idCardBackFile": _file_asset_view_payload(item.id_card_back_file),
        "idCardOcrStatus": item.id_card_ocr_status,
        "schoolName": item.school_name,
        "graduationDate": item.graduation_date,
        "educationCertificateFile": _file_asset_view_payload(item.education_certificate_file),
        "educationCertificateOcrStatus": item.education_certificate_ocr_status,
        "isEmployed": item.is_employed,
        "studentStatus": item.student_status,
        "orderCount": order_count,
        "orderPreviews": order_previews,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "sourceOwnerId": item.source_owner_id,
        "sourceOwnerName": source_owner_name,
        "remark": item.remark,
        "latestOrderId": latest_order.id if latest_order else None,
        "latestOrderNo": latest_order.order_no if latest_order else None,
        "latestProductId": latest_order.product_id if latest_order else None,
        "latestProductName": latest_order.product_name if latest_order else None,
        "latestCertificateId": latest_order.certificate_id if latest_order else None,
        "latestCertificateName": latest_order.certificate_name if latest_order else None,
        "latestPaymentStatus": latest_order.payment_status if latest_order else None,
        "latestOrderStatus": latest_order.status if latest_order else None,
        "latestOrderEffectStatus": latest_order.order_effect_status if latest_order else None,
        "latestOrderEffectReason": latest_order.order_effect_reason if latest_order else None,
        "latestEnrollmentStatus": latest_order.enrollment_status if latest_order else None,
        "latestExamStatus": latest_order.exam_status if latest_order else None,
        "latestExamNextAction": latest_order.exam_next_action if latest_order else None,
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
    teacher_id: int | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    enrolled_start: str | None = None,
    enrolled_end: str | None = None,
    page: int = 1,
    page_size: int = 10,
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
    enrolled_start_dt = _parse_date_boundary(enrolled_start)
    enrolled_end_dt = _parse_date_boundary(enrolled_end, end=True)
    if enrolled_start_dt:
        query = query.filter(Student.first_enrolled_at >= enrolled_start_dt)
        summary_query = summary_query.filter(Student.first_enrolled_at >= enrolled_start_dt)
    if enrolled_end_dt:
        query = query.filter(Student.first_enrolled_at <= enrolled_end_dt)
        summary_query = summary_query.filter(Student.first_enrolled_at <= enrolled_end_dt)
    if teacher_id is not None or product_id or certificate_id or work_type_id or work_level_id or work_direction_id:
        order_filter = db.query(COrder.student_id).filter(COrder.is_deleted.is_(False))
        if teacher_id is not None:
            order_filter = order_filter.filter(COrder.teacher_id == teacher_id)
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
    student_ids = [item.id for item in rows]
    raw_orders = (
        db.query(COrder)
        .filter(COrder.student_id.in_(student_ids or [-1]), COrder.is_deleted.is_(False))
        .order_by(COrder.student_id.asc(), COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    teacher_ids = {order.teacher_id for order in raw_orders if order.teacher_id}
    user_ids = (
        {item.owner_id for item in rows if item.owner_id}
        | {item.source_owner_id for item in rows if item.source_owner_id}
        | teacher_ids
    )
    owner_map = _get_user_profile_map(db, user_ids)
    teacher_name_map = {user_id: profile.get("name") for user_id, profile in owner_map.items()}
    order_preview_map = student_order_preview_map(db, student_ids, teacher_name_map, raw_orders)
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


def get_student_detail(db: Session, current_user: UnifiedUser, student_id: int) -> dict:
    """Fetch one student detail with orders and related summaries."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    item = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(item, visible_user_ids) and not _can_access_student_by_related_order(db, item.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权查看该学员", 403)
    set_audit_target("student", item.id, item.student_name)
    set_audit_content(f"查看学员【{item.student_name}】详情和学习记录")
    orders = (
        db.query(COrder, CourseProduct.product_type)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            or_(*_student_related_order_conditions(item)),
            COrder.is_deleted.is_(False),
            CourseProduct.is_deleted.is_(False),
            *_detail_enrolled_order_condition(),
        )
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    order_items = [row[0] for row in orders]
    product_types = {row[0].id: row[1] for row in orders}
    for order in order_items:
        setattr(order, "product_type", product_types.get(order.id))
    certificate_summaries = _certificate_summary_from_orders(order_items)
    user_ids = {item.owner_id, item.source_owner_id, item.recruiter_id} | {order.teacher_id for order in order_items if order.teacher_id}
    owner_map = _get_user_profile_map(db, {user_id for user_id in user_ids if user_id})
    user_name_map = {user_id: profile.get("name") for user_id, profile in owner_map.items()}
    return serialize_student_detail(
        item,
        order_items,
        owner_map.get(item.owner_id or -1, {}).get("name"),
        owner_map.get(item.source_owner_id or -1, {}).get("name"),
        owner_map.get(item.recruiter_id or -1, {}).get("name"),
        user_name_map,
        _student_learning_payload(db, student_id, certificate_summaries),
    )


def create_student(db: Session, current_user: UnifiedUser, payload: StudentSaveRequest) -> dict:
    """Create one student master profile and return the detail payload."""
    normalized_phone = _validate_student_payload(db, payload)
    now = datetime.now(UTC)
    item = Student(
        student_no=_generate_student_no(db),
        student_name=payload.student_name.strip(),
        phone=normalized_phone,
        id_card_no=payload.id_card_no.strip().upper(),
        gender=payload.gender,
        age=payload.age,
        wechat=_normalize_text(payload.wechat),
        education_level=_normalize_text(payload.education_level),
        region=_normalize_text(payload.region),
        nation=_normalize_text(payload.nation),
        household_region=_normalize_json(payload.household_region),
        id_card_address=_normalize_text(payload.id_card_address),
        id_card_front_file=_file_asset_payload(payload.id_card_front_file),
        id_card_back_file=_file_asset_payload(payload.id_card_back_file),
        school_name=_normalize_text(payload.school_name),
        graduation_date=_normalize_text(payload.graduation_date),
        education_certificate_file=_file_asset_payload(payload.education_certificate_file),
        is_employed=payload.is_employed,
        company_name=_normalize_text(payload.company_name),
        company_post=_normalize_text(payload.company_post),
        contact_address=_normalize_text(payload.contact_address),
        student_status=payload.student_status,
        first_enrolled_at=now,
        last_enrolled_at=now,
        order_count=0,
        owner_id=current_user.id,
        source_owner_id=current_user.id,
        recruiter_id=current_user.id,
        source_type="MANUAL",
        source_detail="手动新增",
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    set_audit_target("education_student", None, item.student_name)
    set_audit_content(f"新增学员：{item.student_name}")
    db.add(item)
    db.commit()
    db.refresh(item)
    return get_student_detail(db, current_user, item.id)


def update_student(db: Session, current_user: UnifiedUser, student_id: int, payload: StudentUpdateRequest) -> dict:
    """Update one student master profile and return the refreshed detail."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    item = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(item, visible_user_ids) and not _can_access_student_by_related_order(db, item.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权编辑该学员", 403)
    normalized_phone = _validate_student_payload(db, payload, student_id)

    before = _student_snapshot(item)
    item.student_name = payload.student_name.strip()
    item.phone = normalized_phone
    item.id_card_no = payload.id_card_no.strip().upper()
    item.gender = payload.gender
    item.age = payload.age
    item.wechat = _normalize_text(payload.wechat)
    item.education_level = _normalize_text(payload.education_level)
    item.region = _normalize_text(payload.region)
    item.nation = _normalize_text(payload.nation)
    item.household_region = _normalize_json(payload.household_region)
    item.id_card_address = _normalize_text(payload.id_card_address)
    item.id_card_front_file = _file_asset_payload(payload.id_card_front_file)
    item.id_card_back_file = _file_asset_payload(payload.id_card_back_file)
    item.school_name = _normalize_text(payload.school_name)
    item.graduation_date = _normalize_text(payload.graduation_date)
    item.education_certificate_file = _file_asset_payload(payload.education_certificate_file)
    item.is_employed = payload.is_employed
    item.company_name = _normalize_text(payload.company_name)
    item.company_post = _normalize_text(payload.company_post)
    item.contact_address = _normalize_text(payload.contact_address)
    item.student_status = payload.student_status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    changes = _student_change_diff(before, _student_snapshot(item))
    _audit_student_update(item, changes)
    db.add(item)
    db.commit()
    return get_student_detail(db, current_user, student_id)
