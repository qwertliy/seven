import type { ApprovalTimelineItem } from "@/api/approval";
import { formatDateTime } from "@/utils/date";

type ApprovalTimelineProps = {
  items: ApprovalTimelineItem[];
};

/**
 * Render one compact approval timeline.
 */
function ApprovalTimeline({ items }: ApprovalTimelineProps) {
  const actionLabelMap: Record<string, string> = {
    SUBMIT: "提交审批",
    AUTO_SUBMIT: "自动提交审批",
    APPROVE: "审批通过",
    REJECT: "审批驳回",
    TRANSFER: "审批转交",
    CANCEL: "撤回审批",
  };

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500">
        暂无审批轨迹
      </div>
    );
  }

  return (
    <div className="space-y-0">
      {items.map((item, index) => (
        <div key={item.id} className="relative flex gap-4 pb-5">
          <div className="flex w-6 flex-col items-center">
            <div className="mt-1 h-3 w-3 rounded-full bg-blue-500 ring-4 ring-blue-100" />
            {index < items.length - 1 ? (
              <div className="mt-2 w-px flex-1 bg-slate-200" />
            ) : null}
          </div>
          <div className="flex-1 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-sm font-semibold text-slate-900">
                {actionLabelMap[item.action] || item.action}
              </div>
              <div className="text-xs text-slate-500">
                {formatDateTime(item.createdAt)}
              </div>
            </div>
            <div className="mt-2 text-sm text-slate-600">
              操作人：{item.operatorName || "-"}
            </div>
            {item.comment ? (
              <div className="mt-2 rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-700">
                {item.comment}
              </div>
            ) : null}
          </div>
        </div>
      ))}
    </div>
  );
}

export default ApprovalTimeline;
