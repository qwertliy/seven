import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerDocument,
  ApprovalDesignerStep,
} from "./designerTypes";

export type CanvasNodeType =
  | "start"
  | "end"
  | "approval"
  | "cc"
  | "condition"
  | "branch";

export type CanvasNodeRecord = {
  id: string;
  type: CanvasNodeType;
  label: string;
  summary: string;
  x: number;
  y: number;
  width: number;
  height: number;
  parentStepId?: string;
  branchId?: string;
  isDefault?: boolean;
};

export type CanvasEdgeRecord = {
  source: string;
  target: string;
  dashed?: boolean;
};

type LayoutResult = {
  nodes: CanvasNodeRecord[];
  edges: CanvasEdgeRecord[];
};

type ChainLayoutResult = {
  firstNodeId?: string;
  exitNodeIds: string[];
  maxX: number;
  nextY: number;
};

const DEFAULT_WIDTH = 220;
const DEFAULT_HEIGHT = 96;
const BRANCH_WIDTH = 220;
const BRANCH_HEIGHT = 96;
const MAIN_AXIS_X = 480;
const ROOT_START_Y = 200;
const STEP_GAP_Y = 170;
const BRANCH_GAP_X = 290;

/**
 * Build one X6-friendly node/edge graph from the approval designer document.
 */
export function buildCanvasGraph(document: ApprovalDesignerDocument): LayoutResult {
  const nodes: CanvasNodeRecord[] = [];
  const edges: CanvasEdgeRecord[] = [];
  const layoutMap = readLayoutMap(document);

  nodes.push(
    createNode({
      id: "start",
      type: "start",
      label: document.start.name,
      summary: "提交人：全员可提交",
      fallbackX: MAIN_AXIS_X,
      fallbackY: 40,
      layoutMap,
    }),
  );

  const rootResult = placeStepChain({
    steps: document.steps,
    startX: MAIN_AXIS_X,
    startY: ROOT_START_Y,
    nodes,
    edges,
    layoutMap,
  });

  if (rootResult.firstNodeId) {
    edges.push({ source: "start", target: rootResult.firstNodeId });
  } else {
    edges.push({ source: "start", target: "end" });
  }

  nodes.push(
    createNode({
      id: "end",
      type: "end",
      label: document.end.name,
      summary: summarizeEnd(document),
      fallbackX: MAIN_AXIS_X,
      fallbackY: Math.max(ROOT_START_Y + STEP_GAP_Y * 2, rootResult.nextY),
      layoutMap,
    }),
  );

  rootResult.exitNodeIds.forEach((exitNodeId) => {
    edges.push({ source: exitNodeId, target: "end" });
  });

  return { nodes, edges };
}

/**
 * Persist dragged node positions back into document meta.
 */
export function withUpdatedLayout(
  document: ApprovalDesignerDocument,
  positions: Record<string, { x: number; y: number }>,
) {
  const currentMeta =
    document.meta && typeof document.meta === "object" ? document.meta : {};
  const currentLayout =
    currentMeta.layout && typeof currentMeta.layout === "object"
      ? (currentMeta.layout as Record<string, unknown>)
      : {};
  return {
    ...document,
    meta: {
      ...currentMeta,
      layout: {
        ...currentLayout,
        ...positions,
      },
    },
  };
}

/**
 * Reset persisted layout and fall back to the default auto layout.
 */
export function withoutLayout(document: ApprovalDesignerDocument) {
  const meta = document.meta && typeof document.meta === "object" ? document.meta : {};
  const nextMeta = { ...meta };
  delete (nextMeta as Record<string, unknown>).layout;
  return {
    ...document,
    meta: nextMeta,
  };
}

function placeStepChain({
  steps,
  startX,
  startY,
  parentStepId,
  branchId,
  nodes,
  edges,
  layoutMap,
}: {
  steps: ApprovalDesignerStep[];
  startX: number;
  startY: number;
  parentStepId?: string;
  branchId?: string;
  nodes: CanvasNodeRecord[];
  edges: CanvasEdgeRecord[];
  layoutMap: Record<string, { x: number; y: number }>;
}): ChainLayoutResult {
  let firstNodeId: string | undefined;
  let previousNodeIds: string[] = [];
  let exitNodeIds: string[] = [];
  let maxX = startX;
  let nextY = startY;

  steps.forEach((step) => {
    if (step.type !== "condition") {
      const node = createNode({
        id: step.id,
        type: step.type,
        label: step.name,
        summary: summarizeStep(step),
        fallbackX: startX,
        fallbackY: nextY,
        layoutMap,
        parentStepId,
        branchId,
      });
      nodes.push(node);
      if (!firstNodeId) {
        firstNodeId = node.id;
      }
      previousNodeIds.forEach((source) => {
        edges.push({ source, target: node.id });
      });
      previousNodeIds = [node.id];
      exitNodeIds = [node.id];
      maxX = Math.max(maxX, node.x);
      nextY += STEP_GAP_Y;
      return;
    }

    const conditionNode = createNode({
      id: step.id,
      type: "condition",
      label: step.name,
      summary: `${step.branches.length} 个条件分支`,
      fallbackX: startX,
      fallbackY: nextY,
      layoutMap,
      parentStepId,
      branchId,
    });
    nodes.push(conditionNode);
    if (!firstNodeId) {
      firstNodeId = conditionNode.id;
    }
    previousNodeIds.forEach((source) => {
      edges.push({ source, target: conditionNode.id });
    });

    const branchCenterIndex = (step.branches.length - 1) / 2;
    const branchExitIds: string[] = [];
    let branchMaxX = startX;
    let branchMaxBottomY = nextY + STEP_GAP_Y;

    step.branches.forEach((branch, branchIndex) => {
      const branchX = startX + (branchIndex - branchCenterIndex) * BRANCH_GAP_X;
      const branchY = nextY + STEP_GAP_Y;
      const branchNodeId = `${branch.id}__branch_card`;
      const branchNode = createNode({
        id: branchNodeId,
        type: "branch",
        label: branch.name,
        summary: branch.isDefault ? "默认分支" : summarizeBranch(branch),
        fallbackX: branchX,
        fallbackY: branchY,
        layoutMap,
        parentStepId: step.id,
        branchId: branch.id,
        isDefault: branch.isDefault,
      });
      nodes.push(branchNode);
      edges.push({ source: conditionNode.id, target: branchNode.id, dashed: true });

      const branchStepsResult = placeStepChain({
        steps: branch.steps,
        startX: branchX,
        startY: branchY + STEP_GAP_Y,
        parentStepId: step.id,
        branchId: branch.id,
        nodes,
        edges,
        layoutMap,
      });

      if (branchStepsResult.firstNodeId) {
        edges.push({ source: branchNode.id, target: branchStepsResult.firstNodeId });
        branchExitIds.push(...branchStepsResult.exitNodeIds);
      } else {
        branchExitIds.push(branchNode.id);
      }

      branchMaxX = Math.max(branchMaxX, branchNode.x, branchStepsResult.maxX);
      branchMaxBottomY = Math.max(
        branchMaxBottomY,
        branchNode.y + STEP_GAP_Y,
        branchStepsResult.nextY,
      );
    });

    previousNodeIds = branchExitIds;
    exitNodeIds = branchExitIds;
    maxX = Math.max(maxX, branchMaxX, conditionNode.x);
    nextY = branchMaxBottomY;
  });

  return {
    firstNodeId,
    exitNodeIds,
    maxX,
    nextY,
  };
}

function createNode({
  id,
  type,
  label,
  summary,
  fallbackX,
  fallbackY,
  layoutMap,
  parentStepId,
  branchId,
  isDefault,
}: {
  id: string;
  type: CanvasNodeType;
  label: string;
  summary: string;
  fallbackX: number;
  fallbackY: number;
  layoutMap: Record<string, { x: number; y: number }>;
  parentStepId?: string;
  branchId?: string;
  isDefault?: boolean;
}) {
  const layout = layoutMap[id];
  return {
    id,
    type,
    label,
    summary,
    x: layout?.x ?? fallbackX,
    y: layout?.y ?? fallbackY,
    width: type === "branch" ? BRANCH_WIDTH : DEFAULT_WIDTH,
    height: type === "branch" ? BRANCH_HEIGHT : DEFAULT_HEIGHT,
    parentStepId,
    branchId,
    isDefault,
  } satisfies CanvasNodeRecord;
}

function summarizeStep(step: ApprovalDesignerStep) {
  if (step.type === "approval") {
    if (step.assigneeRule.type === "DIRECT_MANAGER") {
      return "审批人：直属上级";
    }
    if (step.assigneeRule.type === "DEPT_LEADER") {
      return "审批人：部门负责人";
    }
    if (step.assigneeRule.type === "USER") {
      return `审批人：已指定 ${step.assigneeRule.userIds.length} 人`;
    }
    return `审批角色：${step.assigneeRule.roleCodes.join("、") || "未设置"}`;
  }
  return step.type === "cc"
    ? step.ccRule.type === "USER"
      ? `抄送人：已指定 ${step.ccRule.userIds.length} 人`
      : `抄送角色：${step.ccRule.roleCodes.join("、") || "未设置"}`
    : "";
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

function readLayoutMap(document: ApprovalDesignerDocument) {
  const meta = document.meta && typeof document.meta === "object" ? document.meta : {};
  const layout = meta.layout && typeof meta.layout === "object" ? meta.layout : {};
  const result: Record<string, { x: number; y: number }> = {};
  Object.entries(layout as Record<string, unknown>).forEach(([key, value]) => {
    if (!value || typeof value !== "object") {
      return;
    }
    const item = value as Record<string, unknown>;
    if (typeof item.x === "number" && typeof item.y === "number") {
      result[key] = { x: item.x, y: item.y };
    }
  });
  return result;
}
