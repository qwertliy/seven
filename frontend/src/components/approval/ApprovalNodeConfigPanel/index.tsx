type ApprovalNodeConfigPanelProps = {
  selectedNode?: Record<string, unknown> | null;
};

/**
 * Render a lightweight node detail panel beside the X6 canvas.
 */
function ApprovalNodeConfigPanel({ selectedNode }: ApprovalNodeConfigPanelProps) {
  return (
    <div className="rounded-[24px] border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
        节点配置
      </div>
      {selectedNode ? (
        <div className="mt-4 space-y-3 text-sm text-slate-600">
          <div>
            <div className="text-xs text-slate-400">节点类型</div>
            <div className="mt-1 font-medium text-slate-900">
              {String(selectedNode.type || "-")}
            </div>
          </div>
          <div>
            <div className="text-xs text-slate-400">节点名称</div>
            <div className="mt-1 font-medium text-slate-900">
              {String(selectedNode.name || "-")}
            </div>
          </div>
          <div className="rounded-2xl bg-slate-50 px-3 py-3 text-xs leading-6 text-slate-500">
            第一阶段先提供流程骨架与可视化编辑画布，节点属性编辑以基础信息和结构回显为主，后续可继续增强为完整表单。
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-8 text-sm text-slate-500">
          请选择一个节点查看配置
        </div>
      )}
    </div>
  );
}

export default ApprovalNodeConfigPanel;
