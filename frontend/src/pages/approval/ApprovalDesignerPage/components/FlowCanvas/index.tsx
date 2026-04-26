import { useMemo, useState } from "react";
import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerDocument,
  ApprovalDesignerSelection,
  ApprovalDesignerStep,
} from "../../designerTypes";

export type FlowNodeInsertType = "approval" | "cc" | "condition";

type FlowCanvasProps = {
  document: ApprovalDesignerDocument;
  selection: ApprovalDesignerSelection | null;
  onSelect: (selection: ApprovalDesignerSelection) => void;
  onAppendFromNode: (
    target:
      | { kind: "root"; afterStepId?: string }
      | { kind: "branch"; branchId: string; afterStepId?: string },
    insertType: FlowNodeInsertType,
  ) => void;
  onDeleteNode: (
    target:
      | { kind: "step"; stepId: string }
      | { kind: "branch"; parentStepId: string; branchId: string },
  ) => void;
  onAddConditionBranch: (stepId: string) => void;
};

type InsertMenuState =
  | {
      target:
        | { kind: "root"; afterStepId?: string }
        | { kind: "branch"; branchId: string; afterStepId?: string };
      x: number;
      y: number;
    }
  | null;

const CARD_WIDTH = 188;
const CARD_HEIGHT = 94;
const BRANCH_CARD_HEIGHT = 108;
const GAP_X = 40;
const PLUS_SIZE = 32;
const CONTENT_WIDTH = 1280;
const CENTER_X = CONTENT_WIDTH / 2;
const NODE_TO_PLUS_GAP = 22;
const PLUS_TO_NODE_GAP = 36;
const BRANCH_ACTION_HEIGHT = 32;
const ACTION_TO_SPLIT_GAP = 20;
const SPLIT_TO_BRANCH_GAP = 26;
const MERGE_GAP = 40;

/**
 * Render the Feishu-like fixed approval designer canvas.
 */
function FlowCanvas({
  document,
  selection,
  onSelect,
  onAppendFromNode,
  onDeleteNode,
  onAddConditionBranch,
}: FlowCanvasProps) {
  const [insertMenu, setInsertMenu] = useState<InsertMenuState>(null);
  const [view, setView] = useState({ x: 0, y: 0, scale: 1 });
  const [dragState, setDragState] = useState<{
    pointerId: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
  } | null>(null);
  const layout = useMemo(() => buildCanvasLayout(document), [document]);

  function openInsertMenu(
    event: React.MouseEvent<HTMLButtonElement>,
    target: InsertMenuState["target"],
  ) {
    const rect = event.currentTarget.getBoundingClientRect();
    setInsertMenu({
      target,
      x: rect.left + rect.width / 2,
      y: rect.bottom + 8,
    });
  }

  function handleInsert(type: FlowNodeInsertType) {
    if (!insertMenu) {
      return;
    }
    onAppendFromNode(insertMenu.target, type);
    setInsertMenu(null);
  }

  return (
    <div
      className="rounded-[28px] border border-slate-200 bg-[#eef3fb] p-6 shadow-sm"
      onClick={() => setInsertMenu(null)}
    >
      <div className="mb-4 flex items-center justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
            Approval Flow
          </div>
          <div className="mt-1 text-sm text-slate-600">
            固定布局、飞书风格画布。节点不可拖动，条件优先级请在右侧配置面板调整。
          </div>
        </div>
        <button
          type="button"
          className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 transition hover:border-slate-300 hover:text-slate-900"
          onClick={(event) => {
            event.stopPropagation();
            setView({ x: 0, y: 0, scale: 1 });
          }}
        >
          重置视图
        </button>
      </div>

      <div
        className="relative overflow-hidden rounded-[24px] border border-slate-200 bg-[linear-gradient(180deg,#f7f9fd_0%,#edf2f9_100%)]"
        onWheel={(event) => {
          if (!event.ctrlKey && !event.metaKey) {
            return;
          }
          event.preventDefault();
          setView((current) => ({
            ...current,
            scale: Math.min(1.2, Math.max(0.72, current.scale - event.deltaY * 0.001)),
          }));
        }}
      >
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_1px_1px,#d7deea_1px,transparent_0)] [background-size:24px_24px]" />
        <div
          className="relative h-[900px] cursor-grab overflow-hidden active:cursor-grabbing"
          onPointerDown={(event) => {
            if (
              (event.target as HTMLElement).closest(
                "[data-flow-interactive='true'],button",
              )
            ) {
              return;
            }
            if (event.button !== 0) {
              return;
            }
            setDragState({
              pointerId: event.pointerId,
              startX: event.clientX,
              startY: event.clientY,
              originX: view.x,
              originY: view.y,
            });
            (event.currentTarget as HTMLDivElement).setPointerCapture(event.pointerId);
          }}
          onPointerMove={(event) => {
            if (!dragState || dragState.pointerId !== event.pointerId) {
              return;
            }
            setView((current) => ({
              ...current,
              x: dragState.originX + (event.clientX - dragState.startX),
              y: dragState.originY + (event.clientY - dragState.startY),
            }));
          }}
          onPointerUp={(event) => {
            if (dragState?.pointerId === event.pointerId) {
              setDragState(null);
            }
          }}
        >
          <div
            className="absolute left-1/2 top-8"
            style={{
              width: CONTENT_WIDTH,
              height: layout.height,
              transform: `translate(calc(-50% + ${view.x}px), ${view.y}px) scale(${view.scale})`,
              transformOrigin: "top center",
            }}
          >
            <svg
              width={CONTENT_WIDTH}
              height={layout.height}
              className="pointer-events-none absolute left-0 top-0"
            >
              {layout.lines.map((line, index) => (
                <path
                  key={`${line.kind}-${index}`}
                  d={line.path}
                  fill="none"
                  stroke={line.kind === "branch" ? "#d5dce8" : "#d0d8e6"}
                  strokeWidth={1.5}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ))}
              {layout.arrows.map((arrow, index) => (
                <path
                  key={`arrow-${index}`}
                  d={arrow}
                  fill="none"
                  stroke="#d0d8e6"
                  strokeWidth={1.5}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ))}
            </svg>

            {layout.nodes.map((node) => {
              if (node.kind === "plus") {
                return (
                  <div
                    key={node.id}
                    className="absolute"
                    style={{ left: node.x - PLUS_SIZE / 2, top: node.y - PLUS_SIZE / 2 }}
                  >
                    <InsertButton
                      onClick={(event) => openInsertMenu(event, node.target)}
                    />
                  </div>
                );
              }
              if (node.kind === "branch-action") {
                return (
                  <div
                    key={node.id}
                    className="absolute"
                    style={{ left: node.x - 64, top: node.y - 16 }}
                  >
                    <button
                      type="button"
                      className="rounded-full border border-blue-100 bg-white px-4 py-1.5 text-xs font-medium text-blue-600 shadow-sm transition hover:border-blue-200 hover:text-blue-700"
                      onClick={(event) => {
                        event.stopPropagation();
                        onAddConditionBranch(node.stepId);
                      }}
                    >
                      <i className="bi bi-plus-lg mr-1" />
                      添加条件分支
                    </button>
                  </div>
                );
              }
              if (node.kind === "branch") {
                return (
                  <div
                    key={node.id}
                    className="absolute"
                    style={{ left: node.x - CARD_WIDTH / 2, top: node.y }}
                  >
                    <BranchCard
                      branch={node.branch}
                      selected={
                        selection?.kind === "branch" && selection.id === node.branch.id
                      }
                      onClick={() =>
                        onSelect({
                          kind: "branch",
                          id: node.branch.id,
                          parentStepId: node.parentStepId,
                        })
                      }
                      onDelete={() =>
                        onDeleteNode({
                          kind: "branch",
                          parentStepId: node.parentStepId,
                          branchId: node.branch.id,
                        })
                      }
                    />
                  </div>
                );
              }
              return (
                <div
                  key={node.id}
                  className="absolute"
                  style={{ left: node.x - CARD_WIDTH / 2, top: node.y }}
                >
                  <NodeCard
                    type={node.type}
                    title={node.title}
                    selected={
                      (selection?.kind === "start" && node.type === "start") ||
                      (selection?.kind === "end" && node.type === "end") ||
                      (selection?.kind === "step" && selection.id === node.id)
                    }
                    heading={node.heading}
                    description={node.description}
                    onClick={() => {
                      if (node.type === "start") {
                        onSelect({ kind: "start", id: "start" });
                        return;
                      }
                      if (node.type === "end") {
                        onSelect({ kind: "end", id: "end" });
                        return;
                      }
                      onSelect({ kind: "step", id: node.id });
                    }}
                    action={
                      node.type === "approval" || node.type === "cc" ? (
                        <DeleteBadge
                          onClick={() => onDeleteNode({ kind: "step", stepId: node.id })}
                        />
                      ) : undefined
                    }
                  />
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {insertMenu ? (
        <InsertMenu x={insertMenu.x} y={insertMenu.y} onSelect={handleInsert} />
      ) : null}
    </div>
  );
}

type LayoutNode =
  | {
      kind: "node";
      id: string;
      type: "start" | "end" | "approval" | "cc";
      title: string;
      heading: string;
      description: string;
      x: number;
      y: number;
    }
  | {
      kind: "branch";
      id: string;
      branch: ApprovalDesignerConditionBranch;
      parentStepId: string;
      x: number;
      y: number;
    }
  | {
      kind: "plus";
      id: string;
      x: number;
      y: number;
      target:
        | { kind: "root"; afterStepId?: string }
        | { kind: "branch"; branchId: string; afterStepId?: string };
    }
  | {
      kind: "branch-action";
      id: string;
      x: number;
      y: number;
      stepId: string;
    };

type LayoutResult = {
  height: number;
  nodes: LayoutNode[];
  lines: Array<{ kind: "main" | "branch"; path: string }>;
  arrows: string[];
};

function buildCanvasLayout(
  document: ApprovalDesignerDocument,
): LayoutResult {
  const nodes: LayoutNode[] = [];
  const lines: Array<{ kind: "main" | "branch"; path: string }> = [];
  const arrows: string[] = [];

  let y = 28;

  nodes.push({
    kind: "node",
    id: "start",
    type: "start",
    title: "提交",
    heading: document.start.name,
    description: "提交人：全员可提交",
    x: CENTER_X,
    y,
  });

  const startBottom = y + CARD_HEIGHT;
  const firstPlusY = startBottom + NODE_TO_PLUS_GAP + PLUS_SIZE / 2;
  nodes.push({
    kind: "plus",
    id: "plus_root_start",
    x: CENTER_X,
    y: firstPlusY,
    target: { kind: "root", afterStepId: undefined },
  });
  lines.push({
    kind: "main",
    path: verticalPath(CENTER_X, startBottom, plusTop(firstPlusY)),
  });

  const sequenceResult = placeStepSequence({
    steps: document.steps,
    x: CENTER_X,
    entryPlusY: firstPlusY,
    flowKind: "root",
    branchId: undefined,
    nodes,
    lines,
    arrows,
  });

  y = plusBottom(sequenceResult.tailPlusY) + PLUS_TO_NODE_GAP;

  nodes.push({
    kind: "node",
    id: "end",
    type: "end",
    title: "结束",
    heading: document.end.name,
    description: summarizeEnd(document),
    x: CENTER_X,
    y,
  });
  lines.push({
    kind: "main",
    path: verticalPath(CENTER_X, plusBottom(sequenceResult.tailPlusY), y),
  });
  arrows.push(downArrow(CENTER_X, y));

  return {
    height: Math.max(y + CARD_HEIGHT + 56, sequenceResult.bottomY + 56),
    nodes,
    lines,
    arrows,
  };
}

function placeStepSequence({
  steps,
  x,
  entryPlusY,
  flowKind,
  branchId,
  nodes,
  lines,
  arrows,
}: {
  steps: ApprovalDesignerStep[];
  x: number;
  entryPlusY: number;
  flowKind: "root" | "branch";
  branchId?: string;
  nodes: LayoutNode[];
  lines: Array<{ kind: "main" | "branch"; path: string }>;
  arrows: string[];
}) {
  let currentPlusY = entryPlusY;
  let bottomY = plusBottom(entryPlusY);

  steps.forEach((step) => {
    const stepTopY = plusBottom(currentPlusY) + PLUS_TO_NODE_GAP;
    lines.push({
      kind: flowKind === "root" ? "main" : "branch",
      path: verticalPath(x, plusBottom(currentPlusY), stepTopY),
    });
    arrows.push(downArrow(x, stepTopY));

    if (step.type !== "condition") {
      const stepResult = placeLinearStep({
        step,
        x,
        topY: stepTopY,
        flowKind,
        branchId,
        nodes,
        lines,
      });
      currentPlusY = stepResult.tailPlusY;
      bottomY = Math.max(bottomY, stepResult.bottomY);
      return;
    }

    const conditionResult = placeConditionStep({
      step,
      x,
      topY: stepTopY,
      flowKind,
      branchId,
      nodes,
      lines,
      arrows,
    });
    currentPlusY = conditionResult.tailPlusY;
    bottomY = Math.max(bottomY, conditionResult.bottomY);
  });

  return {
    tailPlusY: currentPlusY,
    bottomY,
  };
}

function placeLinearStep({
  step,
  x,
  topY,
  flowKind,
  branchId,
  nodes,
  lines,
}: {
  step: Exclude<ApprovalDesignerStep, { type: "condition" }>;
  x: number;
  topY: number;
  flowKind: "root" | "branch";
  branchId?: string;
  nodes: LayoutNode[];
  lines: Array<{ kind: "main" | "branch"; path: string }>;
}) {
  nodes.push({
    kind: "node",
    id: step.id,
    type: step.type,
    title: step.type === "approval" ? "审批" : "抄送",
    heading: step.name,
    description: summarizeStep(step),
    x,
    y: topY,
  });

  const stepBottom = topY + CARD_HEIGHT;
  const tailPlusY = stepBottom + NODE_TO_PLUS_GAP + PLUS_SIZE / 2;
  nodes.push({
    kind: "plus",
    id: `${flowKind}_plus_${step.id}`,
    x,
    y: tailPlusY,
    target: buildInsertTarget(flowKind, branchId, step.id),
  });
  lines.push({
    kind: flowKind === "root" ? "main" : "branch",
    path: verticalPath(x, stepBottom, plusTop(tailPlusY)),
  });

  return {
    tailPlusY,
    bottomY: plusBottom(tailPlusY),
  };
}

function placeConditionStep({
  step,
  x,
  topY,
  flowKind,
  branchId,
  nodes,
  lines,
  arrows,
}: {
  step: Extract<ApprovalDesignerStep, { type: "condition" }>;
  x: number;
  topY: number;
  flowKind: "root" | "branch";
  branchId?: string;
  nodes: LayoutNode[];
  lines: Array<{ kind: "main" | "branch"; path: string }>;
  arrows: string[];
}) {
  const actionCenterY = topY + BRANCH_ACTION_HEIGHT / 2;
  const splitY = topY + BRANCH_ACTION_HEIGHT + ACTION_TO_SPLIT_GAP;
  const branchTopY = splitY + SPLIT_TO_BRANCH_GAP;
  const branchXs = getBranchXs(x, step.branches.length);

  nodes.push({
    kind: "branch-action",
    id: `branch_action_${step.id}`,
    x,
    y: actionCenterY,
    stepId: step.id,
  });

  lines.push({
    kind: flowKind === "root" ? "main" : "branch",
    path: verticalPath(x, topY + BRANCH_ACTION_HEIGHT, splitY),
  });
  arrows.push(downArrow(x, splitY));

  if (branchXs.length > 1) {
    lines.push({
      kind: "branch",
      path: horizontalPath(branchXs[0], branchXs[branchXs.length - 1], splitY),
    });
  }

  const branchExitPoints: Array<{ x: number; exitY: number }> = [];
  let bottomY = splitY;

  step.branches.forEach((branch, branchIndex) => {
    const branchX = branchXs[branchIndex];
    lines.push({
      kind: "branch",
      path: verticalPath(branchX, splitY, branchTopY),
    });
    arrows.push(downArrow(branchX, branchTopY));

    nodes.push({
      kind: "branch",
      id: branch.id,
      branch,
      parentStepId: step.id,
      x: branchX,
      y: branchTopY,
    });

    const branchPlusY = branchTopY + BRANCH_CARD_HEIGHT + NODE_TO_PLUS_GAP + PLUS_SIZE / 2;
    nodes.push({
      kind: "plus",
      id: `branch_plus_${branch.id}_start`,
      x: branchX,
      y: branchPlusY,
      target: { kind: "branch", branchId: branch.id, afterStepId: undefined },
    });
    lines.push({
      kind: "branch",
      path: verticalPath(branchX, branchTopY + BRANCH_CARD_HEIGHT, plusTop(branchPlusY)),
    });

    const branchResult = placeStepSequence({
      steps: branch.steps,
      x: branchX,
      entryPlusY: branchPlusY,
      flowKind: "branch",
      branchId: branch.id,
      nodes,
      lines,
      arrows,
    });

    branchExitPoints.push({
      x: branchX,
      exitY: plusBottom(branchResult.tailPlusY),
    });
    bottomY = Math.max(bottomY, branchResult.bottomY);
  });

  const mergeY = Math.max(...branchExitPoints.map((item) => item.exitY)) + MERGE_GAP;

  branchExitPoints.forEach((item) => {
    lines.push({
      kind: "branch",
      path: verticalPath(item.x, item.exitY, mergeY),
    });
    arrows.push(downArrow(item.x, mergeY));
  });

  if (branchXs.length > 1) {
    lines.push({
      kind: "branch",
      path: horizontalPath(branchXs[0], branchXs[branchXs.length - 1], mergeY),
    });
  }

  const tailPlusY = mergeY + MERGE_GAP + PLUS_SIZE / 2;
  nodes.push({
    kind: "plus",
    id: `${flowKind}_plus_${step.id}`,
    x,
    y: tailPlusY,
    target: buildInsertTarget(flowKind, branchId, step.id),
  });
  lines.push({
    kind: flowKind === "root" ? "main" : "branch",
    path: verticalPath(x, mergeY, plusTop(tailPlusY)),
  });

  return {
    tailPlusY,
    bottomY: Math.max(bottomY, plusBottom(tailPlusY)),
  };
}

function buildInsertTarget(
  flowKind: "root" | "branch",
  branchId: string | undefined,
  afterStepId: string,
): { kind: "root"; afterStepId?: string } | { kind: "branch"; branchId: string; afterStepId?: string } {
  if (flowKind === "root") {
    return { kind: "root", afterStepId };
  }
  return { kind: "branch", branchId: branchId ?? "", afterStepId };
}

function getBranchXs(centerX: number, count: number) {
  const totalWidth = count * CARD_WIDTH + (count - 1) * GAP_X;
  const left = centerX - totalWidth / 2 + CARD_WIDTH / 2;
  return Array.from({ length: count }, (_, index) => left + index * (CARD_WIDTH + GAP_X));
}

function plusTop(centerY: number) {
  return centerY - PLUS_SIZE / 2;
}

function plusBottom(centerY: number) {
  return centerY + PLUS_SIZE / 2;
}

function NodeCard({
  type,
  title,
  selected,
  heading,
  description,
  onClick,
  action,
}: {
  type: "start" | "end" | "approval" | "cc";
  title: string;
  selected?: boolean;
  heading: string;
  description: string;
  onClick: () => void;
  action?: React.ReactNode;
}) {
  const tone = {
    start: "from-slate-400 to-slate-400",
    end: "from-slate-400 to-slate-400",
    approval: "from-amber-500 to-orange-500",
    cc: "from-sky-500 to-cyan-500",
  }[type];

  return (
    <div
      role="button"
      tabIndex={0}
      data-flow-interactive="true"
      className={`group relative flex h-[94px] w-[188px] cursor-pointer select-none flex-col overflow-hidden rounded-[16px] border bg-white text-left shadow-[0_12px_28px_rgba(148,163,184,0.14)] outline-none transition ${
        selected ? "border-blue-400 ring-2 ring-blue-100" : "border-slate-200 hover:border-slate-300"
      }`}
      onClick={(event) => {
        event.stopPropagation();
        onClick();
      }}
      onKeyDown={(event) => {
        if (event.key !== "Enter" && event.key !== " ") {
          return;
        }
        event.preventDefault();
        event.stopPropagation();
        onClick();
      }}
    >
      <div className={`flex items-center gap-2 bg-gradient-to-r px-3 py-2 text-white ${tone}`}>
        <div className="line-clamp-1 flex-1 text-[13px] font-semibold leading-5">
          {heading}
        </div>
        <span className="rounded-full bg-white/18 px-2 py-0.5 text-[10px] font-semibold tracking-[0.08em] text-white/92">
          {title}
        </span>
        {action}
      </div>
      <div className="flex flex-1 items-center px-3 py-3">
        <div className="line-clamp-2 text-xs leading-5 text-slate-500">{description}</div>
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-slate-50/60 to-transparent opacity-0 transition group-hover:opacity-100" />
    </div>
  );
}

function BranchCard({
  branch,
  selected,
  onClick,
  onDelete,
}: {
  branch: ApprovalDesignerConditionBranch;
  selected?: boolean;
  onClick: () => void;
  onDelete: () => void;
}) {
  return (
    <div
      role="button"
      tabIndex={0}
      data-flow-interactive="true"
      className={`group relative flex h-[108px] w-[188px] cursor-pointer select-none flex-col rounded-[16px] border bg-white px-3 py-3 text-left shadow-[0_10px_22px_rgba(148,163,184,0.12)] outline-none transition ${
        selected ? "border-emerald-400 ring-2 ring-emerald-100" : "border-slate-200 hover:border-slate-300"
      }`}
      onClick={(event) => {
        event.stopPropagation();
        onClick();
      }}
      onKeyDown={(event) => {
        if (event.key !== "Enter" && event.key !== " ") {
          return;
        }
        event.preventDefault();
        event.stopPropagation();
        onClick();
      }}
    >
      {!branch.isDefault ? (
        <DeleteBadge onClick={onDelete} />
      ) : null}
      <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-emerald-500">
        <span className="truncate">{branch.name}</span>
        <span className="transition group-hover:opacity-0">{`优先级 ${branch.priority}`}</span>
      </div>
      <div className="mt-2 line-clamp-2 flex-1 select-none text-xs leading-5 text-slate-500">
        {branch.isDefault
          ? "如存在未满足其他分支条件的情况，则进入此分支。"
          : summarizeBranch(branch)}
      </div>
    </div>
  );
}

function InsertButton({
  onClick,
}: {
  onClick: (event: React.MouseEvent<HTMLButtonElement>) => void;
}) {
  return (
    <button
      type="button"
      data-flow-interactive="true"
      className="flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-white text-blue-500 shadow-[0_8px_20px_rgba(148,163,184,0.16)] transition hover:border-blue-200 hover:bg-blue-50 hover:text-blue-600"
      onClick={(event) => {
        event.stopPropagation();
        onClick(event);
      }}
    >
      <i className="bi bi-plus-lg text-sm" />
    </button>
  );
}

function InsertMenu({
  x,
  y,
  onSelect,
}: {
  x: number;
  y: number;
  onSelect: (type: FlowNodeInsertType) => void;
}) {
  return (
    <div
      className="fixed z-20 w-36 rounded-[18px] border border-slate-200 bg-white/95 p-2 shadow-2xl backdrop-blur"
      style={{ left: x - 72, top: y }}
      onClick={(event) => event.stopPropagation()}
    >
      <MenuItem label="审批节点" tone="amber" onClick={() => onSelect("approval")} />
      <MenuItem label="抄送节点" tone="sky" onClick={() => onSelect("cc")} />
      <MenuItem label="条件分支" tone="emerald" onClick={() => onSelect("condition")} />
    </div>
  );
}

function MenuItem({
  label,
  tone,
  onClick,
}: {
  label: string;
  tone: "amber" | "sky" | "emerald";
  onClick: () => void;
}) {
  const toneMap = {
    amber: "bg-amber-50 text-amber-600 hover:bg-amber-100",
    sky: "bg-sky-50 text-sky-600 hover:bg-sky-100",
    emerald: "bg-emerald-50 text-emerald-600 hover:bg-emerald-100",
  };
  return (
    <button
      type="button"
      className={`mb-2 w-full rounded-xl px-3 py-2 text-left text-sm font-medium transition last:mb-0 ${toneMap[tone]}`}
      onClick={onClick}
    >
      {label}
    </button>
  );
}

function DeleteBadge({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      data-flow-interactive="true"
      className="invisible absolute right-2 top-2 z-10 flex h-6 w-6 items-center justify-center rounded-full border border-rose-100 bg-rose-50 text-rose-400 opacity-0 transition group-hover:visible group-hover:opacity-100 hover:border-rose-200 hover:bg-rose-100 hover:text-rose-600"
      onClick={(event) => {
        event.stopPropagation();
        onClick();
      }}
    >
      <i className="bi bi-trash3 text-[11px]" />
    </button>
  );
}

function summarizeStep(step: Exclude<ApprovalDesignerStep, { type: "condition" }>) {
  if (step.type === "approval") {
    if (step.assigneeRule.type === "DIRECT_MANAGER") {
      return "审批人：直属部门负责人";
    }
    if (step.assigneeRule.type === "DEPT_LEADER") {
      return "审批人：部门负责人";
    }
    if (step.assigneeRule.type === "USER") {
      return `审批人：已指定 ${step.assigneeRule.userIds.length} 人`;
    }
    return `审批角色：${step.assigneeRule.roleCodes.join("、") || "未设置"}`;
  }
  return step.ccRule.type === "USER"
    ? `抄送人：已指定 ${step.ccRule.userIds.length} 人`
    : `抄送角色：${step.ccRule.roleCodes.join("、") || "未设置"}`;
}

function summarizeBranch(branch: ApprovalDesignerConditionBranch) {
  const conditionText = branch.conditionGroup.items
    .filter((item) => item.field.trim())
    .map((item) => `${item.field} ${item.operator} ${item.value || "-"}`)
    .join(` ${branch.conditionGroup.logic} `);
  return conditionText || "请设置条件";
}

function summarizeEnd(document: ApprovalDesignerDocument) {
  if (
    document.end.ccRule.type === "USER" &&
    document.end.ccRule.userIds.length > 0
  ) {
    return `抄送：已指定 ${document.end.ccRule.userIds.length} 人`;
  }
  if (
    document.end.ccRule.type === "ROLE" &&
    document.end.ccRule.roleCodes.length > 0
  ) {
    return `抄送：${document.end.ccRule.roleCodes.join("、")}`;
  }
  return "流程结束";
}

function verticalPath(x: number, y1: number, y2: number) {
  return `M ${x} ${y1} L ${x} ${y2}`;
}

function horizontalPath(x1: number, x2: number, y: number) {
  return `M ${x1} ${y} L ${x2} ${y}`;
}

function downArrow(x: number, y: number) {
  return `M ${x - 4} ${y - 4} L ${x} ${y} L ${x + 4} ${y - 4}`;
}

export default FlowCanvas;
