import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerSelection,
  ApprovalDesignerStep,
} from "../../designerTypes";

type FlowNodeCardProps = {
  step: ApprovalDesignerStep;
  selected: boolean;
  onSelect: (selection: ApprovalDesignerSelection) => void;
  onDelete: (stepId: string) => void;
};

const TYPE_STYLE = {
  approval: {
    badge: "审批",
    badgeClass: "bg-amber-500 text-white",
    borderClass: "border-amber-400",
    bgClass: "bg-white",
    icon: "bi-person-check",
  },
  cc: {
    badge: "抄送",
    badgeClass: "bg-sky-500 text-white",
    borderClass: "border-sky-300",
    bgClass: "bg-white",
    icon: "bi-envelope-paper",
  },
  condition: {
    badge: "条件",
    badgeClass: "bg-emerald-500 text-white",
    borderClass: "border-emerald-300",
    bgClass: "bg-white",
    icon: "bi-diagram-3",
  },
} as const;

/**
 * Render one step card in the flow canvas.
 */
function FlowNodeCard({
  step,
  selected,
  onSelect,
  onDelete,
}: FlowNodeCardProps) {
  const style = TYPE_STYLE[step.type];
  return (
    <div
      className={`group relative  min-w-[220px] rounded-[18px] border-2 ${style.borderClass} ${style.bgClass} shadow-[0_16px_40px_rgba(15,23,42,0.08)] transition-all ${
        selected ? "ring-4 ring-blue-100" : ""
      }`}
    >
      <button
        type="button"
        className="absolute select-none right-3 top-3 hidden h-7 w-7 items-center justify-center rounded-full bg-slate-100 text-slate-500 transition hover:bg-rose-50 hover:text-rose-500 group-hover:flex"
        onClick={() => onDelete(step.id)}
      >
        <i className="bi bi-trash3" />
      </button>

      <button
        type="button"
        className="w-full text-left"
        onClick={() => onSelect({ kind: "step", id: step.id })}
      >
        <div
          className={`rounded-t-[14px] px-4 py-2 text-xs font-semibold ${style.badgeClass}`}
        >
          {style.badge}
        </div>
        <div className="space-y-2 px-4 py-3">
          <div className="flex items-center gap-2 text-slate-900">
            <i className={`bi ${style.icon} text-sm text-slate-500`} />
            <span className="text-sm font-semibold">{step.name}</span>
          </div>
          <div className="text-xs leading-5 text-slate-500">
            {renderSummary(step)}
          </div>
        </div>
      </button>
    </div>
  );
}

function renderSummary(step: ApprovalDesignerStep) {
  if (step.type === "approval") {
    if (
      step.assigneeRule.type === "USER" &&
      step.assigneeRule.userIds.length > 0
    ) {
      return `审批人：已指定 ${step.assigneeRule.userIds.length} 人`;
    }
    if (
      step.assigneeRule.type === "ROLE" &&
      step.assigneeRule.roleCodes.length > 0
    ) {
      return `审批角色：${step.assigneeRule.roleCodes.join("、")}`;
    }
    if (step.assigneeRule.type === "DIRECT_MANAGER") {
      return "审批人：直属上级";
    }
    if (step.assigneeRule.type === "DEPT_LEADER") {
      return "审批人：部门负责人";
    }
    return "请设置审批人规则";
  }
  if (step.type === "cc") {
    if (step.ccRule.type === "USER" && step.ccRule.userIds.length > 0) {
      return `抄送人：已指定 ${step.ccRule.userIds.length} 人`;
    }
    if (step.ccRule.type === "ROLE" && step.ccRule.roleCodes.length > 0) {
      return `抄送角色：${step.ccRule.roleCodes.join("、")}`;
    }
    return "请设置抄送规则";
  }
  return `${step.branches.length} 个条件分支`;
}

export function FlowBranchCard({
  branch,
  parentStepId,
  selected,
  onSelect,
}: {
  branch: ApprovalDesignerConditionBranch;
  parentStepId: string;
  selected: boolean;
  onSelect: (selection: ApprovalDesignerSelection) => void;
}) {
  return (
    <button
      type="button"
      className={`min-h-[90px] rounded-[16px] border border-slate-200 bg-white px-4 py-3 text-left shadow-sm transition ${
        selected
          ? "border-blue-400 ring-4 ring-blue-100"
          : "hover:border-emerald-300"
      }`}
      onClick={() => onSelect({ kind: "branch", id: branch.id, parentStepId })}
    >
      <div className="flex items-center justify-between gap-3">
        <span
          className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${
            branch.isDefault
              ? "bg-slate-100 text-slate-500"
              : "bg-emerald-50 text-emerald-600"
          }`}
        >
          {branch.isDefault ? "默认分支" : `优先级 ${branch.priority}`}
        </span>
      </div>
      <div className="mt-3 text-sm font-semibold text-slate-800">
        {branch.name}
      </div>
      <div className="mt-2 text-xs leading-5 text-slate-500">
        {branch.isDefault
          ? "当前置分支都不命中时，进入此分支。"
          : summarizeBranch(branch)}
      </div>
    </button>
  );
}

function summarizeBranch(branch: ApprovalDesignerConditionBranch) {
  const effectiveItems = branch.conditionGroup.items.filter((item) =>
    item.field.trim(),
  );
  if (effectiveItems.length === 0) {
    return "请设置命中条件";
  }
  return effectiveItems
    .map((item) => `${item.field} ${item.operator} ${item.value || "-"}`)
    .join(` ${branch.conditionGroup.logic} `);
}

export default FlowNodeCard;
