from __future__ import annotations

import json
import re
from typing import Any


SNAPSHOT_FIELD_LABELS: dict[str, str] = {
    "contractNo": "合同编号",
    "contractName": "合同名称",
    "contractType": "合同类型",
    "enterpriseName": "客户企业",
    "projectName": "关联合同项目",
    "amount": "合同金额",
    "currency": "币种",
    "signMethod": "签约方式",
    "signDate": "签订日期",
    "startDate": "开始日期",
    "endDate": "结束日期",
    "ownerName": "负责人",
    "attachmentCount": "附件数量",
    "remark": "备注",
    "applicantName": "提交人",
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
