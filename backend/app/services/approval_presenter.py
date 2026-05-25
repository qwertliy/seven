from __future__ import annotations

import json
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
    "idCardNo": "身份证号",
    "id_card_no": "身份证号",
    "sex": "性别",
    "studentRegionType": "所在地区",
    "student_region_type": "所在地区",
    "isEmployed": "是否在职",
    "is_employed": "是否在职",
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
    "supplierName": "供应商",
    "supplier_name": "供应商",
    "supplierProductName": "供应产品",
    "supplier_product_name": "供应产品",
    "supplierReceivableType": "供应商应收类型",
    "supplier_receivable_type": "供应商应收类型",
    "supplierReceivableAmount": "供应商应收金额",
    "supplier_receivable_amount": "供应商应收金额",
    "supplierReceivableStatus": "供应商应收状态",
    "supplier_receivable_status": "供应商应收状态",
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
    "applicationReason": "申请原因",
    "application_reason": "申请原因",
    "serviceFirstReason": "申请原因",
    "service_first_reason": "申请原因",
    "dealPayMethod": "支付方式",
    "deal_pay_method": "支付方式",
    "applicantName": "提交人",
    "applicant_name": "提交人",
    "requestNo": "申请单号",
    "request_no": "申请单号",
    "requestType": "申请类型编码",
    "request_type": "申请类型编码",
    "requestTypeLabel": "申请类型",
    "request_type_label": "申请类型",
    "channelCode": "渠道编码",
    "channel_code": "渠道编码",
    "channelName": "渠道名称",
    "channel_name": "渠道名称",
    "channelType": "渠道类型编码",
    "channel_type": "渠道类型编码",
    "channelTypeLabel": "渠道类型",
    "channel_type_label": "渠道类型",
    "channelStatus": "渠道状态编码",
    "channel_status": "渠道状态编码",
    "channelStatusLabel": "渠道状态",
    "channel_status_label": "渠道状态",
    "ledgerNo": "流水号",
    "ledger_no": "流水号",
    "ledgerAmount": "流水金额",
    "ledger_amount": "流水金额",
    "ledgerUnsettledAmount": "流水剩余金额",
    "ledger_unsettled_amount": "流水剩余金额",
    "ledgerCounterpartyName": "流水交易对方",
    "ledger_counterparty_name": "流水交易对方",
    "ledgerAccountName": "流水到账账户",
    "ledger_account_name": "流水到账账户",
    "ledgerAccountNoMasked": "流水到账账号",
    "ledger_account_no_masked": "流水到账账号",
    "ledgerTransactionNo": "银行交易流水号",
    "ledger_transaction_no": "银行交易流水号",
    "receiptAccountName": "订单到账账户",
    "receipt_account_name": "订单到账账户",
    "priceCount": "底价数量",
    "price_count": "底价数量",
    "productPrices": "底价明细",
    "product_prices": "底价明细",
    "productId": "产品ID",
    "productCode": "产品编码",
    "productName": "产品名称",
    "productNameSnapshot": "产品名称",
    "productPrice": "产品价格",
    "basePrice": "底价",
    "rebateAmount": "反费金额",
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
    "requestType": {
        "CREATE_CHANNEL": "新增渠道",
        "ADD_PRICES": "新增底价",
        "UPDATE_PRICES": "底价变更",
    },
    "request_type": {
        "CREATE_CHANNEL": "新增渠道",
        "ADD_PRICES": "新增底价",
        "UPDATE_PRICES": "底价变更",
    },
    "channelType": {
        "PRIVATE_ENTERPRISE": "私企",
        "STATE_OWNED_ENTERPRISE": "国企",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
        "B_CONTRACT": "B端合同",
        "SPECIAL": "特殊渠道",
    },
    "channel_type": {
        "PRIVATE_ENTERPRISE": "私企",
        "STATE_OWNED_ENTERPRISE": "国企",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
        "B_CONTRACT": "B端合同",
        "SPECIAL": "特殊渠道",
    },
    "channelStatus": {
        "ACTIVE": "启用",
        "DISABLED": "停用",
    },
    "channel_status": {
        "ACTIVE": "启用",
        "DISABLED": "停用",
    },
    "dealPayMethod": {
        "ONLINE": "在线支付",
        "BANK_TRANSFER": "对公转账",
        "FREE_SERVICE": "免费服务",
    },
    "deal_pay_method": {
        "ONLINE": "在线支付",
        "BANK_TRANSFER": "对公转账",
        "FREE_SERVICE": "免费服务",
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
    "supplierReceivableAmount",
    "supplier_receivable_amount",
    "productPrice",
    "product_price",
    "basePrice",
    "base_price",
    "rebateAmount",
    "rebate_amount",
    "ledgerAmount",
    "ledger_amount",
    "ledgerUnsettledAmount",
    "ledger_unsettled_amount",
}


def humanize_snapshot_key(key: Any) -> str:
    """Convert one snapshot field key into a readable label."""
    text = str(key or "").strip()
    if not text:
        return "-"
    if text in SNAPSHOT_FIELD_LABELS:
        return SNAPSHOT_FIELD_LABELS[text]
    return "未配置字段"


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


def _format_product_price_item(value: dict[str, Any], index: int) -> str:
    """Format one channel product price approval snapshot item."""
    name = value.get("productName") or value.get("productNameSnapshot") or "未命名产品"
    code = f"（{value.get('productCode')}）" if value.get("productCode") else ""
    product_price = _format_money(value.get("productPrice")) if value.get("productPrice") not in {None, ""} else "-"
    base_price = _format_money(value.get("basePrice")) if value.get("basePrice") not in {None, ""} else "-"
    rebate_amount = _format_money(value.get("rebateAmount")) if value.get("rebateAmount") not in {None, ""} else "-"
    return f"{index + 1}. {name}{code}，产品价格：{product_price}，底价：{base_price}，反费金额：{rebate_amount}"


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
        if field_key in {"productPrices", "product_prices"}:
            return "；".join(
                _format_product_price_item(item, index)
                for index, item in enumerate(value)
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
