import type { ApprovalInstanceItem } from "@/api/approval";
import { formatCurrency } from "@/components/crm/crmShared";
import { formatDateTime } from "@/utils/date";

type ApprovalSnapshotDisplayItem = {
  key: string;
  label: string;
  value: string;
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

const SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE: Record<string, Record<string, string>> = {
  crm_contract: CONTRACT_SNAPSHOT_FIELD_LABELS,
  crm_c_contract: C_CONTRACT_SNAPSHOT_FIELD_LABELS,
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
const CURRENCY_FIELD_KEYS = new Set(["amount", "standardAmount", "standard_amount"]);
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
};

function getSnapshotFieldLabel(bizType: string | undefined, fieldKey: string) {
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

function formatSnapshotValue(fieldKey: string, value: unknown): string {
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
  return Object.entries(snapshot)
    .map(([key, value]) => ({
      key,
      label: getSnapshotFieldLabel(instance?.bizType, key),
      value: formatSnapshotValue(key, value),
    }))
    .filter((item) => item.value !== "-");
}
