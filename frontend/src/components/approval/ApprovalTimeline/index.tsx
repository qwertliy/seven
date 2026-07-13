import type { ApprovalTimelineItem } from "@/api/approval";
import { formatDateTime } from "@/utils/date";

type ApprovalTimelineProps = {
  items: ApprovalTimelineItem[];
};

const actionLabelMap: Record<string, string> = {
  SUBMIT: "提交审批",
  AUTO_SUBMIT: "自动提交审批",
  AUTO_APPROVE: "自动通过",
  APPROVE: "审批通过",
  REJECT: "审批驳回",
  TRANSFER: "审批转交",
  CANCEL: "撤回审批",
};

/**
 * Render one compact approval timeline with a continuous connector.
 */
function ApprovalTimeline({ items }: ApprovalTimelineProps) {
  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500">
        暂无审批轨迹
      </div>
    );
  }

  return (
    <div className="space-y-0">
      {items.map((item, index) => {
        const isLast = index === items.length - 1;
        return (
          <div key={item.id} className="relative flex gap-3 pb-4 last:pb-0">
            <div className="relative flex w-6 shrink-0 justify-center">
              {!isLast ? (
                <div className="absolute top-3 bottom-[-16px] left-1/2 w-px -translate-x-1/2 bg-slate-200" />
              ) : null}
              <div className="relative z-10 mt-1.5 h-2.5 w-2.5 rounded-full border-2 border-white bg-sky-500 shadow-[0_0_0_1px_rgba(14,165,233,0.18)]" />
            </div>
            <div className="min-w-0 flex-1 pb-3">
              <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                <div className="text-sm font-medium text-slate-900">
                  {item.actionLabel || actionLabelMap[item.action] || item.action}
                </div>
                <div className="text-xs text-slate-400">
                  {formatDateTime(item.createdAt)}
                </div>
              </div>
              <div className="mt-1 text-sm text-slate-500">
                操作人：{item.operatorName || "-"}
              </div>
              {item.comment ? (
                <div className="mt-1.5 break-all text-sm leading-6 text-slate-700">
                  {item.comment}
                </div>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default ApprovalTimeline;
