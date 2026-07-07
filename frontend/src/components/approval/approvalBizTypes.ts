export const APPROVAL_BIZ_TYPE_LABELS: Record<string, string> = {
  crm_contract: "合同审批",
  crm_c_contract: "C端合同审批",
  finance_refund: "退费审批",
  finance_rebate: "返费审批",
  finance_supplier_expense: "供应商支出审批",
  finance_appraisal_fee: "鉴定费支出审批",
  finance_invoice: "开票审批",
  system_order_channel: "渠道审核",
  crm_c_order_low_price: "成交低价审批",
  crm_c_free_service: "免费服务审批",
  crm_c_service_first: "先服务后收费审批",
  crm_c_order_fund_ledger: "订单流水确认审批",
  crm_c_order_product_change: "产品变更审批",
  crm_c_order_student_replacement: "订单换人审批",
  education_student_basic_change: "学员基础信息变更审批",
  education_student_replacement: "学员换人审批",
  finance_expense: "费用审批",
};

export const APPROVAL_BIZ_TYPE_OPTIONS = Object.entries(
  APPROVAL_BIZ_TYPE_LABELS,
).map(([value, label]) => ({ value, label }));

/**
 * Return one readable label for an approval business type.
 */
export function getApprovalBizTypeLabel(bizType?: string | null) {
  return APPROVAL_BIZ_TYPE_LABELS[bizType || ""] || bizType || "-";
}
