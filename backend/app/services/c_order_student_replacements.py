from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import inspect as sa_inspect, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance
from app.models.auth import UnifiedUser
from app.models.booking import EducationClass, EducationClassStudent
from app.models.business import (
    COrder,
    COrderFeeItem,
    COrderPerformanceAttribution,
    COrderStudentReplacementApplication,
    CPaymentOrder,
    CPaymentRecord,
    FinanceFundLedger,
    FinanceFundLedgerAllocation,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    FinanceReceivable,
    Student,
    SystemOrderChannel,
)
from app.schemas.crm import COrderStudentReplacementApplicationCreateRequest
from app.schemas.students import StudentSaveRequest
from app.services.crm_c import (
    _assert_c_order_access,
    _create_or_update_student_from_paid_order,
    _generate_biz_no,
    _get_c_order_or_404,
    _money,
    _normalize_id_card_no,
    _normalize_phone,
    _normalize_text,
    serialize_c_order,
)
from app.services.c_order_events import record_c_order_event
from app.services.feishu_approval import sync_feishu_approval_instance_after_commit
from app.services.students import _validate_student_payload


ACTIVE_REPLACEMENT_STATUSES = {"PENDING_APPROVAL", "APPROVING", "APPROVED"}

ORDER_CLONE_EXCLUDED_COLUMNS = {
    "id",
    "created_at",
    "updated_at",
    "order_no",
    "student_id",
    "customer_name",
    "phone",
    "payment_status",
    "status",
    "source_type",
    "source_id",
    "source_owner_id",
    "teacher_id",
    "teaching_class_id",
    "legacy_student_id",
    "legacy_student_num",
    "order_effect_status",
    "order_effect_reason",
    "student_material_snapshot",
    "legacy_payload",
    "created_by",
    "updated_by",
    "remark",
}


def _now_iso() -> str:
    """Return the current UTC timestamp string."""
    return datetime.now(UTC).isoformat()


def _student_snapshot(student: Student | None) -> dict[str, Any] | None:
    """Build a compact student snapshot for replacement records."""
    if student is None:
        return None
    return {
        "studentId": student.id,
        "studentNo": student.student_no,
        "studentName": student.student_name,
        "phone": student.phone,
        "idCardNo": student.id_card_no,
        "ownerId": student.owner_id,
        "sourceOwnerId": student.source_owner_id,
        "latestOrderId": student.latest_order_id,
        "orderCount": student.order_count,
    }


def _order_snapshot(order: COrder, channel: SystemOrderChannel | None = None, student: Student | None = None) -> dict[str, Any]:
    """Build a compact order snapshot for replacement records."""
    student_material_snapshot = order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "customerName": order.customer_name,
        "phone": order.phone,
        "idCardNo": _normalize_text(student_material_snapshot.get("idCardNo")) or (student.id_card_no if student else None),
        "productId": order.product_id,
        "productName": order.product_name,
        "amount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "paymentStatus": order.payment_status,
        "status": order.status,
        "orderEffectStatus": order.order_effect_status,
        "orderEffectReason": order.order_effect_reason,
        "channelId": order.channel_id,
        "channelName": channel.channel_name if channel else None,
        "ownerId": order.owner_id,
        "companyId": order.company_id,
        "companyName": order.company_name_snapshot,
        "siteId": order.site_id,
        "siteName": order.site_name_snapshot,
    }


def _copy_c_order_columns(order: COrder) -> dict[str, Any]:
    """Copy all inherited C-order scalar columns for a replacement order."""
    mapper = sa_inspect(COrder)
    return {
        column.key: getattr(order, column.key)
        for column in mapper.columns
        if column.key not in ORDER_CLONE_EXCLUDED_COLUMNS
    }


def _replacement_target_needs_extra_payment(order: COrder) -> bool:
    """Return whether the replacement target order should wait for extra payment."""
    if order.status == "FREE_SERVICE" or order.payment_status == "FREE_SERVICE":
        return False
    return _money(order.paid_amount) < _money(order.amount)


def _replacement_target_payment_status(order: COrder) -> str:
    """Return the payment status for a replacement target order."""
    if not _replacement_target_needs_extra_payment(order):
        return order.payment_status
    return "PARTIAL" if _money(order.paid_amount) > 0 else "UNPAID"


def _replacement_target_order_status(order: COrder) -> str:
    """Return the order status for a replacement target order."""
    if _replacement_target_needs_extra_payment(order):
        return "PENDING_EXTRA_PAYMENT"
    return order.status


def _target_student_payload(payload: COrderStudentReplacementApplicationCreateRequest) -> StudentSaveRequest:
    """Convert replacement target fields to the common student validator payload."""
    return StudentSaveRequest(
        studentName=payload.target_student_name.strip(),
        phone=payload.target_phone.strip(),
        idCardNo=payload.target_id_card_no.strip().upper(),
        gender=payload.target_gender,
        age=payload.target_age,
        wechat=payload.target_wechat,
        educationLevel=payload.target_education_level,
        region=payload.target_region,
        isEmployed=payload.target_is_employed,
        companyName=payload.target_company_name,
        companyPost=payload.target_company_post,
        contactAddress=payload.target_contact_address,
        studentStatus="ACTIVE",
        remark=payload.remark,
    )


def _target_snapshot(payload: COrderStudentReplacementApplicationCreateRequest) -> dict[str, Any]:
    """Build normalized target student fields for approval snapshots."""
    return {
        "studentName": payload.target_student_name.strip(),
        "phone": _normalize_phone(payload.target_phone) or payload.target_phone.strip(),
        "idCardNo": _normalize_id_card_no(payload.target_id_card_no),
        "gender": payload.target_gender,
        "age": payload.target_age,
        "wechat": _normalize_text(payload.target_wechat),
        "educationLevel": _normalize_text(payload.target_education_level),
        "region": _normalize_text(payload.target_region),
        "isEmployed": payload.target_is_employed,
        "companyName": _normalize_text(payload.target_company_name),
        "companyPost": _normalize_text(payload.target_company_post),
        "contactAddress": _normalize_text(payload.target_contact_address),
    }


def _build_approval_snapshot(item: COrderStudentReplacementApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval snapshot data for a C-order student replacement."""
    return {
        "applicationNo": item.application_no,
        "orderNo": item.source_order_no,
        "sourceStudentName": item.source_student_name_snapshot,
        "sourcePhone": item.source_phone_snapshot,
        "targetStudentName": item.target_student_name,
        "targetPhone": item.target_phone,
        "targetIdCardNo": item.target_id_card_no,
        "productName": (item.before_snapshot or {}).get("order", {}).get("productName"),
        "channelName": (item.before_snapshot or {}).get("order", {}).get("channelName"),
        "replacementReason": item.replacement_reason,
        "applicantName": applicant.real_name,
    }


def _build_approval_variables(item: COrderStudentReplacementApplication, applicant: UnifiedUser) -> dict[str, Any]:
    """Build approval variables for replacement routing."""
    order_snapshot = item.before_snapshot.get("order", {}) if isinstance(item.before_snapshot, dict) else {}
    return {
        "orderId": item.source_order_id,
        "sourceStudentId": item.source_student_id,
        "channelId": order_snapshot.get("channelId"),
        "ownerId": order_snapshot.get("ownerId"),
        "applicantId": applicant.id,
        "applicantDepartmentId": applicant.department_id,
    }


def _submit_replacement_approval(db: Session, item: COrderStudentReplacementApplication, applicant: UnifiedUser) -> ApprovalInstance:
    """Create an approval instance for one C-order student replacement."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.biz_type == "crm_c_order_student_replacement",
            ApprovalDefinition.status == "ACTIVE",
            ApprovalDefinition.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinition.id.asc())
        .first()
    )
    if definition is None or definition.current_version_id is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-APPROVAL-001", "未找到启用中的订单换人审批定义", 400)
    version = db.query(ApprovalDefinitionVersion).filter(ApprovalDefinitionVersion.id == definition.current_version_id).first()
    if version is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-APPROVAL-002", "订单换人审批版本不存在", 400)

    from app.services.approval_engine import _create_action_log, _generate_instance_no, _get_start_node, _next_runtime_steps, _notify_pending_approval_tasks

    instance = ApprovalInstance(
        instance_no=_generate_instance_no(db),
        definition_id=definition.id,
        version_id=version.id,
        biz_type="crm_c_order_student_replacement",
        biz_id=item.id,
        biz_code=item.application_no,
        title=f"订单换人审批 - {item.source_order_no} - {item.application_no}",
        status="RUNNING",
        applicant_id=applicant.id,
        applicant_department_id=applicant.department_id,
        submit_source="MANUAL",
        snapshot_json=_build_approval_snapshot(item, applicant),
        variables_json=_build_approval_variables(item, applicant),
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
    _create_action_log(db, instance.id, "SUBMIT", applicant.id, applicant.real_name, None, "RUNNING", item.replacement_reason)
    if runtime["finished"]:
        instance.status = "APPROVED"
    item.approval_instance_id = instance.id
    item.application_status = "APPROVING" if instance.status == "RUNNING" else "APPROVED"
    db.add_all([item, instance])
    _notify_pending_approval_tasks(db, instance=instance, applicant=applicant, operator_id=applicant.id)
    return instance


def _candidate_order_query(db: Session, student_id: int):
    """Return base candidate orders for one student replacement application."""
    return (
        db.query(COrder)
        .filter(
            COrder.student_id == student_id,
            COrder.product_id.is_not(None),
            COrder.is_deleted.is_(False),
        )
    )


def list_student_replacement_candidate_orders(db: Session, order_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """List replaceable orders for the student bound to one deal order."""
    source_order = _get_c_order_or_404(db, order_id)
    _assert_c_order_access(db, current_user, source_order)
    if source_order.student_id is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-STUDENT-001", "当前订单未绑定学员，不能发起换人", 400)
    student = db.query(Student).filter(Student.id == source_order.student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-STUDENT-002", "当前订单绑定的学员不存在，不能发起换人", 400)
    rows = _candidate_order_query(db, student.id).order_by(COrder.created_at.desc(), COrder.id.desc()).all()
    channel_map = {
        row.id: row
        for row in db.query(SystemOrderChannel).filter(SystemOrderChannel.id.in_([item.channel_id for item in rows if item.channel_id] or [-1])).all()
    }
    return {
        "sourceOrderId": source_order.id,
        "sourceOrderNo": source_order.order_no,
        "student": _student_snapshot(student),
        "items": [
            serialize_c_order(row, channel=channel_map.get(row.channel_id))
            | {"replaceable": _is_order_replaceable(db, row), "replacementBlockReason": _replacement_block_reason(db, row)}
            for row in rows
        ],
    }


def _replacement_block_reason(db: Session, order: COrder) -> str | None:
    """Return why an order cannot be replaced, if blocked."""
    if order.student_id is None:
        return "订单未绑定学员"
    if order.order_effect_status == "INVALID":
        return "订单已失效"
    if order.payment_status != "PAID" and order.status not in {"FREE_SERVICE", "EFFECTIVE_PENDING_PAYMENT"}:
        return "订单未生效"
    active = (
        db.query(COrderStudentReplacementApplication.id)
        .filter(
            COrderStudentReplacementApplication.source_order_id == order.id,
            COrderStudentReplacementApplication.application_status.in_(sorted(ACTIVE_REPLACEMENT_STATUSES)),
            COrderStudentReplacementApplication.is_deleted.is_(False),
        )
        .first()
    )
    if active is not None:
        return "订单已有进行中的换人申请"
    return None


def _is_order_replaceable(db: Session, order: COrder) -> bool:
    """Return whether one order is currently replaceable."""
    return _replacement_block_reason(db, order) is None


def create_c_order_student_replacement_application(
    db: Session,
    payload: COrderStudentReplacementApplicationCreateRequest,
    current_user: UnifiedUser,
) -> dict[str, Any]:
    """Create one C-order student replacement application."""
    order = _get_c_order_or_404(db, payload.source_order_id)
    _assert_c_order_access(db, current_user, order)
    block_reason = _replacement_block_reason(db, order)
    if block_reason:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-BLOCKED", block_reason, 400)
    source_student = db.query(Student).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first() if order.student_id else None
    if source_student is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-STUDENT-003", "原学员不存在，不能发起换人", 400)
    _validate_student_payload(db, _target_student_payload(payload))
    target = _target_snapshot(payload)
    channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.id == order.channel_id).first() if order.channel_id else None
    item = COrderStudentReplacementApplication(
        application_no=_generate_biz_no(db, COrderStudentReplacementApplication, "application_no", "SR"),
        source_order_id=order.id,
        source_order_no=order.order_no,
        source_student_id=source_student.id,
        source_student_name_snapshot=source_student.student_name,
        source_phone_snapshot=source_student.phone,
        target_student_name=target["studentName"],
        target_phone=target["phone"],
        target_id_card_no=target["idCardNo"],
        target_gender=target["gender"],
        target_age=target["age"],
        target_wechat=target["wechat"],
        target_education_level=target["educationLevel"],
        target_region=target["region"],
        target_is_employed=target["isEmployed"],
        target_company_name=target["companyName"],
        target_company_post=target["companyPost"],
        target_contact_address=target["contactAddress"],
        application_status="PENDING_APPROVAL",
        before_snapshot={"order": _order_snapshot(order, channel, source_student), "student": _student_snapshot(source_student)},
        after_snapshot={"targetStudent": target},
        replacement_reason=payload.replacement_reason.strip(),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.flush()
    approval_instance = _submit_replacement_approval(db, item, current_user)
    set_audit_target("c_order_student_replacement_application", item.id, item.application_no)
    set_audit_content(f"提交订单【{order.order_no}】换人申请，原学员【{source_student.student_name}】，新学员【{item.target_student_name}】")
    set_audit_diff({"before": item.before_snapshot, "after": item.after_snapshot})
    db.commit()
    sync_feishu_approval_instance_after_commit(
        db,
        instance_id=approval_instance.id,
        source="crm_c_order_student_replacement",
    )
    db.refresh(item)
    if item.application_status == "APPROVED":
        apply_c_order_student_replacement(db, item, current_user)
        db.commit()
        db.refresh(item)
        sync_student_replacement_application_to_hanlian_academy(db, item.id, current_user)
    return serialize_student_replacement_application(item)


def _clone_order_for_target(order: COrder, item: COrderStudentReplacementApplication, operator_id: int) -> COrder:
    """Clone source order fields into a new replacement order."""
    target_snapshot = dict(order.student_material_snapshot or {})
    target_snapshot.update(
        {
            "studentName": item.target_student_name,
            "customerName": item.target_student_name,
            "phone": item.target_phone,
            "idCardNo": item.target_id_card_no,
            "sex": item.target_gender,
            "studentRegionTypeLabel": item.target_region,
            "isEmployed": item.target_is_employed,
            "wechat": item.target_wechat,
            "replacementApplicationNo": item.application_no,
            "sourceOrderNo": order.order_no,
        }
    )
    inherited_values = _copy_c_order_columns(order)
    return COrder(
        **inherited_values,
        order_no="",  # filled by caller after db lookup is available
        customer_name=item.target_student_name,
        phone=item.target_phone,
        payment_status=_replacement_target_payment_status(order),
        status=_replacement_target_order_status(order),
        source_type="STUDENT_REPLACEMENT",
        source_id=item.id,
        order_effect_status="VALID",
        source_owner_id=order.source_owner_id or order.owner_id,
        student_material_snapshot=target_snapshot,
        legacy_payload={"replacementSourceOrderId": order.id, "replacementApplicationId": item.id},
        created_by=operator_id,
        updated_by=operator_id,
        remark=f"由订单【{order.order_no}】换人生成；原因：{item.replacement_reason}",
    )


def _refresh_source_student_summary(db: Session, student: Student, operator_id: int) -> None:
    """Refresh source student order counters after replacement invalidates one order."""
    valid_orders = (
        db.query(COrder)
        .filter(COrder.student_id == student.id, COrder.is_deleted.is_(False), COrder.order_effect_status != "INVALID")
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    student.order_count = len(valid_orders)
    student.latest_order_id = valid_orders[0].id if valid_orders else None
    student.last_enrolled_at = valid_orders[0].created_at if valid_orders else None
    student.updated_by = operator_id
    db.add(student)


def _close_source_class_links(db: Session, order: COrder, operator_id: int) -> None:
    """Close class links for the replaced source order."""
    rows = db.query(EducationClassStudent).filter(EducationClassStudent.order_id == order.id, EducationClassStudent.is_deleted.is_(False)).all()
    class_ids = {row.class_id for row in rows}
    for row in rows:
        row.status = "REMOVED"
        row.is_deleted = True
        row.updated_by = operator_id
        row.remark = f"订单换人后关闭，原订单：{order.order_no}"
        db.add(row)
    if class_ids:
        for class_id in class_ids:
            active_count = (
                db.query(EducationClassStudent.id)
                .filter(EducationClassStudent.class_id == class_id, EducationClassStudent.is_deleted.is_(False), EducationClassStudent.status == "ACTIVE")
                .count()
            )
            class_item = db.query(EducationClass).filter(EducationClass.id == class_id).first()
            if class_item is not None:
                class_item.student_count = active_count
                class_item.updated_by = operator_id
                db.add(class_item)


def _copy_order_fee_items(db: Session, source_order: COrder, target_order: COrder, operator_id: int) -> None:
    """Copy order fee snapshots to the replacement target order."""
    rows = (
        db.query(COrderFeeItem)
        .filter(COrderFeeItem.order_id == source_order.id, COrderFeeItem.is_deleted.is_(False))
        .order_by(COrderFeeItem.id.asc())
        .all()
    )
    for row in rows:
        db.add(
            COrderFeeItem(
                order_id=target_order.id,
                product_id=row.product_id,
                source_component_id=row.source_component_id,
                component_code=row.component_code,
                component_name=row.component_name,
                component_type=row.component_type,
                amount=row.amount,
                paid_amount=0,
                refunded_amount=0,
                revenue_included=row.revenue_included,
                commission_included=row.commission_included,
                refundable=row.refundable,
                payable_required=row.payable_required,
                payable_type=row.payable_type,
                payable_status="NONE",
                payout_limit=row.payout_limit,
                payout_count=0,
                payout_status="NONE",
                payee_type=row.payee_type,
                payee_id=row.payee_id,
                payee_name=row.payee_name,
                payee_snapshot=row.payee_snapshot,
                snapshot_json=row.snapshot_json,
                owner_id=target_order.owner_id,
                created_by=operator_id,
                updated_by=operator_id,
                remark=f"订单换人复制自【{source_order.order_no}】",
            )
        )


def _replacement_order_snapshot_patch(source_order: COrder, target_order: COrder, target_student: Student) -> dict[str, Any]:
    """Build replacement order fields for related record snapshots."""
    return {
        "orderId": target_order.id,
        "orderNo": target_order.order_no,
        "studentId": target_student.id,
        "studentName": target_student.student_name,
        "customerName": target_order.customer_name,
        "phone": target_order.phone,
    }


def _patch_snapshot_order_fields(value: Any, source_order: COrder, target_order: COrder, target_student: Student) -> Any:
    """Patch common order fields in one JSON snapshot without changing unrelated data."""
    if not isinstance(value, dict):
        return value
    patch = _replacement_order_snapshot_patch(source_order, target_order, target_student)
    result = dict(value)
    for key, patched_value in patch.items():
        if key in result:
            result[key] = patched_value
    if result.get("sourceTable") == "c_orders" and result.get("sourceId") == source_order.id:
        result["sourceId"] = target_order.id
        if result.get("sourceNo") == source_order.order_no:
            result["sourceNo"] = target_order.order_no
    return result


def _retarget_common_order_columns(row: Any, source_order: COrder, target_order: COrder, target_student: Student, operator_id: int) -> None:
    """Point common order-related columns on one row to the replacement order."""
    if hasattr(row, "order_id") and getattr(row, "order_id", None) == source_order.id:
        row.order_id = target_order.id
    if hasattr(row, "order_no") and getattr(row, "order_no", None) == source_order.order_no:
        row.order_no = target_order.order_no
    if hasattr(row, "student_id") and getattr(row, "student_id", None) == source_order.student_id:
        row.student_id = target_student.id
    if hasattr(row, "student_name_snapshot") and getattr(row, "student_name_snapshot", None) == source_order.customer_name:
        row.student_name_snapshot = target_order.customer_name
    if hasattr(row, "phone_snapshot") and getattr(row, "phone_snapshot", None) == source_order.phone:
        row.phone_snapshot = target_order.phone
    if hasattr(row, "customer_name_snapshot") and getattr(row, "customer_name_snapshot", None) == source_order.customer_name:
        row.customer_name_snapshot = target_order.customer_name
    if hasattr(row, "source_snapshot"):
        row.source_snapshot = _patch_snapshot_order_fields(getattr(row, "source_snapshot", None), source_order, target_order, target_student)
    row.updated_by = operator_id


def _retarget_source_order_columns(row: Any, source_order: COrder, target_order: COrder) -> None:
    """Point source columns at the replacement order only when the source is c_orders."""
    if getattr(row, "source_table", None) == "c_orders" and getattr(row, "source_id", None) == source_order.id:
        row.source_id = target_order.id
        if getattr(row, "source_no", None) == source_order.order_no:
            row.source_no = target_order.order_no


def _retarget_order_finance_records(db: Session, source_order: COrder, target_order: COrder, target_student: Student, operator_id: int) -> None:
    """Move current order finance/payment associations from the source order to the replacement order."""
    for row in db.query(CPaymentOrder).filter(CPaymentOrder.order_id == source_order.id).all():
        row.order_id = target_order.id
        if row.target_type in {"C_ORDER", "ORDER"} and row.target_id == source_order.id:
            row.target_id = target_order.id
            row.target_no = target_order.order_no
        row.updated_by = operator_id
        db.add(row)
    for row in db.query(CPaymentRecord).filter(CPaymentRecord.order_id == source_order.id, CPaymentRecord.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        if row.target_type in {"C_ORDER", "ORDER"} and row.target_id == source_order.id:
            row.target_id = target_order.id
            row.target_no = target_order.order_no
        db.add(row)
    for row in db.query(FinanceFundLedger).filter(FinanceFundLedger.order_id == source_order.id, FinanceFundLedger.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        if row.counterparty_type == "CUSTOMER" and row.counterparty_name == source_order.customer_name:
            row.counterparty_name = target_order.customer_name
        db.add(row)
    for row in db.query(FinanceFundLedgerAllocation).filter(FinanceFundLedgerAllocation.target_type == "C_ORDER", FinanceFundLedgerAllocation.target_id == source_order.id, FinanceFundLedgerAllocation.is_deleted.is_(False)).all():
        row.target_id = target_order.id
        if row.target_no == source_order.order_no:
            row.target_no = target_order.order_no
        row.source_snapshot = _patch_snapshot_order_fields(row.source_snapshot, source_order, target_order, target_student)
        row.updated_by = operator_id
        db.add(row)
    for row in db.query(FinanceReceivable).filter(FinanceReceivable.order_id == source_order.id, FinanceReceivable.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        if row.payer_type == "STUDENT" and row.payer_id == source_order.student_id:
            row.payer_id = target_student.id
            row.payer_name = target_order.customer_name
        db.add(row)
    for row in db.query(FinanceInvoiceApprovalRequest).filter(FinanceInvoiceApprovalRequest.order_id == source_order.id, FinanceInvoiceApprovalRequest.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        db.add(row)
    for row in db.query(FinanceInvoiceApprovalRequestItem).filter(FinanceInvoiceApprovalRequestItem.order_id == source_order.id, FinanceInvoiceApprovalRequestItem.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        db.add(row)
    for row in db.query(FinanceInvoiceApplication).filter(FinanceInvoiceApplication.order_id == source_order.id, FinanceInvoiceApplication.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        db.add(row)
    for row in db.query(FinanceInvoiceApplicationItem).filter(FinanceInvoiceApplicationItem.order_id == source_order.id, FinanceInvoiceApplicationItem.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        _retarget_source_order_columns(row, source_order, target_order)
        db.add(row)
    for row in db.query(COrderPerformanceAttribution).filter(COrderPerformanceAttribution.order_id == source_order.id, COrderPerformanceAttribution.is_deleted.is_(False)).all():
        _retarget_common_order_columns(row, source_order, target_order, target_student, operator_id)
        if row.source_type == "ORDER_DEAL" and row.source_id == source_order.id:
            row.source_id = target_order.id
            if row.source_no == source_order.order_no:
                row.source_no = target_order.order_no
        db.add(row)

    from app.services.finance import _sync_order_invoice_status

    _sync_order_invoice_status(db, source_order.id, operator_id)
    _sync_order_invoice_status(db, target_order.id, operator_id)


def apply_c_order_student_replacement(db: Session, item: COrderStudentReplacementApplication, operator: UnifiedUser) -> None:
    """Apply an approved C-order student replacement."""
    if item.application_status not in {"APPROVED", "APPLIED"}:
        return
    if item.application_status == "APPLIED":
        return
    order = db.query(COrder).filter(COrder.id == item.source_order_id, COrder.is_deleted.is_(False)).first()
    if order is None or order.order_effect_status == "INVALID":
        item.application_status = "APPLY_CONFLICT"
        item.conflict_reason = "原订单不存在或已失效"
        item.updated_by = operator.id
        db.add(item)
        return
    _validate_student_payload(db, _target_student_payload(_payload_from_item(item)))
    source_student = db.query(Student).filter(Student.id == item.source_student_id, Student.is_deleted.is_(False)).first() if item.source_student_id else None
    new_order = _clone_order_for_target(order, item, operator.id)
    new_order.order_no = _generate_biz_no(db, COrder, "order_no", "CO")
    db.add(new_order)
    db.flush()
    _copy_order_fee_items(db, order, new_order, operator.id)
    target_student = _create_or_update_student_from_paid_order(db, new_order, operator)
    new_order.student_id = target_student.id
    db.add(new_order)
    _retarget_order_finance_records(db, order, new_order, target_student, operator.id)
    record_c_order_event(
        db,
        new_order,
        event_type="ORDER_CREATED",
        title="订单创建",
        content=f"订单换人生成新订单，原订单：{order.order_no}",
        operator=operator,
        source="STUDENT_REPLACEMENT",
        source_table="c_order_student_replacement_applications",
        source_id=item.id,
        source_no=item.application_no,
    )
    order.order_effect_status = "INVALID"
    order.order_effect_reason = "STUDENT_REPLACED"
    order.updated_by = operator.id
    db.add(order)
    _close_source_class_links(db, order, operator.id)
    if source_student is not None:
        _refresh_source_student_summary(db, source_student, operator.id)
    from app.services.booking import trigger_auto_class_assignment_for_order

    trigger_auto_class_assignment_for_order(db, new_order, operator, source="STUDENT_REPLACEMENT")
    item.target_order_id = new_order.id
    item.target_student_id = target_student.id
    item.application_status = "APPLIED"
    item.approved_at = item.approved_at or _now_iso()
    item.applied_at = _now_iso()
    item.updated_by = operator.id
    db.add(item)
    set_audit_target("c_order_student_replacement_application", item.id, item.application_no)
    set_audit_content(f"订单【{order.order_no}】换人审批通过，关闭原订单并生成新订单【{new_order.order_no}】")
    set_audit_diff({"sourceOrderId": order.id, "targetOrderId": new_order.id, "targetStudentId": target_student.id})


def _payload_from_item(item: COrderStudentReplacementApplication) -> COrderStudentReplacementApplicationCreateRequest:
    """Rebuild a schema payload from an application item for shared validation."""
    return COrderStudentReplacementApplicationCreateRequest(
        sourceOrderId=item.source_order_id,
        targetStudentName=item.target_student_name,
        targetPhone=item.target_phone,
        targetIdCardNo=item.target_id_card_no,
        targetGender=item.target_gender,
        targetAge=item.target_age,
        targetWechat=item.target_wechat,
        targetEducationLevel=item.target_education_level,
        targetRegion=item.target_region,
        targetIsEmployed=item.target_is_employed,
        targetCompanyName=item.target_company_name,
        targetCompanyPost=item.target_company_post,
        targetContactAddress=item.target_contact_address,
        replacementReason=item.replacement_reason,
        remark=item.remark,
    )


def handle_student_replacement_approval_finished(db: Session, instance: ApprovalInstance, target_status: str, operator: UnifiedUser) -> None:
    """Sync C-order student replacement state after approval finishes."""
    item = (
        db.query(COrderStudentReplacementApplication)
        .filter(COrderStudentReplacementApplication.id == instance.biz_id, COrderStudentReplacementApplication.is_deleted.is_(False))
        .first()
    )
    if item is None:
        return
    if target_status == "APPROVED":
        item.application_status = "APPROVED"
        item.approved_at = item.approved_at or _now_iso()
        item.updated_by = operator.id
        db.add(item)
        apply_c_order_student_replacement(db, item, operator)
        return
    if target_status == "REJECTED":
        item.application_status = "APPROVAL_REJECTED"
        item.rejected_at = item.rejected_at or _now_iso()
        set_audit_content(f"驳回订单【{item.source_order_no}】换人审批")
    elif target_status in {"CANCELED", "TERMINATED"}:
        item.application_status = target_status
        item.canceled_at = item.canceled_at or _now_iso()
        set_audit_content(f"取消订单【{item.source_order_no}】换人审批")
    set_audit_target("c_order_student_replacement_application", item.id, item.application_no)
    set_audit_diff({"applicationNo": item.application_no, "status": target_status})
    item.updated_by = operator.id
    db.add(item)


def sync_student_replacement_application_to_hanlian_academy(
    db: Session,
    application_id: int,
    operator: UnifiedUser | None = None,
) -> None:
    """Push an applied student replacement application to Hanlian Academy."""
    item = (
        db.query(COrderStudentReplacementApplication)
        .filter(COrderStudentReplacementApplication.id == application_id, COrderStudentReplacementApplication.is_deleted.is_(False))
        .first()
    )
    if item is None or item.application_status != "APPLIED" or not item.target_order_id:
        return
    source_order = db.query(COrder).filter(COrder.id == item.source_order_id, COrder.is_deleted.is_(False)).first()
    target_order = db.query(COrder).filter(COrder.id == item.target_order_id, COrder.is_deleted.is_(False)).first()
    if source_order is None or target_order is None:
        return
    source_student = db.query(Student).filter(Student.id == item.source_student_id, Student.is_deleted.is_(False)).first() if item.source_student_id else None
    target_student = db.query(Student).filter(Student.id == item.target_student_id, Student.is_deleted.is_(False)).first() if item.target_student_id else None
    from app.services.hanlian_academy_sync import sync_student_replacement_to_hanlian_academy

    sync_student_replacement_to_hanlian_academy(db, source_order, source_student, target_order, target_student, operator)


def list_c_order_student_replacement_applications(db: Session, order_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """List student replacement applications related to one C-end order."""
    order = _get_c_order_or_404(db, order_id)
    _assert_c_order_access(db, current_user, order)
    rows = (
        db.query(COrderStudentReplacementApplication)
        .filter(
            or_(
                COrderStudentReplacementApplication.source_order_id == order.id,
                COrderStudentReplacementApplication.target_order_id == order.id,
            ),
            COrderStudentReplacementApplication.is_deleted.is_(False),
        )
        .order_by(COrderStudentReplacementApplication.created_at.desc(), COrderStudentReplacementApplication.id.desc())
        .all()
    )
    return {"orderId": order.id, "orderNo": order.order_no, "items": [serialize_student_replacement_application(row) for row in rows]}


def get_c_order_student_replacement_application_detail(db: Session, application_id: int, current_user: UnifiedUser) -> dict[str, Any]:
    """Return one C-order student replacement application detail with related orders."""
    item = (
        db.query(COrderStudentReplacementApplication)
        .filter(COrderStudentReplacementApplication.id == application_id, COrderStudentReplacementApplication.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("C-ORDER-STUDENT-REPLACEMENT-404", "未找到订单换人申请", 404)
    source_order = _get_c_order_or_404(db, item.source_order_id)
    _assert_c_order_access(db, current_user, source_order)
    target_order = None
    if item.target_order_id:
        target_order = _get_c_order_or_404(db, item.target_order_id)
        _assert_c_order_access(db, current_user, target_order)
    source_order_data = serialize_c_order(source_order)
    if not source_order_data.get("idCardNo") and item.source_student_id:
        source_student = (
            db.query(Student.id_card_no)
            .filter(Student.id == item.source_student_id, Student.is_deleted.is_(False))
            .first()
        )
        if source_student is not None:
            source_order_data["idCardNo"] = source_student.id_card_no
    return {
        "application": serialize_student_replacement_application(item),
        "sourceOrder": source_order_data,
        "targetOrder": serialize_c_order(target_order) if target_order else None,
    }


def serialize_student_replacement_application(item: COrderStudentReplacementApplication) -> dict[str, Any]:
    """Serialize one C-order student replacement application."""
    return {
        "id": item.id,
        "applicationNo": item.application_no,
        "sourceOrderId": item.source_order_id,
        "sourceOrderNo": item.source_order_no,
        "sourceStudentId": item.source_student_id,
        "sourceStudentName": item.source_student_name_snapshot,
        "sourcePhone": item.source_phone_snapshot,
        "targetOrderId": item.target_order_id,
        "targetStudentId": item.target_student_id,
        "targetStudentName": item.target_student_name,
        "targetPhone": item.target_phone,
        "targetIdCardNo": item.target_id_card_no,
        "targetGender": item.target_gender,
        "applicationStatus": item.application_status,
        "approvalInstanceId": item.approval_instance_id,
        "replacementReason": item.replacement_reason,
        "conflictReason": item.conflict_reason,
        "beforeSnapshot": item.before_snapshot,
        "afterSnapshot": item.after_snapshot,
        "appliedAt": item.applied_at,
        "approvedAt": item.approved_at,
        "rejectedAt": item.rejected_at,
        "canceledAt": item.canceled_at,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
    }
