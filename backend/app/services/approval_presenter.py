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
    "subjectType": "签约对象类型",
    "subject_type": "签约对象类型",
    "entityType": "签约实体类型",
    "entity_type": "签约实体类型",
    "entityName": "签约实体",
    "entity_name": "签约实体",
    "enterpriseName": "客户企业",
    "enterprise_name": "客户企业",
    "projectName": "关联合同项目",
    "project_name": "关联合同项目",
    "applicationNo": "退费申请单号",
    "application_no": "退费申请单号",
    "applicationType": "申请类型编码",
    "applicationTypeLabel": "申请类型",
    "sourceType": "来源类型",
    "sourceTypeLabel": "来源类型",
    "approvalType": "审批类型编码",
    "approvalTypeLabel": "审批类型",
    "orderCount": "订单数量",
    "orderIds": "订单ID",
    "orderNos": "订单编号",
    "totalAmount": "合计金额",
    "orderItems": "订单列表",
    "orderId": "订单ID",
    "orderNo": "订单编号",
    "order_no": "订单编号",
    "refundSubjectName": "退费主体",
    "refund_subject_name": "退费主体",
    "studentName": "学员姓名",
    "student_name": "学员姓名",
    "studentId": "学员ID",
    "studentNo": "学员编号",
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
    "applicationReason": "申请原因",
    "serviceFirstReason": "申请原因",
    "originalInvoiceNo": "原始发票号码",
    "original_invoice_no": "原始发票号码",
    "unableRecoverRebate": "是否无法追回返费",
    "unable_recover_rebate": "是否无法追回返费",
    "unableRecoverRebateFiles": "特殊说明文件",
    "unable_recover_rebate_files": "特殊说明文件",
    "refundRebateApplicationNo": "返费申请单号",
    "refund_rebate_application_no": "返费申请单号",
    "rebateApprovalStatus": "返费审批状态",
    "rebate_approval_status": "返费审批状态",
    "rebatePaymentStatus": "返费付款状态",
    "rebate_payment_status": "返费付款状态",
    "rebatePayeeName": "返费收款对象",
    "rebate_payee_name": "返费收款对象",
    "rebateRecoveryReceivableNo": "追回应收单号",
    "rebate_recovery_receivable_no": "追回应收单号",
    "rebateRecoveryReceivableAmount": "追回应收金额",
    "rebate_recovery_receivable_amount": "追回应收金额",
    "rebateRecoveryReceivableStatus": "追回应收状态",
    "rebate_recovery_receivable_status": "追回应收状态",
    "rebateApplicationNo": "返费申请单号",
    "rebate_application_no": "返费申请单号",
    "sourceNo": "来源单号",
    "source_no": "来源单号",
    "payeeName": "收款对象",
    "payee_name": "收款对象",
    "payeeType": "收款对象类型",
    "payee_type": "收款对象类型",
    "rebateType": "返费类型",
    "rebate_type": "返费类型",
    "rebateReason": "返费原因",
    "rebate_reason": "返费原因",
    "rebateAmount": "返费金额",
    "rebate_amount": "返费金额",
    "baseAmount": "返费基数",
    "base_amount": "返费基数",
    "rebateRate": "返费比例",
    "rebate_rate": "返费比例",
    "orderCount": "订单数量",
    "order_count": "订单数量",
    "periodMonth": "申请月份",
    "period_month": "申请月份",
    "rebateItems": "返费明细",
    "rebate_items": "返费明细",
    "supplierExpenseItems": "供应商支出明细",
    "supplier_expense_items": "供应商支出明细",
    "supplierGroups": "供应商收款账户",
    "supplier_groups": "供应商收款账户",
    "appraisalOrgName": "鉴定站名称",
    "appraisal_org_name": "鉴定站名称",
    "businessSubjectId": "支出主体ID",
    "business_subject_id": "支出主体ID",
    "businessSubjectName": "支出主体",
    "business_subject_name": "支出主体",
    "totalAmount": "鉴定费总额",
    "total_amount": "鉴定费总额",
    "itemCount": "学员人数",
    "item_count": "学员人数",
    "appraisalFeeItems": "鉴定费明细",
    "appraisal_fee_items": "鉴定费明细",
    "siteSummaries": "考试站点汇总",
    "site_summaries": "考试站点汇总",
    "examSite": "考试站点",
    "exam_site": "考试站点",
    "payoutRoundNo": "支出次数",
    "payout_round_no": "支出次数",
    "feeAmount": "鉴定费金额",
    "fee_amount": "鉴定费金额",
    "invoiceFiles": "发票",
    "invoice_files": "发票",
    "transferScreenshotFiles": "转账截图",
    "transfer_screenshot_files": "转账截图",
    "financeProcessedAt": "财务处理时间",
    "finance_processed_at": "财务处理时间",
    "financeProcessorName": "财务处理人",
    "finance_processor_name": "财务处理人",
    "financeRemark": "财务处理备注",
    "finance_remark": "财务处理备注",
    "convertToRefundStudent": "转为退费学员",
    "convert_to_refund_student": "转为退费学员",
    "refundSourceType": "退费处理方式",
    "refund_source_type": "退费处理方式",
    "refundBizType": "退费类型",
    "refund_biz_type": "退费类型",
    "supplierName": "供应商",
    "supplier_name": "供应商",
    "payeeAccount": "收款账户",
    "payee_account": "收款账户",
    "supplierGroups": "供应商收款账户",
    "supplier_groups": "供应商收款账户",
    "accountName": "户名",
    "account_name": "户名",
    "taxpayerNo": "纳税人识别号",
    "taxpayer_no": "纳税人识别号",
    "accountNo": "账户",
    "account_no": "账户",
    "bankName": "开户行",
    "bank_name": "开户行",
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
    "validity_years": "合同有效时间（年）",
    "ownerName": "负责人",
    "owner_name": "负责人",
    "attachmentCount": "附件数量",
    "attachment_count": "附件数量",
    "attachments": "合同文件",
    "products": "签约产品",
    "remark": "备注",
    "applicationReason": "申请原因",
    "application_reason": "申请原因",
    "changeReason": "申请原因",
    "changeSummary": "变更摘要",
    "diffItems": "变更明细",
    "beforeSnapshot": "变更前信息",
    "afterSnapshot": "变更后信息",
    "fieldName": "字段",
    "oldValue": "变更前",
    "newValue": "变更后",
    "sourceProductName": "原产品",
    "targetProductName": "目标产品",
    "sourceTotalAmount": "原费用合计",
    "targetTotalAmount": "目标费用合计",
    "dealPrice": "成交价格",
    "totalDiffAmount": "总差价",
    "extraPaymentBeforeDiscount": "优惠前需补款金额",
    "discountAmount": "优惠抵扣金额",
    "discountReason": "优惠抵扣原因",
    "extraPaymentAmount": "需补款金额",
    "actualRefundableAmount": "实际可退金额",
    "blockedRefundAmount": "不可退金额",
    "revenueDiffAmount": "计收入差额",
    "commissionDiffAmount": "计业绩差额",
    "performanceBaseAmount": "业绩基数",
    "specialApprovalRequired": "是否特殊审批",
    "riskMessages": "风险提示",
    "riskSnapshot": "风险快照",
    "internalReferrerName": "内部推荐员工",
    "sourceOwnerName": "原订单所属人",
    "targetOwnerName": "新订单所属人",
    "appliedModeLabel": "生效方式",
    "changeReason": "变更原因",
    "feeDiffItems": "费用差额明细",
    "serviceFirstReason": "申请原因",
    "service_first_reason": "申请原因",
    "serviceFirstAttachmentFiles": "申请附件",
    "service_first_attachment_files": "申请附件",
    "dealPayMethod": "支付方式",
    "deal_pay_method": "支付方式",
    "approvalBasePrice": "审批底价",
    "approval_base_price": "审批底价",
    "productBasePrice": "产品底价",
    "product_base_price": "产品底价",
    "productSalePrice": "产品原价",
    "product_sale_price": "产品原价",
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
    "contractPrice": "合同价",
    "channelBasePrice": "渠道底价",
    "channel_base_price": "渠道底价",
    "basePrice": "底价",
    "base_price": "底价",
    "rebateAmount": "返费金额",
    "requestNo": "开票审批单号",
    "applicationMode": "申请模式",
    "batchInvoiceMode": "批量开票模式",
    "sourceType": "来源类型",
    "invoiceSubjectName": "开票主体",
    "invoiceTitle": "发票抬头",
    "titleType": "抬头类型",
    "taxNo": "纳税人识别号",
    "personIdNo": "身份证号",
    "invoiceType": "发票类型",
    "invoiceTypeLabel": "发票类型",
    "receivedAmount": "已收金额",
    "issuedAmount": "已开票金额",
    "approvingAmount": "审批中占用金额",
    "availableAmount": "可开票金额",
    "requestedAmount": "本次申请金额",
    "remark": "发票备注",
    "advanceInvoice": "是否提前开票",
    "advanceAmount": "提前开票金额",
    "advanceReason": "提前开票原因",
    "invoiceItems": "开票明细",
    "itemType": "明细类型",
    "ledgerNo": "资金流水号",
    "contractNo": "合同编号",
    "autoSubmit": "提交方式",
    "auto_submit": "提交方式",
    "submitSource": "提交来源",
    "submit_source": "提交来源",
    "latestAction": "最近动作",
    "latest_action": "最近动作",
}

PRODUCT_CHANGE_PAYMENT_MARKER_KEYS = {
    "extraPaymentPaid",
    "extra_payment_paid",
    "extraFundLedgerId",
    "extra_fund_ledger_id",
    "extraPaymentOrderId",
    "extra_payment_order_id",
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
    "subjectType": {
        "ENTERPRISE": "企业",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
    },
    "subject_type": {
        "ENTERPRISE": "企业",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
    },
    "entityType": {
        "ENTERPRISE": "企业",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
    },
    "entity_type": {
        "ENTERPRISE": "企业",
        "SOCIAL_ORGANIZATION": "社会组织",
        "INDIVIDUAL": "个人",
    },
    "refundMethod": {
        "FULL": "全额退费",
        "BY_SKU": "按SKU退费",
        "PARTIAL": "部分退费",
        "LEGACY_MANUAL": "财务手动退费",
        "MANUAL": "手动退费",
    },
    "refund_method": {
        "FULL": "全额退费",
        "BY_SKU": "按SKU退费",
        "PARTIAL": "部分退费",
        "LEGACY_MANUAL": "财务手动退费",
        "MANUAL": "手动退费",
    },
    "unableRecoverRebate": {
        "true": "是",
        "false": "否",
    },
    "unable_recover_rebate": {
        "true": "是",
        "false": "否",
    },
    "rebateRate": {
        "0.1": "10%",
    },
    "rebate_rate": {
        "0.1": "10%",
    },
    "refundSourceType": {
        "NEW_SYSTEM_PAYMENT": "系统原路退费",
        "LEGACY_SYNC": "财务手动退费",
    },
    "refund_source_type": {
        "NEW_SYSTEM_PAYMENT": "系统原路退费",
        "LEGACY_SYNC": "财务手动退费",
    },
    "refundBizType": {
        "NORMAL": "订单退费",
        "C_ORDER": "订单退费",
        "B_CONTRACT": "B端合同退费",
        "PRODUCT_CHANGE": "变更产品退差额",
        "LOW_PRICE_REJECTED": "低价审批驳回退款",
        "SUPPLIER_REBATE": "供应商退款",
        "OTHER": "其他退费",
    },
    "refund_biz_type": {
        "NORMAL": "订单退费",
        "C_ORDER": "订单退费",
        "B_CONTRACT": "B端合同退费",
        "PRODUCT_CHANGE": "变更产品退差额",
        "LOW_PRICE_REJECTED": "低价审批驳回退款",
        "SUPPLIER_REBATE": "供应商退款",
        "OTHER": "其他退费",
    },
    "rebateApprovalStatus": {
        "PENDING_APPROVAL": "待审批",
        "APPROVING": "审批中",
        "APPROVED": "审批通过",
        "APPROVAL_REJECTED": "审批驳回",
        "CANCELLED": "已取消",
    },
    "rebatePaymentStatus": {
        "PENDING_PAYMENT": "待付款",
        "PAYING": "付款中",
        "PAID": "已付款",
        "PAY_FAILED": "付款失败",
        "CANCELLED": "已取消",
    },
    "rebateRecoveryReceivableStatus": {
        "PENDING": "待收",
        "PARTIAL_RECEIVED": "部分收款",
        "OVERDUE": "已逾期",
        "SETTLED": "已结清",
        "CLOSED": "已关闭",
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
        "SCAN_PAY": "扫码支付",
        "BANK_TRANSFER": "对公转账",
        "FREE_SERVICE": "免费服务",
    },
    "deal_pay_method": {
        "ONLINE": "在线支付",
        "SCAN_PAY": "扫码支付",
        "BANK_TRANSFER": "对公转账",
        "FREE_SERVICE": "免费服务",
    },
    "payeeType": {
        "CHANNEL": "渠道",
        "PERSONAL": "个人",
        "COMPANY": "企业",
    },
    "payee_type": {
        "CHANNEL": "渠道",
        "PERSONAL": "个人",
        "COMPANY": "企业",
    },
    "applicationMode": {"SINGLE": "单订单开票", "BATCH": "批量开票", "UNIFIED": "统一开票"},
    "batchInvoiceMode": {"INDEPENDENT": "独立开票", "UNIFIED": "统一开票"},
    "sourceType": {"C_ORDER": "成交订单", "C_ORDER_BATCH": "成交订单批量", "IMPORT_BATCH": "导入批量审批", "CONTRACT_UNIFIED": "合同统一开票", "CHANNEL_UNIFIED": "渠道统一开票"},
    "source_type": {"C_ORDER": "成交订单", "C_ORDER_BATCH": "成交订单批量", "IMPORT_BATCH": "导入批量审批", "CONTRACT_UNIFIED": "合同统一开票", "CHANNEL_UNIFIED": "渠道统一开票"},
    "titleType": {"PERSONAL": "个人", "ENTERPRISE": "企业"},
    "invoiceType": {"NORMAL": "普票", "SPECIAL": "专票"},
    "itemType": {"ORDER": "订单", "LEDGER_ALLOCATION": "流水分配", "CHANNEL_LEDGER": "渠道流水"},
    "autoSubmit": {"AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批", "AUTO": "自动提交", "MANUAL": "手动提交"},
    "auto_submit": {"AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批", "AUTO": "自动提交", "MANUAL": "手动提交"},
    "submitSource": {"AUTO": "自动提交", "MANUAL": "手动提交", "AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批"},
    "submit_source": {"AUTO": "自动提交", "MANUAL": "手动提交", "AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批"},
    "latestAction": {"AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批", "SUBMIT": "提交审批"},
    "latest_action": {"AUTO_SUBMIT": "自动提交审批", "auto_submit": "自动提交审批", "SUBMIT": "提交审批"},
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
    "contractPrice",
    "contract_price",
    "approvalBasePrice",
    "approval_base_price",
    "productBasePrice",
    "product_base_price",
    "productSalePrice",
    "product_sale_price",
    "channelBasePrice",
    "channel_base_price",
    "trainingFeeAmount",
    "training_fee_amount",
    "appraisalFeeAmount",
    "appraisal_fee_amount",
    "basePrice",
    "base_price",
    "rebateAmount",
    "rebate_amount",
    "totalAmount",
    "total_amount",
    "defaultPayableAmount",
    "default_payable_amount",
    "actualPayableAmount",
    "actual_payable_amount",
    "ledgerAmount",
    "ledger_amount",
    "ledgerUnsettledAmount",
    "ledger_unsettled_amount",
    "receivedAmount",
    "issuedAmount",
    "approvingAmount",
    "availableAmount",
    "requestedAmount",
    "advanceAmount",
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
    return f"{index + 1}. {name}{code}，产品价格：{product_price}，底价：{base_price}，返费金额：{rebate_amount}"


def _format_contract_product_item(value: dict[str, Any], index: int) -> str:
    """Format one contract product approval snapshot item."""
    name = value.get("productNameSnapshot") or value.get("productName") or "未命名产品"
    product_price = _format_money(value.get("productPrice")) if value.get("productPrice") not in {None, ""} else "-"
    contract_price = _format_money(value.get("contractPrice")) if value.get("contractPrice") not in {None, ""} else "-"
    channel_base_price = _format_money(value.get("channelBasePrice")) if value.get("channelBasePrice") not in {None, ""} else "-"
    return f"{index + 1}. {name}，产品价格：{product_price}，合同价：{contract_price}，渠道底价：{channel_base_price}"


def _format_file_asset_item(value: dict[str, Any], index: int) -> str:
    """Format one file asset approval snapshot item."""
    name = value.get("name") or value.get("key") or f"合同文件{index + 1}"
    visibility = value.get("visibility")
    visibility_text = "私有" if visibility == "PRIVATE" else "公开" if visibility == "PUBLIC" else ""
    return f"{index + 1}. {name}（{visibility_text}）" if visibility_text else f"{index + 1}. {name}"


def _format_rebate_item(value: dict[str, Any], index: int) -> str:
    """Format one rebate approval snapshot item."""
    order_no = value.get("orderNo") or value.get("order_no") or "订单"
    student_name = value.get("studentName") or value.get("student_name") or value.get("customerName") or value.get("customer_name") or "-"
    phone = value.get("phone") or "-"
    product_name = value.get("productName") or value.get("product_name") or "-"
    channel_name = value.get("channelName") or value.get("channel_name") or "-"
    order_amount = _format_money(value.get("orderAmount")) if value.get("orderAmount") not in {None, ""} else "-"
    base_amount = _format_money(value.get("baseAmount")) if value.get("baseAmount") not in {None, ""} else "-"
    rebate_amount = _format_money(value.get("rebateAmount")) if value.get("rebateAmount") not in {None, ""} else "-"
    transfer_files = value.get("transferScreenshotFiles") or value.get("transfer_screenshot_files") or []
    transfer_text = f"转账截图{len(transfer_files)}项" if isinstance(transfer_files, list) and transfer_files else "转账截图0项"
    return f"{index + 1}. {order_no}，{student_name} / {phone}，{product_name}，渠道：{channel_name}，订单金额：{order_amount}，基数：{base_amount}，返费金额：{rebate_amount}，{transfer_text}"


def _format_supplier_expense_item(value: dict[str, Any], index: int) -> str:
    """Format one supplier expense approval snapshot item."""
    order_no = value.get("orderNo") or value.get("order_no") or "订单"
    student_name = value.get("studentName") or value.get("student_name") or "-"
    gender = value.get("gender") or "-"
    id_card_no = value.get("idCardNo") or value.get("id_card_no") or "-"
    phone = value.get("phone") or "-"
    product_name = value.get("productName") or value.get("product_name") or "-"
    supplier_name = value.get("supplierName") or value.get("supplier_name") or "-"
    payee_account_text = value.get("payeeAccountText") or value.get("payee_account_text") or "-"
    default_amount = _format_money(value.get("defaultPayableAmount")) if value.get("defaultPayableAmount") not in {None, ""} else "-"
    actual_amount = _format_money(value.get("actualPayableAmount")) if value.get("actualPayableAmount") not in {None, ""} else "-"
    return f"{index + 1}. {order_no}，{student_name} / {gender} / {id_card_no} / {phone}，{product_name}，合作价格：{default_amount}，供应商：{supplier_name}，到账账户：{payee_account_text}，申请金额：{actual_amount}"


def _format_payee_account(value: dict[str, Any]) -> str:
    """Format one payee account snapshot."""
    account_name = value.get("accountName") or value.get("account_name") or "-"
    taxpayer_no = value.get("taxpayerNo") or value.get("taxpayer_no") or "-"
    account_no = value.get("accountNo") or value.get("account_no") or "-"
    bank_name = value.get("bankName") or value.get("bank_name") or "-"
    return f"户名：{account_name}，纳税人识别号：{taxpayer_no}，账户：{account_no}，开户行：{bank_name}"


def _format_supplier_account_group(value: dict[str, Any], index: int) -> str:
    """Format one supplier account group snapshot."""
    supplier_name = value.get("supplierName") or value.get("supplier_name") or "-"
    order_count = value.get("orderCount") or value.get("order_count") or 0
    total_amount_value = value.get("totalAmount")
    total_amount = _format_money(total_amount_value) if isinstance(total_amount_value, (int, float)) else (total_amount_value or "-")
    payee_account = value.get("payeeAccount") or value.get("payee_account")
    account_text = value.get("payeeAccountText") or value.get("payee_account_text")
    if not account_text and isinstance(payee_account, dict):
        account_text = _format_payee_account(payee_account)
    return f"{index + 1}. {supplier_name}，{order_count} 单，合计：{total_amount}，{account_text or '-'}"


def _format_appraisal_site_summary(value: dict[str, Any]) -> str:
    """Format one appraisal fee site summary."""
    exam_site = value.get("examSite") or value.get("exam_site") or "未填写考试站点"
    total_amount_value = value.get("totalAmount") if "totalAmount" in value else value.get("total_amount")
    total_amount = _format_money(total_amount_value) if isinstance(total_amount_value, (int, float)) else (total_amount_value or "-")
    item_count = value.get("itemCount") or value.get("item_count") or 0
    return f"{exam_site}：{total_amount} / {item_count}人"


def _format_appraisal_fee_item(value: dict[str, Any], index: int) -> str:
    """Format one appraisal fee approval snapshot item."""
    order_no = value.get("orderNo") or value.get("order_no") or "-"
    student_name = value.get("studentName") or value.get("student_name") or "-"
    id_card_no = value.get("idCardNo") or value.get("id_card_no") or "-"
    phone = value.get("phone") or "-"
    certificate_name = value.get("certificateName") or value.get("certificate_name") or "-"
    fee_amount_value = value.get("feeAmount") if "feeAmount" in value else value.get("fee_amount")
    fee_amount = _format_money(fee_amount_value) if isinstance(fee_amount_value, (int, float)) else (fee_amount_value or "-")
    payout_round_no = value.get("payoutRoundNo") or value.get("payout_round_no")
    exam_site = value.get("examSite") or value.get("exam_site") or "-"
    return f"{index + 1}. {order_no}，学员：{student_name} / {id_card_no} / {phone}，报考证书：{certificate_name}，鉴定费：{fee_amount}，支出次数：{f'第{payout_round_no}次' if payout_round_no else '-'}，鉴定站：{exam_site}"


def _format_invoice_item(value: dict[str, Any], index: int) -> str:
    """Format one invoice approval snapshot item."""
    order_no = value.get("orderNo") or value.get("order_no") or "-"
    ledger_no = value.get("ledgerNo") or value.get("ledger_no") or "-"
    student_name = value.get("studentName") or value.get("student_name") or "-"
    phone = value.get("phone") or "-"
    product_name = value.get("productName") or value.get("product_name") or "-"
    received_amount = _format_money(value.get("receivedAmount")) if value.get("receivedAmount") not in {None, ""} else "-"
    issued_amount = _format_money(value.get("issuedAmount")) if value.get("issuedAmount") not in {None, ""} else "-"
    approving_amount = _format_money(value.get("approvingAmount")) if value.get("approvingAmount") not in {None, ""} else "-"
    requested_amount = _format_money(value.get("requestedAmount")) if value.get("requestedAmount") not in {None, ""} else "-"
    remark = value.get("remark") or "-"
    return f"{index + 1}. 订单：{order_no}，流水：{ledger_no}，学员：{student_name} / {phone}，产品：{product_name}，已收：{received_amount}，已开：{issued_amount}，审批中：{approving_amount}，本次开票：{requested_amount}，发票备注：{remark}"


def _format_c_order_approval_item(value: dict[str, Any], index: int) -> str:
    """Format one C-end order approval snapshot item."""
    order_no = value.get("orderNo") or value.get("order_no") or "-"
    student_name = value.get("studentName") or value.get("student_name") or "-"
    product_name = value.get("productName") or value.get("product_name") or "-"
    training_fee = _format_money(value.get("trainingFeeAmount") or value.get("training_fee_amount") or 0)
    appraisal_fee = _format_money(value.get("appraisalFeeAmount") or value.get("appraisal_fee_amount") or 0)
    return f"{index + 1}. 订单：{order_no}，学员：{student_name}，项目：{product_name}，培训费：{training_fee}，鉴定费：{appraisal_fee}"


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
        if field_key == "products":
            return "；".join(
                _format_contract_product_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {
            "attachments",
            "attachmentFiles",
            "attachment_files",
            "serviceFirstAttachmentFiles",
            "service_first_attachment_files",
            "unableRecoverRebateFiles",
            "unable_recover_rebate_files",
        }:
            return "；".join(
                _format_file_asset_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"rebateItems", "rebate_items"}:
            return "；".join(
                _format_rebate_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"supplierExpenseItems", "supplier_expense_items"}:
            return "；".join(
                _format_supplier_expense_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"supplierGroups", "supplier_groups"}:
            return "；".join(
                _format_supplier_account_group(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"siteSummaries", "site_summaries"}:
            return "；".join(
                _format_appraisal_site_summary(item)
                for item in value
                if isinstance(item, dict)
            )
        if field_key in {"appraisalFeeItems", "appraisal_fee_items"}:
            return "；".join(
                _format_appraisal_fee_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"invoiceItems", "invoice_items"}:
            return "；".join(
                _format_invoice_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        if field_key in {"orderItems", "order_items"}:
            return "；".join(
                _format_c_order_approval_item(item, index)
                for index, item in enumerate(value)
                if isinstance(item, dict)
            )
        return f"{len(value)} 项"
    if isinstance(value, dict):
        if not value:
            return ""
        if field_key in {"payeeAccount", "payee_account"}:
            return _format_payee_account(value)
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def build_snapshot_display_items(snapshot: dict[str, Any] | None) -> list[dict[str, str]]:
    """Build ordered display items from one approval snapshot payload."""
    items: list[dict[str, str]] = []
    snapshot_payload = snapshot or {}
    product_change_extra_payment_paid = bool(
        snapshot_payload.get("extraPaymentPaid")
        or snapshot_payload.get("extra_payment_paid")
        or snapshot_payload.get("extraFundLedgerId")
        or snapshot_payload.get("extra_fund_ledger_id")
    )
    for key, raw_value in snapshot_payload.items():
        if key in PRODUCT_CHANGE_PAYMENT_MARKER_KEYS:
            continue
        value = format_snapshot_value(key, raw_value)
        if not value:
            continue
        label = humanize_snapshot_key(key)
        if product_change_extra_payment_paid and key in {"extraPaymentAmount", "extra_payment_amount"}:
            label = "已补款金额"
        items.append(
            {
                "key": str(key),
                "label": label,
                "value": value,
            }
        )
    return items
