from __future__ import annotations

import json
import re
from typing import Any


SNAPSHOT_FIELD_LABELS: dict[str, str] = {
    "contractNo": "合同编号",
    "contract_no": "合同编号",
    "contractName": "合同名称",
    "contract_name": "合同名称",
    "contractType": "合同类型",
    "contract_type": "合同类型",
    "enterpriseName": "客户企业",
    "enterprise_name": "客户企业",
    "projectName": "关联合同项目",
    "project_name": "关联合同项目",
    "applicationNo": "退费申请单号",
    "application_no": "退费申请单号",
    "orderNo": "订单编号",
    "order_no": "订单编号",
    "studentName": "学员姓名",
    "student_name": "学员姓名",
    "customerName": "客户姓名",
    "customer_name": "客户姓名",
    "phone": "手机号",
    "productName": "产品名称",
    "product_name": "产品名称",
    "amount": "合同金额",
    "standardAmount": "标准金额",
    "standard_amount": "标准金额",
    "paidAmount": "已收金额",
    "paid_amount": "已收金额",
    "refundableAmount": "可退金额",
    "refundable_amount": "可退金额",
    "refundAmount": "退费金额",
    "refund_amount": "退费金额",
    "refundMethod": "退费方式",
    "refund_method": "退费方式",
    "refundSkuItems": "退费SKU",
    "refund_sku_items": "退费SKU",
    "refundReason": "退费原因",
    "refund_reason": "退费原因",
    "convertToRefundStudent": "转为退费学员",
    "convert_to_refund_student": "转为退费学员",
    "refundSourceType": "退费处理方式",
    "refund_source_type": "退费处理方式",
    "currency": "币种",
    "hasSpecialTerms": "是否有特殊条款",
    "has_special_terms": "是否有特殊条款",
    "specialTerms": "特殊条款",
    "special_terms": "特殊条款",
    "signMethod": "签约方式",
    "sign_method": "签约方式",
    "signDate": "签订日期",
    "sign_date": "签订日期",
    "startDate": "开始日期",
    "start_date": "开始日期",
    "endDate": "结束日期",
    "end_date": "结束日期",
    "ownerName": "负责人",
    "owner_name": "负责人",
    "attachmentCount": "附件数量",
    "attachment_count": "附件数量",
    "remark": "备注",
    "applicantName": "提交人",
    "applicant_name": "提交人",
}

SNAPSHOT_VALUE_LABELS: dict[str, dict[str, str]] = {
    "signMethod": {
        "E_SIGN": "电子签",
        "PAPER": "纸质签署",
        "OFFLINE": "线下签署",
        "ONLINE": "线上签署",
    },
    "sign_method": {
        "E_SIGN": "电子签",
        "PAPER": "纸质签署",
        "OFFLINE": "线下签署",
        "ONLINE": "线上签署",
    },
    "refundMethod": {
        "FULL": "全额退费",
        "BY_SKU": "按SKU退费",
        "PARTIAL": "部分退费",
    },
    "refund_method": {
        "FULL": "全额退费",
        "BY_SKU": "按SKU退费",
        "PARTIAL": "部分退费",
    },
    "refundSourceType": {
        "NEW_SYSTEM_PAYMENT": "系统原路退费",
        "LEGACY_SYNC": "财务手动退费",
    },
    "refund_source_type": {
        "NEW_SYSTEM_PAYMENT": "系统原路退费",
        "LEGACY_SYNC": "财务手动退费",
    },
}

CURRENCY_FIELD_KEYS = {
    "amount",
    "standardAmount",
    "standard_amount",
    "paidAmount",
    "paid_amount",
    "refundableAmount",
    "refundable_amount",
    "refundAmount",
    "refund_amount",
}


def humanize_snapshot_key(key: Any) -> str:
    """Convert one snapshot field key into a readable label."""
    text = str(key or "").strip()
    if not text:
        return "-"
    if text in SNAPSHOT_FIELD_LABELS:
        return SNAPSHOT_FIELD_LABELS[text]
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text).replace("_", " ").strip()
    return normalized.title() if normalized else text


def _format_money(value: Any) -> str:
    """Format one approval snapshot money value."""
    try:
        return f"¥{float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value or "").strip()


def _format_refund_sku_item(value: dict[str, Any]) -> str:
    """Format one refund SKU snapshot item."""
    name = value.get("displayName") or value.get("skuName") or value.get("skuCode") or "SKU"
    amount = value.get("amount")
    return f"{name}（{_format_money(amount)}）" if amount not in {None, ""} else str(name)


def format_snapshot_value(key: Any, value: Any) -> str:
    """Normalize one snapshot field value for display in cards and forms."""
    field_key = str(key or "")
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        if field_key in CURRENCY_FIELD_KEYS:
            return _format_money(value)
        return str(value)
    if isinstance(value, str):
        text = value.strip()
        return SNAPSHOT_VALUE_LABELS.get(field_key, {}).get(text, text)
    if isinstance(value, list):
        if not value:
            return ""
        if all(isinstance(item, str) for item in value):
            return "、".join(item for item in value if item)
        if field_key in {"refundSkuItems", "refund_sku_items"}:
            return "、".join(
                _format_refund_sku_item(item)
                for item in value
                if isinstance(item, dict)
            )
        return f"{len(value)} 项"
    if isinstance(value, dict):
        if not value:
            return ""
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def build_snapshot_display_items(snapshot: dict[str, Any] | None) -> list[dict[str, str]]:
    """Build ordered display items from one approval snapshot payload."""
    items: list[dict[str, str]] = []
    for key, raw_value in (snapshot or {}).items():
        value = format_snapshot_value(key, raw_value)
        if not value:
            continue
        items.append(
            {
                "key": str(key),
                "label": humanize_snapshot_key(key),
                "value": value,
            }
        )
    return items
