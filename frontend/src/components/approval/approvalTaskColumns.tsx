import type { TableColumnsType } from "antd";
import type { ApprovalTaskItem } from "@/api/approval";
import {
  getApprovalSnapshotFieldLabel,
  getApprovalSnapshotFieldValue,
  getApprovalSnapshotQuickViewFieldKeys,
} from "@/components/approval/approvalSnapshot";

/**
 * Build approval task field columns for one business type.
 */
export function buildApprovalTaskFieldColumns(
  bizType?: string,
): TableColumnsType<ApprovalTaskItem> {
  const fieldKeys = getApprovalSnapshotQuickViewFieldKeys(bizType);
  return fieldKeys.map((fieldKey) => ({
    title: getApprovalSnapshotFieldLabel(bizType, fieldKey),
    key: fieldKey,
    width: 180,
    render: (_, record) => {
      const value = getApprovalSnapshotFieldValue(record.instance, fieldKey);
      return (
        <span className="block max-w-[180px] truncate" title={value}>
          {value}
        </span>
      );
    },
  }));
}
