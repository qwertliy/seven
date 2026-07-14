from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.booking import EducationSite
from app.models.business import FinanceFundLedger, Student, SystemInvoiceSubject, SystemOrderChannel
from app.models.product import CourseProduct, CourseProductFeeComponent
from app.models.auth import UnifiedUser
from app.schemas.crm import CConfirmDealRequest, CDealImportRequest, CDealImportRowPayload
from app.services.crm_c import (
    DEAL_PAY_METHODS,
    LOW_PRICE_PENDING_EFFECT_REASON,
    _as_float,
    _check_student_certificate_conflict,
    _deal_approval_base_price,
    _effective_product_base_price,
    _money,
    _normalize_id_card_no,
    _normalize_phone,
    _normalize_text,
    _order_channel_base_price,
    _student_region_value_from_label,
    confirm_c_deal,
)


C_DEAL_IMPORT_HEADERS = [
    "姓名",
    "手机号",
    "身份证号码",
    "性别",
    "学历",
    "地区",
    "是否在职",
    "成交站点",
    "成交渠道",
    "培训费",
    "鉴定费",
    "成交产品",
    "支付方式",
    "支付主体",
    "是否先服务后收费",
    "到账流水号",
    "备注",
]

C_DEAL_IMPORT_PAY_METHOD_LABELS = {
    "在线支付": "ONLINE",
    "线上支付": "ONLINE",
    "银联支付": "ONLINE",
    "扫码支付": "SCAN_PAY",
    "对公转账": "BANK_TRANSFER",
    "银行转账": "BANK_TRANSFER",
    "转账": "BANK_TRANSFER",
    "免费服务": "FREE_SERVICE",
}


def build_c_deal_import_template_workbook() -> bytes:
    """Build the Excel import template for C-end deal orders."""
    from io import BytesIO

    from openpyxl import Workbook

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "订单导入模板"
    worksheet.append(C_DEAL_IMPORT_HEADERS)
    worksheet.append(
        [
            "郭娟",
            "15823680776",
            "500230198802084386",
            "女",
            "大专",
            "区县",
            "是",
            "巴南",
            "重庆九龙坡区智鼎职业培训学校",
            1950,
            295,
            "消防设施操作员中级监控-基础班",
            "对公转账",
            "重庆市公共消防职业培训学校",
            "是",
            "",
            "A1SC002",
        ]
    )
    widths = [14, 18, 24, 10, 12, 12, 12, 18, 32, 12, 12, 36, 14, 34, 18, 22, 28]
    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[chr(64 + index)].width = width
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _sex_value_from_import(row: CDealImportRowPayload) -> str | None:
    """Resolve one imported sex label to the C-end deal sex code."""
    normalized = _normalize_text(row.sex_label)
    if normalized in {"男", "MALE", "1"}:
        return "1"
    if normalized in {"女", "FEMALE", "2"}:
        return "2"
    id_card_no = _normalize_text(row.id_card_no)
    if id_card_no and re.fullmatch(r"\d{17}[\dXx]", id_card_no):
        return "2" if int(id_card_no[16]) % 2 == 0 else "1"
    return None


def _single_match(rows: list[Any], field_label: str, value: str) -> tuple[Any | None, list[str]]:
    """Return a unique row match or one row-level error."""
    if not rows:
        return None, [f"{field_label}【{value}】不存在或不可用"]
    if len(rows) > 1:
        return None, [f"{field_label}【{value}】匹配到多个，请使用唯一名称"]
    return rows[0], []


def _resolve_import_existing_student(db: Session, phone: str | None, id_card_no: str | None) -> tuple[Student | None, list[str]]:
    """Resolve an existing student for import auto-binding by phone and identity hints."""
    phone_student = None
    id_card_student = None
    if phone:
        phone_student = db.query(Student).filter(Student.phone == phone, Student.is_deleted.is_(False)).first()
    if id_card_no:
        id_card_student = db.query(Student).filter(Student.id_card_no == id_card_no.upper(), Student.is_deleted.is_(False)).first()
    if phone_student and id_card_student and phone_student.id != id_card_student.id:
        return None, ["手机号和身份证号分别匹配到不同学员，请人工核对后再导入"]
    if phone_student is None and id_card_student is None:
        return None, []
    student = phone_student or id_card_student
    if phone_student is not None and id_card_no:
        existing_id_card_no = (_normalize_text(phone_student.id_card_no) or "").upper()
        if existing_id_card_no and existing_id_card_no != id_card_no.upper():
            return None, ["导入身份证号码与手机号匹配的已有学员不一致，请人工核对后再导入"]
    if phone_student is None and id_card_student is not None and phone:
        existing_phone = _normalize_phone(id_card_student.phone)
        if existing_phone and existing_phone != phone:
            return None, ["导入手机号与身份证号匹配的已有学员不一致，请人工核对后再导入"]
    if student is not None and not _normalize_text(student.id_card_no):
        return None, ["手机号已匹配到已有学员，但该学员缺少身份证号，请先完善学员资料后再导入"]
    return student, []


def _resolve_c_deal_import_row(db: Session, row: CDealImportRowPayload) -> tuple[CConfirmDealRequest | None, list[str]]:
    """Resolve one import row into the existing confirm-deal payload."""
    errors: list[str] = []
    customer_name = _normalize_text(row.customer_name)
    phone = _normalize_phone(row.phone)
    id_card_no = _normalize_text(row.id_card_no)
    region_value = _student_region_value_from_label(row.student_region_type_label)
    site_name = _normalize_text(row.site_name)
    product_name = _normalize_text(row.product_name)
    pay_method_label = _normalize_text(row.deal_pay_method_label)
    deal_pay_method = C_DEAL_IMPORT_PAY_METHOD_LABELS.get(pay_method_label or "", (pay_method_label or "").upper())
    business_subject_name = _normalize_text(row.business_subject_name)
    fund_ledger_no = _normalize_text(row.fund_ledger_no)
    remark = _normalize_text(row.remark)
    training_fee_amount = _money(row.training_fee_amount)
    appraisal_fee_amount = _money(row.appraisal_fee_amount)

    if not customer_name:
        errors.append("姓名不能为空")
    if not phone or not re.fullmatch(r"1\d{10}", phone):
        errors.append("手机号格式不正确")
    normalized_id_card = None
    if not id_card_no:
        errors.append("身份证号码不能为空")
    else:
        try:
            normalized_id_card = _normalize_id_card_no(id_card_no)
        except AppError as exc:
            errors.append(exc.message)
    sex = _sex_value_from_import(row)
    if not sex:
        errors.append("性别不能为空或不合法")
    if not region_value:
        errors.append("地区不合法，请填写主城、区县或省外")
    if row.is_employed is None:
        errors.append("是否在职不能为空")
    if not site_name:
        errors.append("成交站点不能为空")
    if not product_name:
        errors.append("成交产品不能为空")
    if deal_pay_method not in DEAL_PAY_METHODS:
        errors.append("支付方式不合法，请填写在线支付、扫码支付、对公转账或免费服务")
    if not remark:
        errors.append("备注不能为空")
    if deal_pay_method != "FREE_SERVICE" and training_fee_amount + appraisal_fee_amount <= 0:
        errors.append("培训费和鉴定费合计必须大于0")
    if deal_pay_method in {"ONLINE", "SCAN_PAY", "BANK_TRANSFER"} and not business_subject_name:
        errors.append("支付主体不能为空")
    if deal_pay_method in {"SCAN_PAY", "BANK_TRANSFER"} and not row.service_first and not fund_ledger_no:
        errors.append("扫码支付或对公转账且非先服务后收费时，到账流水号不能为空")

    site = None
    if site_name:
        site_rows = (
            db.query(EducationSite)
            .filter(EducationSite.site_name == site_name, EducationSite.is_deleted.is_(False), EducationSite.status == "ACTIVE")
            .all()
        )
        site, site_errors = _single_match(site_rows, "成交站点", site_name)
        errors.extend(site_errors)

    product = None
    if product_name:
        product_rows = (
            db.query(CourseProduct)
            .filter(CourseProduct.product_name == product_name, CourseProduct.is_deleted.is_(False), CourseProduct.status == "ON_SHELF")
            .all()
        )
        product, product_errors = _single_match(product_rows, "成交产品", product_name)
        errors.extend(product_errors)

    channel = None
    channel_name = _normalize_text(row.channel_name)
    if channel_name:
        channel_rows = (
            db.query(SystemOrderChannel)
            .filter(
                SystemOrderChannel.channel_name == channel_name,
                SystemOrderChannel.is_deleted.is_(False),
                SystemOrderChannel.status == "ACTIVE",
                SystemOrderChannel.approval_status == "APPROVED",
            )
            .all()
        )
        channel, channel_errors = _single_match(channel_rows, "成交渠道", channel_name)
        errors.extend(channel_errors)

    business_subject = None
    if business_subject_name:
        subject_rows = (
            db.query(SystemInvoiceSubject)
            .filter(
                SystemInvoiceSubject.subject_name == business_subject_name,
                SystemInvoiceSubject.is_deleted.is_(False),
                SystemInvoiceSubject.status == "ACTIVE",
            )
            .all()
        )
        business_subject, subject_errors = _single_match(subject_rows, "支付主体", business_subject_name)
        errors.extend(subject_errors)

    ledger = None
    if fund_ledger_no:
        ledger_rows = (
            db.query(FinanceFundLedger)
            .filter(
                FinanceFundLedger.ledger_no == fund_ledger_no,
                FinanceFundLedger.is_deleted.is_(False),
                FinanceFundLedger.direction == "INCOME",
                FinanceFundLedger.confirm_status == "CONFIRMED",
            )
            .all()
        )
        ledger, ledger_errors = _single_match(ledger_rows, "到账流水号", fund_ledger_no)
        errors.extend(ledger_errors)
        if ledger is not None and channel is not None and ledger.channel_id is not None and ledger.channel_id != channel.id:
            errors.append("到账流水所属渠道与成交渠道不一致")

    selected_fee_component_ids: list[int] | None = None
    if product is not None and deal_pay_method != "FREE_SERVICE":
        components = (
            db.query(CourseProductFeeComponent)
            .filter(
                CourseProductFeeComponent.product_id == product.id,
                CourseProductFeeComponent.status == "ACTIVE",
                CourseProductFeeComponent.is_deleted.is_(False),
            )
            .all()
        )
        optional_components = [item for item in components if item.component_type != "COURSE_FEE"]
        configured_optional_amount = sum(_money(item.amount) for item in optional_components)
        if optional_components:
            if round(configured_optional_amount, 2) != round(appraisal_fee_amount, 2):
                errors.append(f"鉴定费需与产品费用配置一致，当前产品配置为{configured_optional_amount:.2f}")
            selected_fee_component_ids = [item.id for item in optional_components]
        elif appraisal_fee_amount > 0:
            errors.append("当前产品未配置鉴定费等其他费用，不能填写鉴定费")

    amount = training_fee_amount + appraisal_fee_amount
    if ledger is not None and amount > 0 and _money(ledger.unsettled_amount) < amount:
        errors.append("到账流水剩余可匹配金额不足")
    resolved_training_fee_amount = None if deal_pay_method == "FREE_SERVICE" and training_fee_amount <= 0 else training_fee_amount
    if product is not None and phone and normalized_id_card:
        try:
            _check_student_certificate_conflict(db, phone, product.certificate_id, product.product_type)
        except AppError as exc:
            errors.append(exc.message)
    existing_student, student_match_errors = _resolve_import_existing_student(db, phone, normalized_id_card)
    errors.extend(student_match_errors)

    if errors:
        return None, errors
    return (
        CConfirmDealRequest(
            sourceType="manual",
            sourceId=None,
            studentDealMode="EXISTING" if existing_student is not None else "NEW",
            studentId=existing_student.id if existing_student is not None else None,
            customerName=customer_name,
            phone=phone,
            idCardNo=normalized_id_card,
            sex=sex,
            education=_normalize_text(row.education),
            studentRegionType=region_value,
            isEmployed=bool(row.is_employed),
            siteId=site.id if site else None,
            productId=product.id if product else None,
            channelId=channel.id if channel else None,
            dealPayMethod=deal_pay_method,
            businessSubjectId=business_subject.id if business_subject else None,
            fundLedgerId=ledger.id if ledger else None,
            serviceFirst=bool(row.service_first),
            serviceFirstReason=remark if row.service_first else None,
            skipFundLedgerLink=False,
            selectedFeeComponentIds=selected_fee_component_ids,
            trainingFeeAmount=resolved_training_fee_amount,
            amount=amount,
            remark=remark,
        ),
        [],
    )


def _validate_c_deal_import_rows(db: Session, rows: list[CDealImportRowPayload]) -> tuple[list[dict[str, Any]], dict[int, CConfirmDealRequest]]:
    """Validate imported C-end deal rows and return row results plus resolved payloads."""
    results: list[dict[str, Any]] = []
    payload_map: dict[int, CConfirmDealRequest] = {}
    seen_phone_product: set[tuple[str, str]] = set()
    seen_id_card_product: set[tuple[str, str]] = set()
    seen_phone_certificate: set[tuple[str, int]] = set()
    seen_id_card_certificate: set[tuple[str, int]] = set()
    for row in rows:
        payload, errors = _resolve_c_deal_import_row(db, row)
        product_key = _normalize_text(row.product_name) or ""
        phone_key = _normalize_phone(row.phone) or ""
        id_card_key = (_normalize_text(row.id_card_no) or "").upper()
        certificate_id = None
        if payload is not None:
            certificate_id = (
                db.query(CourseProduct.certificate_id)
                .filter(CourseProduct.id == payload.product_id, CourseProduct.is_deleted.is_(False))
                .scalar()
            )
        if phone_key and product_key:
            key = (phone_key, product_key)
            if key in seen_phone_product:
                errors.append("Excel中存在相同手机号和成交产品的重复行")
            seen_phone_product.add(key)
        if id_card_key and product_key:
            key = (id_card_key, product_key)
            if key in seen_id_card_product:
                errors.append("Excel中存在相同身份证号和成交产品的重复行")
            seen_id_card_product.add(key)
        if phone_key and certificate_id:
            key = (phone_key, int(certificate_id))
            if key in seen_phone_certificate:
                errors.append("Excel中存在相同手机号和证书的重复成交行")
            seen_phone_certificate.add(key)
        if id_card_key and certificate_id:
            key = (id_card_key, int(certificate_id))
            if key in seen_id_card_certificate:
                errors.append("Excel中存在相同身份证号和证书的重复成交行")
            seen_id_card_certificate.add(key)
        if errors:
            results.append({"rowNo": row.row_no, "status": "FAILED", "errors": errors})
            continue
        if payload is not None:
            payload_map[row.row_no] = payload
        results.append({"rowNo": row.row_no, "status": "PENDING", "errors": []})
    return results, payload_map


def import_c_deals(db: Session, payload: CDealImportRequest, current_user: UnifiedUser) -> dict[str, Any]:
    """Import C-end deal orders from frontend-parsed Excel rows."""
    normalized_rows = [row for row in payload.rows if row is not None]
    if not normalized_rows:
        raise AppError("CRM-C-DEAL-IMPORT-EMPTY", "导入数据为空，请至少填写一行成交订单", 400)
    results, payload_map = _validate_c_deal_import_rows(db, normalized_rows)
    failed_count = sum(1 for row in results if row["status"] == "FAILED")
    if failed_count:
        set_audit_target("crm_c_deal_import", "preview", "成交订单导入校验")
        set_audit_content(f"导入成交订单校验失败，共{len(results)}行，失败{failed_count}行")
        set_audit_diff({"total": len(results), "failedCount": failed_count, "items": results[:100]})
        return {"total": len(results), "successCount": 0, "failedCount": failed_count, "importedOrderIds": [], "rows": results}

    imported_order_ids: list[int] = []
    imported_order_nos: list[str] = []
    final_rows: list[dict[str, Any]] = []
    approval_order_ids: dict[str, list[int]] = {
        "crm_c_order_low_price": [],
        "crm_c_free_service": [],
        "crm_c_service_first": [],
    }
    approval_base_price_map: dict[int, float | None] = {}
    product_base_price_map: dict[int, float | None] = {}
    product_sale_price_map: dict[int, float | None] = {}
    channel_base_price_map: dict[int, float | None] = {}
    channel_type_map: dict[int, str | None] = {}
    deal_success_order_ids: list[int] = []
    for row in normalized_rows:
        row_payload = payload_map.get(row.row_no)
        if row_payload is None:
            final_rows.append({"rowNo": row.row_no, "status": "FAILED", "errors": ["导入行解析失败"]})
            continue
        try:
            result = confirm_c_deal(
                db,
                row_payload,
                current_user,
                auto_submit_order_approval=False,
                send_deal_success_notification=False,
            )
        except AppError as exc:
            db.rollback()
            final_rows.append({"rowNo": row.row_no, "status": "FAILED", "errors": [exc.message]})
            continue
        except Exception:
            db.rollback()
            final_rows.append({"rowNo": row.row_no, "status": "FAILED", "errors": ["导入失败，请检查数据后重试"]})
            continue
        order = result.get("order") or {}
        order_id = order.get("id")
        order_no = order.get("orderNo")
        if order_id:
            imported_order_ids.append(int(order_id))
        if order_no:
            imported_order_nos.append(str(order_no))
        if order_id:
            normalized_order_id = int(order_id)
            order_effect_status = order.get("orderEffectStatus")
            order_effect_reason = order.get("orderEffectReason")
            if order_effect_status == "PENDING_APPROVAL" and order_effect_reason == LOW_PRICE_PENDING_EFFECT_REASON:
                approval_order_ids["crm_c_order_low_price"].append(normalized_order_id)
                product = (
                    db.query(CourseProduct)
                    .filter(CourseProduct.id == row_payload.product_id, CourseProduct.is_deleted.is_(False))
                    .first()
                )
                channel = (
                    db.query(SystemOrderChannel)
                    .filter(SystemOrderChannel.id == row_payload.channel_id, SystemOrderChannel.is_deleted.is_(False))
                    .first()
                    if row_payload.channel_id
                    else None
                )
                if product is not None:
                    approval_base_price_map[normalized_order_id] = _deal_approval_base_price(db, product, row_payload.channel_id)
                    product_base_price_map[normalized_order_id] = _effective_product_base_price(product)
                    product_sale_price_map[normalized_order_id] = _as_float(product.sale_price)
                    channel_base_price_map[normalized_order_id] = (
                        _order_channel_base_price(db, product.id, row_payload.channel_id) if row_payload.channel_id else None
                    )
                    channel_type_map[normalized_order_id] = channel.channel_type if channel else None
            if row_payload.deal_pay_method == "FREE_SERVICE":
                approval_order_ids["crm_c_free_service"].append(normalized_order_id)
            if row_payload.service_first:
                approval_order_ids["crm_c_service_first"].append(normalized_order_id)
            if (
                order.get("paymentStatus") == "PAID"
                and (row_payload.deal_pay_method == "BANK_TRANSFER" or row_payload.fund_ledger_id is not None)
                and row_payload.service_first is not True
            ):
                deal_success_order_ids.append(normalized_order_id)
        final_rows.append({"rowNo": row.row_no, "status": "SUCCESS", "orderId": order_id, "orderNo": order_no, "errors": []})

    approval_instance_ids: list[int] = []
    from app.services.approval_engine import submit_c_order_import_batch_for_approval

    for biz_type, order_ids in approval_order_ids.items():
        if not order_ids:
            continue
        instance = submit_c_order_import_batch_for_approval(
            db,
            biz_type=biz_type,
            order_ids=order_ids,
            operator=current_user,
            submit_source="AUTO",
            comment="导入成交订单后自动提交批量审批",
            trigger_type="ON_IMPORT",
            approval_base_price_map=approval_base_price_map if biz_type == "crm_c_order_low_price" else None,
            product_base_price_map=product_base_price_map if biz_type == "crm_c_order_low_price" else None,
            product_sale_price_map=product_sale_price_map if biz_type == "crm_c_order_low_price" else None,
            channel_base_price_map=channel_base_price_map if biz_type == "crm_c_order_low_price" else None,
            channel_type_map=channel_type_map if biz_type == "crm_c_order_low_price" else None,
        )
        approval_instance_ids.append(instance.id)

    if deal_success_order_ids:
        from app.models.business import COrder
        from app.services.feishu_deal_success import TRIGGER_IMPORT_BATCH_PAID, notify_c_order_import_batch_deal_success

        deal_success_orders = (
            db.query(COrder)
            .filter(COrder.id.in_(deal_success_order_ids), COrder.is_deleted.is_(False))
            .order_by(COrder.id.asc())
            .all()
        )
        try:
            notify_c_order_import_batch_deal_success(
                db,
                deal_success_orders,
                trigger_scene=TRIGGER_IMPORT_BATCH_PAID,
                operator=current_user,
            )
            db.commit()
        except Exception:
            db.rollback()

    success_count = sum(1 for row in final_rows if row["status"] == "SUCCESS")
    failed_count = len(final_rows) - success_count
    set_audit_target("crm_c_deal_import", "batch", "成交订单导入")
    set_audit_content(f"导入成交订单，共{len(final_rows)}行，成功{success_count}行，失败{failed_count}行")
    set_audit_diff(
        {
            "total": len(final_rows),
            "successCount": success_count,
            "failedCount": failed_count,
            "orderNos": imported_order_nos[:50],
            "approvalInstanceIds": approval_instance_ids,
            "items": final_rows[:100],
        }
    )
    return {
        "total": len(final_rows),
        "successCount": success_count,
        "failedCount": failed_count,
        "importedOrderIds": imported_order_ids,
        "approvalInstanceIds": approval_instance_ids,
        "rows": final_rows,
    }
