type ApprovalBizSummaryCardProps = {
  title: string;
  bizCode?: string;
  status?: string;
  nodeName?: string;
};

/**
 * Render one compact approval business summary block.
 */
function ApprovalBizSummaryCard({
  title,
  bizCode,
  status,
  nodeName,
}: ApprovalBizSummaryCardProps) {
  return (
    <div className="rounded-[24px] border border-slate-200 bg-white px-5 py-4 shadow-sm">
      <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
        审批摘要
      </div>
      <div className="mt-3 text-lg font-semibold text-slate-900">{title}</div>
      <div className="mt-4 grid grid-cols-1 gap-3 text-sm text-slate-600 md:grid-cols-3">
        <div>
          <div className="text-xs text-slate-400">业务编号</div>
          <div className="mt-1 font-medium text-slate-900">{bizCode || "-"}</div>
        </div>
        <div>
          <div className="text-xs text-slate-400">审批状态</div>
          <div className="mt-1 font-medium text-slate-900">{status || "-"}</div>
        </div>
        <div>
          <div className="text-xs text-slate-400">当前节点</div>
          <div className="mt-1 font-medium text-slate-900">{nodeName || "-"}</div>
        </div>
      </div>
    </div>
  );
}

export default ApprovalBizSummaryCard;
