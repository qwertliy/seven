from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedPermission, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.business import Student, StudentChangeApplication
from app.schemas.students import StudentChangeApplicationCreateRequest, StudentSaveRequest, StudentUpdateRequest
from app.services.crm import _get_scope_user_ids, _get_user_profile_map
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit
from app.services.students import (
    GENDER_LABELS,
    STUDENT_SCOPE_MODULE,
    STUDENT_STATUS_LABELS,
    _audit_student_update,
    _can_access_student,
    _can_access_student_by_related_order,
    _normalize_phone,
    _normalize_json,
    _normalize_text,
    _file_asset_payload,
    _student_change_diff,
    _student_snapshot,
    _validate_student_payload,
)


BASIC_CHANGE_TYPE = "BASIC_INFO_CHANGE"
REPLACEMENT_TYPE = "STUDENT_REPLACEMENT"
APPLICATION_TYPE_LABELS = {
    BASIC_CHANGE_TYPE: "学员基础信息变更",
    REPLACEMENT_TYPE: "学员换人",
}
APPLICATION_BIZ_TYPES = {
    BASIC_CHANGE_TYPE: "education_student_basic_change",
    REPLACEMENT_TYPE: "education_student_replacement",
}
APPLICATION_PREFIXES = {
    BASIC_CHANGE_TYPE: "STUCHG",
    REPLACEMENT_TYPE: "STUREP",
}
ACTIVE_APPROVAL_STATUSES = {"PENDING_APPROVAL", "APPROVING"}


def _now_iso() -> str:
    """Return the current UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def _generate_application_no(db: Session, application_type: str) -> str:
    """Generate one readable student change application number."""
    prefix = f"{APPLICATION_PREFIXES[application_type]}{datetime.now(UTC).strftime('%Y%m%d')}"
    latest_no = (
        db.query(StudentChangeApplication.application_no)
        .filter(StudentChangeApplication.application_no.like(f"{prefix}%"))
        .order_by(StudentChangeApplication.application_no.desc())
        .first()
    )
    if latest_no and latest_no[0]:
        suffix = str(latest_no[0])[-4:]
        if suffix.isdigit():
            return f"{prefix}{int(suffix) + 1:04d}"
    return f"{prefix}0001"


def _user_permission_codes(db: Session, user_id: int) -> set[str]:
    """Return permission codes owned by one user."""
    rows = (
        db.query(UnifiedPermission.code)
        .join(UnifiedRolePermission, UnifiedRolePermission.permission_id == UnifiedPermission.id)
        .join(UnifiedUserRole, UnifiedUserRole.role_id == UnifiedRolePermission.role_id)
        .filter(UnifiedUserRole.user_id == user_id, UnifiedPermission.is_deleted.is_(False))
        .all()
    )
    return {row[0] for row in rows}


def _ensure_change_permission(db: Session, current_user: UnifiedUser, application_type: str) -> None:
    """Ensure the current user can submit the requested student change application."""
    permission_codes = _user_permission_codes(db, current_user.id)
    if "education:student:change-apply" not in permission_codes:
        raise AppError("STUDENT-CHANGE-PERMISSION-001", "无权提交学员信息变更审批", 403)
    if application_type == REPLACEMENT_TYPE and "education:student:replacement-apply" not in permission_codes:
        raise AppError("STUDENT-CHANGE-PERMISSION-002", "无权提交学员换人审批", 403)


def _student_payload_snapshot(payload: StudentSaveRequest) -> dict[str, Any]:
    """Convert a normalized payload into a student field snapshot."""
    return {
        "student_name": payload.student_name.strip(),
        "phone": _normalize_phone(payload.phone),
        "id_card_no": payload.id_card_no.strip().upper(),
        "gender": payload.gender,
        "age": payload.age,
        "wechat": _normalize_text(payload.wechat),
        "education_level": _normalize_text(payload.education_level),
        "region": _normalize_text(payload.region),
        "nation": _normalize_text(payload.nation),
        "household_region": _normalize_json(payload.household_region),
        "id_card_address": _normalize_text(payload.id_card_address),
        "id_card_front_file": _file_asset_payload(payload.id_card_front_file),
        "id_card_back_file": _file_asset_payload(payload.id_card_back_file),
        "school_name": _normalize_text(payload.school_name),
        "graduation_date": _normalize_text(payload.graduation_date),
        "education_certificate_file": _file_asset_payload(payload.education_certificate_file),
        "is_employed": payload.is_employed,
        "company_name": _normalize_text(payload.company_name),
        "company_post": _normalize_text(payload.company_post),
        "contact_address": _normalize_text(payload.contact_address),
        "student_status": payload.student_status,
        "remark": _normalize_text(payload.remark),
    }


def _change_summary(diff_items: list[dict[str, str]], application_type: str) -> str:
    """Build a readable change summary."""
    if not diff_items:
        return "未变更字段"
    important = diff_items
    if application_type == REPLACEMENT_TYPE:
        important = [item for item in diff_items if item.get("field") in {"phone", "id_card_no"}] or diff_items
    parts = [f"{item['fieldName']}由【{item['oldValue']}】改为【{item['newValue']}】" for item in important[:6]]
    suffix = f"等{len(diff_items)}项" if len(diff_items) > 6 else ""
    return "、".join(parts) + suffix


def _build_snapshot(item: StudentChangeApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval snapshot data for one student change application."""
    return {
        "applicationNo": item.application_no,
        "applicationType": item.application_type,
        "applicationTypeLabel": APPLICATION_TYPE_LABELS.get(item.application_type, item.application_type),
        "studentId": item.student_id,
        "studentNo": item.student_no_snapshot,
        "studentName": item.student_name_snapshot,
        "phone": item.phone_snapshot,
        "idCardNo": item.id_card_no_snapshot,
        "changeReason": item.change_reason,
        "changeSummary": _change_summary(item.diff_items or [], item.application_type),
        "diffItems": item.diff_items or [],
        "beforeSnapshot": item.before_snapshot or {},
        "afterSnapshot": item.after_snapshot or {},
        "applicantName": applicant.real_name,
    }


def _build_variables(item: StudentChangeApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval variables for student change routing."""
    diff_items = item.diff_items or []
    changed_fields = {entry.get("field") for entry in diff_items}
    phone_changed = "phone" in changed_fields
    id_card_changed = "id_card_no" in changed_fields
    return {
        "amount": len(diff_items),
        "applicationType": item.application_type,
        "studentId": item.student_id,
        "changedFieldCount": len(diff_items),
        "phoneChanged": phone_changed,
        "idCardChanged": id_card_changed,
        "identityChanged": phone_changed and id_card_changed,
        "studentStatus": (item.after_snapshot or {}).get("student_status"),
        "ownerId": (item.before_snapshot or {}).get("owner_id"),
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
    }


def _submit_student_change_approval(db: Session, item: StudentChangeApplication, applicant: UnifiedUser) -> ApprovalInstance:
    """Create an approval instance for one student change application."""
    biz_type = APPLICATION_BIZ_TYPES[item.application_type]
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == biz_type,
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("STUDENT-CHANGE-APPROVAL-001", f"未找到启用中的{APPLICATION_TYPE_LABELS[item.application_type]}定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("STUDENT-CHANGE-APPROVAL-002", "学员变更审批版本不存在", 400)

    from app.services.approval_engine import _create_action_log, _generate_instance_no, _get_start_node, _next_runtime_steps, _notify_pending_approval_tasks

    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type=biz_type,
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"{APPLICATION_TYPE_LABELS[item.application_type]} - {item.student_name_snapshot} - {item.application_no}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json=_build_snapshot(item, applicant),
        variables_json=_build_variables(item, applicant),
        latest_action="SUBMIT",
        latest_action_at=_now_iso(),
        feishu_approval_code=definition.feishu_approval_code,
        submitted_at=_now_iso(),
        created_by=applicant.id,
        updated_by=applicant.id,
    )
    db.add(instance)
    db.flush()
    runtime = _next_runtime_steps(
        db=db,
        instance=instance,
        version=version,
        current_node_key=_get_start_node(version.dsl_json)["key"],
        applicant=applicant,
        operator=applicant,
    )
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.change_reason)
    if runtime["finished"]:
        instance.status = "APPROVED"
    item.approval_instance_id = instance.id
    item.approval_status = "APPROVING" if instance.status == "RUNNING" else "APPROVED"
    db.add_all([item, instance])
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _serialize_application(item: StudentChangeApplication, applicant_name: str | None = None) -> dict[str, Any]:
    """Serialize one student change application."""
    return {
        "id": item.id,
        "applicationNo": item.application_no,
        "studentId": item.student_id,
        "studentNo": item.student_no_snapshot,
        "studentName": item.student_name_snapshot,
        "phone": item.phone_snapshot,
        "idCardNo": item.id_card_no_snapshot,
        "applicationType": item.application_type,
        "applicationTypeLabel": APPLICATION_TYPE_LABELS.get(item.application_type, item.application_type),
        "approvalStatus": item.approval_status,
        "approvalInstanceId": item.approval_instance_id,
        "beforeSnapshot": item.before_snapshot,
        "afterSnapshot": item.after_snapshot,
        "diffItems": item.diff_items or [],
        "changeReason": item.change_reason,
        "conflictReason": item.conflict_reason,
        "applicantName": applicant_name,
        "appliedAt": item.applied_at,
        "approvedAt": item.approved_at,
        "rejectedAt": item.rejected_at,
        "canceledAt": item.canceled_at,
        "createdBy": item.created_by,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }


def create_student_change_application(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    payload: StudentChangeApplicationCreateRequest,
) -> dict[str, Any]:
    """Create a student change application and submit it for approval."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权编辑该学员", 403)

    _validate_student_payload(db, payload, student_id)
    before = _student_snapshot(student)
    after = _student_payload_snapshot(payload)
    diff_items = _student_change_diff(before, after)
    if not diff_items:
        raise AppError("STUDENT-CHANGE-NO-DIFF", "未检测到变更内容", 400)

    application_type = BASIC_CHANGE_TYPE
    _ensure_change_permission(db, current_user, application_type)

    existing = (
        db.query(StudentChangeApplication.id)
        .filter(
            StudentChangeApplication.student_id == student_id,
            StudentChangeApplication.approval_status.in_(sorted(ACTIVE_APPROVAL_STATUSES)),
            StudentChangeApplication.is_deleted.is_(False),
        )
        .first()
    )
    if existing is not None:
        raise AppError("STUDENT-CHANGE-ACTIVE-EXISTS", "该学员已有审批中的信息变更申请，请审批完成后再提交", 400)

    item = StudentChangeApplication(
        application_no=_generate_application_no(db, application_type),
        student_id=student.id,
        student_no_snapshot=student.student_no,
        student_name_snapshot=student.student_name,
        phone_snapshot=student.phone,
        id_card_no_snapshot=student.id_card_no,
        application_type=application_type,
        approval_status="PENDING_APPROVAL",
        before_snapshot=before,
        after_snapshot=after,
        diff_items=diff_items,
        change_reason=payload.change_reason.strip(),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    approval_instance = _submit_student_change_approval(db, item, current_user)

    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"提交学员【{student.student_name}】{APPLICATION_TYPE_LABELS[application_type]}审批，变更：{_change_summary(diff_items, application_type)}")
    set_audit_diff(diff_items)
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id,
        source=APPLICATION_BIZ_TYPES[application_type],
    )
    db.refresh(item)
    if item.approval_status == "APPROVED":
        apply_student_change_application(db, item, current_user)
        db.commit()
        db.refresh(item)
    return _serialize_application(item, current_user.real_name)


def update_student_via_change_application(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    payload: StudentUpdateRequest,
) -> dict[str, Any]:
    """Compatibility path that turns legacy student updates into approval applications."""
    change_payload = StudentChangeApplicationCreateRequest(
        studentName=payload.student_name,
        phone=payload.phone,
        idCardNo=payload.id_card_no,
        gender=payload.gender,
        age=payload.age,
        wechat=payload.wechat,
        educationLevel=payload.education_level,
        region=payload.region,
        nation=payload.nation,
        householdRegion=payload.household_region,
        idCardAddress=payload.id_card_address,
        idCardFrontFile=payload.id_card_front_file,
        idCardBackFile=payload.id_card_back_file,
        schoolName=payload.school_name,
        graduationDate=payload.graduation_date,
        educationCertificateFile=payload.education_certificate_file,
        isEmployed=payload.is_employed,
        companyName=payload.company_name,
        companyPost=payload.company_post,
        contactAddress=payload.contact_address,
        studentStatus=payload.student_status,
        remark=payload.remark,
        changeReason="编辑学员信息",
    )
    return create_student_change_application(db, current_user, student_id, change_payload)


def list_student_change_applications(
    db: Session,
    current_user: UnifiedUser,
    student_id: int,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int]:
    """List change applications for one visible student."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权查看该学员", 403)
    query = db.query(StudentChangeApplication).filter(StudentChangeApplication.student_id == student_id, StudentChangeApplication.is_deleted.is_(False))
    total = query.count()
    rows = query.order_by(StudentChangeApplication.created_at.desc(), StudentChangeApplication.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    user_map = _get_user_profile_map(db, {item.created_by for item in rows if item.created_by})
    return [_serialize_application(item, user_map.get(item.created_by or -1, {}).get("name")) for item in rows], total


def get_student_change_application_detail(db: Session, current_user: UnifiedUser, application_id: int) -> dict[str, Any]:
    """Return one visible student change application detail."""
    item = db.query(StudentChangeApplication).filter(StudentChangeApplication.id == application_id, StudentChangeApplication.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("STUDENT-CHANGE-NOT-FOUND", "学员变更申请不存在", 404)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, STUDENT_SCOPE_MODULE)
    student = db.query(Student).filter(Student.id == item.student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("STUDENT-NOT-FOUND", "学员不存在", 404)
    if not _can_access_student(student, visible_user_ids) and not _can_access_student_by_related_order(db, student.id, visible_user_ids):
        raise AppError("STUDENT-FORBIDDEN", "无权查看该申请", 403)
    user_map = _get_user_profile_map(db, {item.created_by} if item.created_by else set())
    return _serialize_application(item, user_map.get(item.created_by or -1, {}).get("name"))


def _snapshot_matches_current(student: Student, before_snapshot: dict[str, Any]) -> bool:
    """Return whether a student still matches the application baseline."""
    current = _student_snapshot(student)
    return all(current.get(field) == before_snapshot.get(field) for field in before_snapshot)


def _apply_snapshot_to_student(student: Student, after_snapshot: dict[str, Any], operator_id: int | None) -> None:
    """Apply an approved student snapshot to the student master row."""
    student.student_name = str(after_snapshot["student_name"])
    student.phone = str(after_snapshot["phone"])
    student.id_card_no = str(after_snapshot["id_card_no"])
    student.gender = str(after_snapshot["gender"])
    student.age = after_snapshot.get("age")
    student.wechat = after_snapshot.get("wechat")
    student.education_level = after_snapshot.get("education_level")
    student.region = after_snapshot.get("region")
    student.nation = after_snapshot.get("nation")
    student.household_region = after_snapshot.get("household_region")
    student.id_card_address = after_snapshot.get("id_card_address")
    student.id_card_front_file = after_snapshot.get("id_card_front_file")
    student.id_card_back_file = after_snapshot.get("id_card_back_file")
    student.school_name = after_snapshot.get("school_name")
    student.graduation_date = after_snapshot.get("graduation_date")
    student.education_certificate_file = after_snapshot.get("education_certificate_file")
    student.is_employed = after_snapshot.get("is_employed")
    student.company_name = after_snapshot.get("company_name")
    student.company_post = after_snapshot.get("company_post")
    student.contact_address = after_snapshot.get("contact_address")
    student.student_status = str(after_snapshot["student_status"])
    student.remark = after_snapshot.get("remark")
    student.updated_by = operator_id


def apply_student_change_application(db: Session, item: StudentChangeApplication, operator: UnifiedUser) -> None:
    """Apply one approved student change application to the student master row."""
    if item.approval_status not in {"APPROVED", "APPLIED"}:
        return
    if item.approval_status == "APPLIED":
        return
    student = db.query(Student).filter(Student.id == item.student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        item.approval_status = "APPLY_CONFLICT"
        item.conflict_reason = "学员不存在或已删除"
        item.updated_by = operator.id
        db.add(item)
        return
    if not _snapshot_matches_current(student, item.before_snapshot or {}):
        item.approval_status = "APPLY_CONFLICT"
        item.conflict_reason = "学员信息已发生变化，请重新提交审批"
        item.updated_by = operator.id
        db.add(item)
        set_audit_target("education_student", student.id, student.student_name)
        set_audit_content(f"学员【{student.student_name}】变更审批已通过，但当前资料与提交时不一致，未自动生效")
        set_audit_diff(item.diff_items or [])
        return

    pseudo_payload = StudentSaveRequest(
        studentName=item.after_snapshot["student_name"],
        phone=item.after_snapshot["phone"],
        idCardNo=item.after_snapshot["id_card_no"],
        gender=item.after_snapshot["gender"],
        age=item.after_snapshot.get("age"),
        wechat=item.after_snapshot.get("wechat"),
        educationLevel=item.after_snapshot.get("education_level"),
        region=item.after_snapshot.get("region"),
        nation=item.after_snapshot.get("nation"),
        householdRegion=item.after_snapshot.get("household_region"),
        idCardAddress=item.after_snapshot.get("id_card_address"),
        idCardFrontFile=item.after_snapshot.get("id_card_front_file"),
        idCardBackFile=item.after_snapshot.get("id_card_back_file"),
        schoolName=item.after_snapshot.get("school_name"),
        graduationDate=item.after_snapshot.get("graduation_date"),
        educationCertificateFile=item.after_snapshot.get("education_certificate_file"),
        isEmployed=item.after_snapshot.get("is_employed"),
        companyName=item.after_snapshot.get("company_name"),
        companyPost=item.after_snapshot.get("company_post"),
        contactAddress=item.after_snapshot.get("contact_address"),
        studentStatus=item.after_snapshot["student_status"],
        remark=item.after_snapshot.get("remark"),
    )
    _validate_student_payload(db, pseudo_payload, student.id)
    _apply_snapshot_to_student(student, item.after_snapshot or {}, operator.id)
    item.approval_status = "APPLIED"
    item.approved_at = item.approved_at or _now_iso()
    item.applied_at = _now_iso()
    item.updated_by = operator.id
    set_audit_target("education_student", student.id, student.student_name)
    set_audit_content(f"审批通过并更新学员【{student.student_name}】信息，变更：{_change_summary(item.diff_items or [], item.application_type)}")
    set_audit_diff(item.diff_items or [])
    db.add_all([student, item])


def handle_student_change_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Sync student change application state after approval finishes."""
    item = (
        db.query(StudentChangeApplication)
        .filter(StudentChangeApplication.id == instance.biz_id, StudentChangeApplication.is_deleted.is_(False))
        .first()
    )
    if item is None:
        return
    if target_status == "APPROVED":
        item.approval_status = "APPROVED"
        item.approved_at = item.approved_at or _now_iso()
        item.updated_by = operator.id
        db.add(item)
        apply_student_change_application(db, item, operator)
        return
    if target_status == "REJECTED":
        item.approval_status = "APPROVAL_REJECTED"
        item.rejected_at = item.rejected_at or _now_iso()
        set_audit_target("education_student", item.student_id, item.student_name_snapshot)
        set_audit_content(f"驳回学员【{item.student_name_snapshot}】{APPLICATION_TYPE_LABELS.get(item.application_type, '信息变更')}审批")
        set_audit_diff(item.diff_items or [])
    elif target_status in {"CANCELED", "TERMINATED"}:
        item.approval_status = target_status
        item.canceled_at = item.canceled_at or _now_iso()
        set_audit_target("education_student", item.student_id, item.student_name_snapshot)
        set_audit_content(f"取消学员【{item.student_name_snapshot}】{APPLICATION_TYPE_LABELS.get(item.application_type, '信息变更')}审批")
        set_audit_diff(item.diff_items or [])
    item.updated_by = operator.id
    db.add(item)
