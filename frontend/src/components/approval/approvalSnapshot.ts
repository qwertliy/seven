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
  remark: "备注",
};

const CONTRACT_SNAPSHOT_FIELD_LABELS: Record<string, string> = {
  contractNo: "合同编号",
  contractName: "合同名称",
  contractType: "合同类型",
  enterpriseName: "客户企业",
  projectName: "关联合同项目",
  amount: "合同金额",
  currency: "币种",
  signMethod: "签约方式",
  signDate: "签订日期",
  startDate: "开始日期",
  endDate: "结束日期",
  ownerName: "负责人",
  attachmentCount: "附件数量",
};

const SNAPSHOT_LABEL_MAP_BY_BIZ_TYPE: Record<string, Record<string, string>> = {
  crm_contract: CONTRACT_SNAPSHOT_FIELD_LABELS,
};

const DATE_FIELD_KEYS = new Set(["signDate", "startDate", "endDate", "submittedAt", "finishedAt"]);
const CURRENCY_FIELD_KEYS = new Set(["amount"]);
const COUNT_FIELD_KEYS = new Set(["attachmentCount"]);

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

