import StageTag from "@/components/crm/StageTag";

type ApprovalStatusTagProps = {
  status: string;
};

const STATUS_LABELS: Record<string, string> = {
  DRAFT: "草稿",
  ACTIVE: "启用中",
  INACTIVE: "已停用",
  PUBLISHED: "已发布",
  DISABLED: "已禁用",
  RUNNING: "审批中",
  APPROVED: "已通过",
  REJECTED: "已驳回",
  CANCELED: "已撤回",
  TERMINATED: "已终止",
  SYNC_FAILED: "同步失败",
  PENDING: "待处理",
  TRANSFERRED: "已转交",
  SKIPPED: "已跳过",
  UNREAD: "未读",
  READ: "已读",
};

function getStatusTone(status: string) {
  if (["APPROVED", "ACTIVE", "PUBLISHED", "READ"].includes(status)) {
    return "success" as const;
  }
  if (["REJECTED", "CANCELED", "TERMINATED", "SYNC_FAILED"].includes(status)) {
    return "danger" as const;
  }
  if (["RUNNING", "PENDING", "DRAFT"].includes(status)) {
    return "warning" as const;
  }
  return "info" as const;
}

/**
 * Render one shared approval status tag.
 */
function ApprovalStatusTag({ status }: ApprovalStatusTagProps) {
  return (
    <StageTag
      label={STATUS_LABELS[status] || status}
      tone={getStatusTone(status)}
    />
  );
}

export default ApprovalStatusTag;
