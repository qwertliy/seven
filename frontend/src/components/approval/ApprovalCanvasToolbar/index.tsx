import { Button } from "antd";

type ApprovalCanvasToolbarProps = {
  onReset?: () => void;
  onAutoLayout?: () => void;
  onAddApprovalNode?: () => void;
};

/**
 * Render toolbar actions for the approval designer canvas.
 */
function ApprovalCanvasToolbar({
  onReset,
  onAutoLayout,
  onAddApprovalNode,
}: ApprovalCanvasToolbarProps) {
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-[22px] border border-slate-200 bg-white px-3 py-2 shadow-sm">
      <Button
        onClick={onAddApprovalNode}
        icon={<i className="bi bi-plus-lg" />}
      >
        审批节点
      </Button>
      <Button onClick={onAutoLayout} icon={<i className="bi bi-diagram-3" />}>
        重新排布
      </Button>
      <Button
        onClick={onReset}
        icon={<i className="bi bi-arrow-counterclockwise" />}
      >
        重置
      </Button>
    </div>
  );
}

export default ApprovalCanvasToolbar;
