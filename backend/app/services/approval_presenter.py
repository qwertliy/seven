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
    "orderNo": "订单编号",
    "order_no": "订单编号",
    "customerName": "客户姓名",
    "customer_name": "客户姓名",
    "phone": "手机号",
    "productName": "产品名称",
    "product_name": "产品名称",
    "amount": "合同金额",
    "standardAmount": "标准金额",
    "standard_amount": "标准金额",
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


def format_snapshot_value(value: Any) -> str:
    """Normalize one snapshot field value for display in cards and forms."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        if not value:
            return ""
        if all(isinstance(item, str) for item in value):
            return "、".join(item for item in value if item)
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
        value = format_snapshot_value(raw_value)
        if isinstance(raw_value, str):
            value = SNAPSHOT_VALUE_LABELS.get(str(key), {}).get(raw_value.strip(), value)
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
