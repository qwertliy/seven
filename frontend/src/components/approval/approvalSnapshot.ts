import type { ApprovalInstanceItem } from "@/api/approval";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";

type ApprovalSnapshotDisplayItem = {
  key: string;
  label: string;
  value: string;
};

const QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE: Record<string, string[]> = {
  crm_contract: ["contractNo", "contractName", "enterpriseName", "amount", "signDate", "applicantName"],
  crm_c_contract: ["contractNo", "contractName", "orderNo", "customerName", "productName", "amount"],
  finance_refund: [
    "applicationNo",
    "orderNo",
    "studentName",
    "refundMethod",
    "refundAmount",
    "refundSourceType",
    "convertToRefundStudent",
  ],
};

const COMMON_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicantName: "提交人",
  applicant_name: "提交人",
  ownerName: "负责人",
  owner_name: "负责人",
  remark: "备注",
};

const CONTRACT_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  contractNo: "合同编号",
  contract_no: "合同编号",
  contractName: "合同名称",
  contract_name: "合同名称",
  contractType: "合同类型",
  contract_type: "合同类型",
  enterpriseName: "客户企业",
  enterprise_name: "客户企业",
  projectName: "关联合同项目",
  project_name: "关联合同项目",
  amount: "合同金额",
  currency: "币种",
  signMethod: "签约方式",
  sign_method: "签约方式",
  signDate: "签订日期",
  sign_date: "签订日期",
  startDate: "开始日期",
  start_date: "开始日期",
  endDate: "结束日期",
  end_date: "结束日期",
  ownerName: "负责人",
  owner_name: "负责人",
  attachmentCount: "附件数量",
  attachment_count: "附件数量",
};

const C_CONTRACT_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  contractNo: "合同编号",
  contract_no: "合同编号",
  contractName: "合同名称",
  contract_name: "合同名称",
  orderNo: "订单编号",
  order_no: "订单编号",
  customerName: "客户姓名",
  customer_name: "客户姓名",
  phone: "手机号",
  productName: "产品名称",
  product_name: "产品名称",
  amount: "合同金额",
  standardAmount: "标准金额",
  standard_amount: "标准金额",
  hasSpecialTerms: "是否有特殊条款",
  has_special_terms: "是否有特殊条款",
  specialTerms: "特殊条款",
  special_terms: "特殊条款",
  signMethod: "签约方式",
  sign_method: "签约方式",
};

const FINANCE_REFUND_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  applicationNo: "退费申请单号",
  application_no: "退费申请单号",
  orderNo: "订单编号",
  order_no: "订单编号",
  studentName: "学员姓名",
  student_name: "学员姓名",
  customerName: "客户姓名",
  customer_name: "客户姓名",
  phone: "手机号",
  productName: "报名项目",
  product_name: "报名项目",
  paidAmount: "已收金额",
  paid_amount: "已收金额",
  refundableAmount: "可退金额",
  refundable_amount: "可退金额",
  refundAmount: "退费金额",
  refund_amount: "退费金额",
  refundMethod: "退费方式",
  refund_method: "退费方式",
  refundSkuItems: "退费SKU",
  refund_sku_items: "退费SKU",
  refundReason: "退费原因",
  refund_reason: "退费原因",
  convertToRefundStudent: "转为退费学员",
  convert_to_refund_student: "转为退费学员",
  refundSourceType: "退费处理方式",
  refund_source_type: "退费处理方式",
  applicantName: "提交人",
  applicant_name: "提交人",
};

const SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE: Record<string, Record<string, string>> = {
  crm_contract: CONTRACT_SNAPSHOT_FIELD_LABELS,
  crm_c_contract: C_CONTRACT_SNAPSHOT_FIELD_LABELS,
  finance_refund: FINANCE_REFUND_SNAPSHOT_FIELD_LABELS,
};

const DATE_FIELD_KEYS = new Set([
  "signDate",
  "sign_date",
  "startDate",
  "start_date",
  "endDate",
  "end_date",
  "submittedAt",
  "submitted_at",
  "finishedAt",
  "finished_at",
]);
const CURRENCY_FIELD_KEYS = new Set([
  "amount",
  "standardAmount",
  "standard_amount",
  "paidAmount",
  "paid_amount",
  "refundableAmount",
  "refundable_amount",
  "refundAmount",
  "refund_amount",
]);
const COUNT_FIELD_KEYS = new Set(["attachmentCount", "attachment_count"]);
const FIELD_VALUE_LABELS: Record<string, Record<string, string>> = {
  signMethod: {
    E_SIGN: "电子签",
    PAPER: "纸质签署",
    OFFLINE: "线下签署",
    ONLINE: "线上签署",
  },
  sign_method: {
    E_SIGN: "电子签",
    PAPER: "纸质签署",
    OFFLINE: "线下签署",
    ONLINE: "线上签署",
  },
  refundMethod: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
  },
  refund_method: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
  },
  refundSourceType: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
  refund_source_type: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
};

function formatRefundSkuItem(value: Record<string, unknown>) {
  const name = value.displayName || value.skuName || value.skuCode || "SKU";
  const amount = typeof value.amount === "number" ? formatCurrency(value.amount) : value.amount;
  return amount ? `${name}（${amount}）` : String(name);
}

export function getApprovalSnapshotFieldLabel(
  bizType: string | undefined,
  fieldKey: string,
) {
  return (
    SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE[bizType || ""]?.[fieldKey] ||
    COMMON_SNAPSHOT_FIELD_LABELS[fieldKey] ||
    fieldKey
  );
}

function formatSnapshotPrimitive(fieldKey: string, value: string | number | boolean) {
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "number") {
    if (CURRENCY_FIELD_KEYS.has(fieldKey)) {
      return formatCurrency(value);
    }
    if (COUNT_FIELD_KEYS.has(fieldKey)) {
      return `${value}`;
    }
    return `${value}`;
  }
  if (DATE_FIELD_KEYS.has(fieldKey)) {
    return formatDateTime(value).replace(" 00:00", "");
  }
  if (typeof value === "string") {
    return FIELD_VALUE_LABELS[fieldKey]?.[value] || value || "-";
  }
  return value || "-";
}

export function formatApprovalSnapshotValue(fieldKey: string, value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  if (Array.isArray(value)) {
    const items = value
      .map((item) => {
        if (item === null || item === undefined || item === "") {
          return "";
        }
        if (typeof item === "string" || typeof item === "number" || typeof item === "boolean") {
          return formatSnapshotPrimitive(fieldKey, item);
        }
        if (fieldKey === "refundSkuItems" || fieldKey === "refund_sku_items") {
          return formatRefundSkuItem(item as Record<string, unknown>);
        }
        return JSON.stringify(item);
      })
      .filter(Boolean);
    return items.length > 0 ? items.join("、") : "-";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return formatSnapshotPrimitive(fieldKey, value);
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

/**
 * Build one localized snapshot display list for approval detail views.
 */
export function buildApprovalSnapshotDisplayItems(
  instance?: Pick<ApprovalInstanceItem, "bizType" | "snapshotJson"> | null,
): ApprovalSnapshotDisplayItem[] {
  const snapshot = instance?.snapshotJson || {};
  const preferredFieldKeys =
    QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE[instance?.bizType || ""] || [];
  const orderedEntries = preferredFieldKeys
    .map((key) => [key, snapshot[key]] as const)
    .filter(([, value]) => value !== undefined);
  const remainingEntries = Object.entries(snapshot).filter(
    ([key]) => !preferredFieldKeys.includes(key),
  );
  return [...orderedEntries, ...remainingEntries]
    .map(([key, value]) => ({
      key,
      label: getApprovalSnapshotFieldLabel(instance?.bizType, key),
      value: formatApprovalSnapshotValue(key, value),
    }))
    .filter((item) => item.value !== "-");
}

/**
 * Build one compact single-line snapshot summary string for list views.
 */
export function buildApprovalSnapshotInlineSummary(
  instance?: Pick<ApprovalInstanceItem, "bizType" | "snapshotJson"> | null,
  maxItems = 3,
) {
  const items = buildApprovalSnapshotDisplayItems(instance).slice(0, maxItems);
  if (!items.length) {
    return "-";
  }
  return items.map((item) => `${item.label}：${item.value}`).join("；");
}

/**
 * Return the preferred quick-view fields for one approval business type.
 */
export function getApprovalSnapshotQuickViewFieldKeys(bizType?: string) {
  return QUICK_VIEW_FIELD_KEYS_BY_BIZ_TYPE[bizType || ""] || [];
}

/**
 * Read one displayable snapshot field value from the approval payload.
 */
export function getApprovalSnapshotFieldValue(
  instance: Pick<ApprovalInstanceItem, "snapshotJson"> | null | undefined,
  fieldKey: string,
) {
  return formatApprovalSnapshotValue(fieldKey, instance?.snapshotJson?.[fieldKey]);
}
