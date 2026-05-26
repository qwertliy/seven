import type { ApprovalDefinitionVersionItem } from "@/api/approval";
import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerConditionGroup,
  ApprovalDesignerDocument,
  ApprovalDesignerStep,
  ApprovalDesignerVariable,
  ConditionOperator,
  DesignerConditionItem,
  DesignerRule,
  RuleType,
} from "./designerTypes";

const DEFAULT_RULE: DesignerRule = {
  type: "DIRECT_MANAGER",
  userIds: [],
  roleCodes: [],
};

const DEFAULT_END_RULE: DesignerRule = {
  type: "ROLE",
  userIds: [],
  roleCodes: ["SUPER_ADMIN"],
};

const OPERATOR_SET = new Set<ConditionOperator>([
  "EQ",
  "NE",
  "GT",
  "GTE",
  "LT",
  "LTE",
  "IN",
  "NOT_IN",
  "CONTAINS",
  "NOT_CONTAINS",
]);

/**
 * Build one empty condition group.
 */
export function createEmptyConditionGroup(): ApprovalDesignerConditionGroup {
  return {
    logic: "AND",
    items: [createEmptyConditionItem()],
  };
}

/**
 * Build one empty condition item.
 */
export function createEmptyConditionItem(): DesignerConditionItem {
  return {
    id: createDesignerId("condition"),
    field: "",
    operator: "EQ",
    value: "",
  };
}

/**
 * Build one empty approval step.
 */
export function createApprovalStep(name = "审批"): ApprovalDesignerStep {
  return {
    id: createDesignerId("approval"),
    type: "approval",
    name,
    approvalMode: "ANY_ONE",
    assigneeRule: { ...DEFAULT_RULE },
    actions: {
      allowTransfer: true,
      allowReject: true,
      autoApproveWhenSubmitterIsApprover: false,
    },
  };
}

/**
 * Build one empty cc step.
 */
export function createCcStep(name = "抄送"): ApprovalDesignerStep {
  return {
    id: createDesignerId("cc"),
    type: "cc",
    name,
    ccRule: {
      type: "ROLE",
      userIds: [],
      roleCodes: ["SUPER_ADMIN"],
    },
  };
}

/**
 * Build one empty condition step with default branches.
 */
export function createConditionStep(): ApprovalDesignerStep {
  return {
    id: createDesignerId("condition"),
    type: "condition",
    name: "条件分支",
    branches: [
      createConditionBranch("条件分支 1", 1, false),
      createConditionBranch("其他情况", 2, true),
    ],
  };
}

/**
 * Parse one backend version into the designer document.
 */
export function parseDesignerDocument(
  version: ApprovalDefinitionVersionItem | null,
): ApprovalDesignerDocument {
  const dslJson = (version?.dslJson ?? {}) as {
    nodes?: Array<Record<string, unknown>>;
    edges?: Array<Record<string, unknown>>;
    variables?: Array<Record<string, unknown>>;
    settings?: Record<string, unknown>;
    meta?: Record<string, unknown>;
  };
  const nodes = Array.isArray(dslJson.nodes) ? dslJson.nodes : [];
  const edges = Array.isArray(dslJson.edges) ? dslJson.edges : [];
  const nodeMap = new Map(
    nodes.map((node) => [String(node.key ?? ""), node]),
  );
  const edgeMap = new Map<string, string[]>();
  const existingMeta =
    dslJson.meta && typeof dslJson.meta === "object" ? dslJson.meta : {};
  const existingLayout =
    existingMeta.layout && typeof existingMeta.layout === "object"
      ? (existingMeta.layout as Record<string, unknown>)
      : {};
  const extractedLayout: Record<string, { x: number; y: number }> = {};

  edges.forEach((edge) => {
    const source = String(edge.source ?? "");
    const target = String(edge.target ?? "");
    if (!source || !target) {
      return;
    }
    const nextTargets = edgeMap.get(source) ?? [];
    nextTargets.push(target);
    edgeMap.set(source, nextTargets);
  });

  const startNode =
    nodes.find((node) => node.type === "start") ??
    ({ key: "start_1", name: "提交", type: "start" } as Record<string, unknown>);
  nodes.forEach((node) => {
    const key = String(node.key ?? "");
    if (!key || typeof node.x !== "number" || typeof node.y !== "number") {
      return;
    }
    extractedLayout[key] = { x: node.x, y: node.y };
  });
  const endNodeKeys = new Set(
    nodes
      .filter((node) => node.type === "end")
      .map((node) => String(node.key ?? "")),
  );

  function parseRule(raw: unknown, fallback: DesignerRule = DEFAULT_RULE): DesignerRule {
    if (!raw || typeof raw !== "object") {
      return { ...fallback };
    }
    const source = raw as Record<string, unknown>;
    const type = String(source.type ?? fallback.type) as RuleType;
    return {
      type:
        type === "USER" ||
        type === "ROLE" ||
        type === "DIRECT_MANAGER" ||
        type === "DEPT_LEADER"
          ? type
          : fallback.type,
      userIds: Array.isArray(source.userIds)
        ? source.userIds.filter((item): item is number => typeof item === "number")
        : [],
      roleCodes: Array.isArray(source.roleCodes)
        ? source.roleCodes.filter((item): item is string => typeof item === "string")
        : [],
    };
  }

  function parseConditionGroup(raw: unknown): ApprovalDesignerConditionGroup {
    if (!raw || typeof raw !== "object") {
      return createEmptyConditionGroup();
    }
    const source = raw as Record<string, unknown>;
    const rawItems = Array.isArray(source.items) ? source.items : [];
    return {
      logic: source.logic === "OR" ? "OR" : "AND",
      items:
        rawItems.length > 0
          ? rawItems.map((item) => {
              const sourceItem = (item ?? {}) as Record<string, unknown>;
              const operator = String(sourceItem.operator ?? "EQ").toUpperCase() as ConditionOperator;
              return {
                id: createDesignerId("condition"),
                field: String(sourceItem.field ?? ""),
                operator: OPERATOR_SET.has(operator) ? operator : "EQ",
                value:
                  sourceItem.value === undefined || sourceItem.value === null
                    ? ""
                    : Array.isArray(sourceItem.value)
                      ? sourceItem.value.join(",")
                      : String(sourceItem.value),
              };
            })
          : [createEmptyConditionItem()],
    };
  }

  function parseDocumentSteps(raw: unknown): ApprovalDesignerStep[] {
    if (!Array.isArray(raw)) {
      return [];
    }
    return raw
      .map((item, index) => parseDocumentStep(item, index))
      .filter((item): item is ApprovalDesignerStep => item !== null);
  }

  function parseDocumentStep(raw: unknown, index: number): ApprovalDesignerStep | null {
    if (!raw || typeof raw !== "object") {
      return null;
    }
    const source = raw as Record<string, unknown>;
    const type = String(source.type ?? "");
    const id = String(source.id ?? createDesignerId(type || "step"));
    const name = String(source.name ?? "未命名节点");
    if (type === "approval") {
      return {
        id,
        type: "approval",
        name,
        approvalMode: source.approvalMode === "ALL" ? "ALL" : "ANY_ONE",
        assigneeRule: parseRule(source.assigneeRule, DEFAULT_RULE),
        actions: {
          allowTransfer:
            typeof (source.actions as { allowTransfer?: unknown } | undefined)?.allowTransfer === "boolean"
              ? Boolean((source.actions as { allowTransfer?: boolean }).allowTransfer)
              : true,
          allowReject:
            typeof (source.actions as { allowReject?: unknown } | undefined)?.allowReject === "boolean"
              ? Boolean((source.actions as { allowReject?: boolean }).allowReject)
              : true,
          autoApproveWhenSubmitterIsApprover:
            typeof (source.actions as { autoApproveWhenSubmitterIsApprover?: unknown } | undefined)
              ?.autoApproveWhenSubmitterIsApprover === "boolean"
              ? Boolean(
                  (source.actions as { autoApproveWhenSubmitterIsApprover?: boolean })
                    .autoApproveWhenSubmitterIsApprover,
                )
              : false,
        },
      };
    }
    if (type === "cc") {
      return {
        id,
        type: "cc",
        name,
        ccRule: parseRule(source.ccRule, DEFAULT_END_RULE),
      };
    }
    if (type === "condition") {
      const branches = Array.isArray(source.branches)
        ? source.branches
            .map((branch, branchIndex) => {
              if (!branch || typeof branch !== "object") {
                return null;
              }
              const branchSource = branch as Record<string, unknown>;
              const isDefault = Boolean(branchSource.isDefault);
              return {
                id: String(branchSource.id ?? createDesignerId("branch")),
                name: String(
                  branchSource.name ??
                    (isDefault ? "其他情况" : `条件分支 ${branchIndex + 1}`),
                ),
                priority:
                  typeof branchSource.priority === "number"
                    ? branchSource.priority
                    : branchIndex + 1,
                isDefault,
                conditionGroup: isDefault
                  ? createEmptyConditionGroup()
                  : parseConditionGroup(branchSource.conditionGroup),
                steps: parseDocumentSteps(branchSource.steps),
              } satisfies ApprovalDesignerConditionBranch;
            })
            .filter((branch): branch is ApprovalDesignerConditionBranch => branch !== null)
        : [];
      return {
        id,
        type: "condition",
        name,
        branches:
          branches.length > 0
            ? branches
            : [
                createConditionBranch(`条件分支 ${index + 1}`, 1, false),
                createConditionBranch("其他情况", 2, true),
              ],
      };
    }
    return null;
  }

  function parseDesignerState(raw: unknown) {
    if (!raw || typeof raw !== "object") {
      return null;
    }
    const source = raw as Record<string, unknown>;
    return {
      start: {
        id: "start" as const,
        name: String(
          (source.start as Record<string, unknown> | undefined)?.name ?? "提交",
        ),
        submitterScope: "ALL" as const,
      },
      steps: parseDocumentSteps(source.steps),
      end: {
        id: "end" as const,
        name: String(
          (source.end as Record<string, unknown> | undefined)?.name ?? "结束",
        ),
        ccRule: parseRule(
          (source.end as Record<string, unknown> | undefined)?.ccRule,
          DEFAULT_END_RULE,
        ),
      },
      variables: Array.isArray(source.variables)
        ? source.variables.map((item) => parseVariable((item ?? {}) as Record<string, unknown>))
        : [],
      settings: {
        allowCancelByApplicant:
          (source.settings as Record<string, unknown> | undefined)
            ?.allowCancelByApplicant !== false,
        rejectToApplicantOnly:
          (source.settings as Record<string, unknown> | undefined)
            ?.rejectToApplicantOnly !== false,
      },
    };
  }

  function parseStep(nodeKey: string): ApprovalDesignerStep | null {
    const node = nodeMap.get(nodeKey);
    if (!node) {
      return null;
    }
    const nodeType = String(node.type ?? "");
    if (nodeType === "approval") {
      return {
        id: nodeKey,
        type: "approval",
        name: String(node.name ?? "审批"),
        approvalMode: node.approvalMode === "ALL" ? "ALL" : "ANY_ONE",
        assigneeRule: parseRule(node.assigneeRule, DEFAULT_RULE),
        actions: {
          allowTransfer:
            typeof (node.actions as { allowTransfer?: unknown } | undefined)?.allowTransfer === "boolean"
              ? Boolean((node.actions as { allowTransfer?: boolean }).allowTransfer)
              : true,
          allowReject:
            typeof (node.actions as { allowReject?: unknown } | undefined)?.allowReject === "boolean"
              ? Boolean((node.actions as { allowReject?: boolean }).allowReject)
              : true,
          autoApproveWhenSubmitterIsApprover:
            typeof (node.actions as { autoApproveWhenSubmitterIsApprover?: unknown } | undefined)
              ?.autoApproveWhenSubmitterIsApprover === "boolean"
              ? Boolean(
                  (node.actions as { autoApproveWhenSubmitterIsApprover?: boolean })
                    .autoApproveWhenSubmitterIsApprover,
                )
              : false,
        },
      };
    }
    if (nodeType === "cc") {
      return {
        id: nodeKey,
        type: "cc",
        name: String(node.name ?? "抄送"),
        ccRule: parseRule(node.ccRule, DEFAULT_END_RULE),
      };
    }
    if (nodeType === "condition") {
      const branches = Array.isArray(node.branches) ? node.branches : [];
      return {
        id: nodeKey,
        type: "condition",
        name: String(node.name ?? "条件分支"),
        branches:
          branches.length > 0
            ? branches.map((branch, index) => {
                const branchData = (branch ?? {}) as Record<string, unknown>;
                const targetNodeKey = String(branchData.targetNodeKey ?? "");
                return {
                  id: String(branchData.branchKey ?? createDesignerId("branch")),
                  name: String(branchData.name ?? `条件分支 ${index + 1}`),
                  priority: index + 1,
                  isDefault: Boolean(branchData.isDefault),
                  conditionGroup: Boolean(branchData.isDefault)
                    ? createEmptyConditionGroup()
                    : parseConditionGroup(branchData.conditionGroup),
                  steps: parseLinearChain(targetNodeKey),
                } satisfies ApprovalDesignerConditionBranch;
              })
            : [
                createConditionBranch("条件分支 1", 1, false),
                createConditionBranch("其他情况", 2, true),
              ],
      };
    }
    return null;
  }

  function parseLinearChain(startKey: string): ApprovalDesignerStep[] {
    const result: ApprovalDesignerStep[] = [];
    const visited = new Set<string>();
    let currentKey = startKey;
    while (currentKey && !visited.has(currentKey) && !endNodeKeys.has(currentKey)) {
      visited.add(currentKey);
      const step = parseStep(currentKey);
      if (!step) {
        break;
      }
      result.push(step);
      const nextKeys = edgeMap.get(currentKey) ?? [];
      if (step.type === "condition") {
        break;
      }
      currentKey = nextKeys[0] ?? "";
    }
    return result;
  }

  const rootTargets = edgeMap.get(String(startNode.key ?? "")) ?? [];
  const steps = rootTargets.length > 0 ? parseLinearChain(rootTargets[0]) : [];

  const endNode =
    nodes.find((node) => node.type === "end") ??
    ({ key: "end_1", name: "结束", type: "end" } as Record<string, unknown>);

  const variables = Array.isArray(version?.variablesSchema)
    ? (version?.variablesSchema ?? []).map(parseVariable)
    : Array.isArray(dslJson.variables)
      ? dslJson.variables.map(parseVariable)
      : [];
  const designerState = parseDesignerState(existingMeta.designerState);
  const mergedMeta = {
    ...existingMeta,
    layout: {
      ...existingLayout,
      ...extractedLayout,
    },
  };

  if (designerState) {
    return {
      start: designerState.start,
      steps: designerState.steps,
      end: designerState.end,
      variables: designerState.variables,
      settings: designerState.settings,
      meta: mergedMeta,
    };
  }

  return {
    start: {
      id: "start",
      name: String(startNode.name ?? "提交"),
      submitterScope: "ALL",
    },
    steps,
    end: {
      id: "end",
      name: String(endNode.name ?? "结束"),
      ccRule: parseRule(endNode.ccRule, DEFAULT_END_RULE),
    },
    variables,
    settings: {
      allowCancelByApplicant: dslJson.settings?.allowCancelByApplicant !== false,
      rejectToApplicantOnly: dslJson.settings?.rejectToApplicantOnly !== false,
    },
    meta: mergedMeta,
  };
}

/**
 * Convert one designer document back to the backend DSL structure.
 */
export function serializeDesignerDocument(document: ApprovalDesignerDocument) {
  const nodes: Array<Record<string, unknown>> = [];
  const edges: Array<Record<string, unknown>> = [];
  let cursorX = 240;
  const baseY = 120;

  const startKey = "start_1";
  const endKey = "end_1";

  nodes.push({
    key: startKey,
    type: "start",
    name: document.start.name,
    x: 80,
    y: baseY,
  });

  const rootTarget = serializeSteps(document.steps, startKey, cursorX, baseY);
  cursorX = rootTarget.nextX;

  const serializedEnd = {
    key: endKey,
    type: "end",
    name: document.end.name,
    ccRule: serializeRule(document.end.ccRule),
    x: cursorX,
    y: baseY,
  };
  nodes.push(serializedEnd);

  if (!rootTarget.firstKey) {
    edges.push({ source: startKey, target: endKey });
  }

  rootTarget.pendingExits.forEach((exitKey) => {
    edges.push({ source: exitKey, target: endKey });
  });

  return {
    meta: {
      ...document.meta,
      designerState: serializeDesignerState(document),
    },
    nodes,
    edges,
    variables: document.variables,
    settings: document.settings,
  };

  function serializeSteps(
    steps: ApprovalDesignerStep[],
    previousSourceKey: string,
    startX: number,
    startY: number,
  ): {
    firstKey?: string;
    pendingExits: string[];
    nextX: number;
  } {
    let nextX = startX;
    let firstKey: string | undefined;
    let pendingExits = [previousSourceKey];

    steps.forEach((step) => {
      if (!firstKey) {
        firstKey = step.id;
      }

      if (step.type === "condition") {
        const conditionNode = {
          key: step.id,
          type: "condition",
          name: step.name,
          branches: step.branches.map((branch) => ({
            branchKey: branch.id,
            name: branch.name,
            isDefault: branch.isDefault,
            conditionGroup: branch.isDefault
              ? undefined
              : serializeConditionGroup(branch.conditionGroup),
            targetNodeKey:
              branch.steps[0]?.id ?? `${step.id}_${branch.id}_end_placeholder`,
          })),
          x: nextX,
          y: startY,
        };
        nodes.push(conditionNode);
        pendingExits.forEach((sourceKey) => {
          edges.push({ source: sourceKey, target: step.id });
        });
        const branchExitKeys: string[] = [];
        let branchCursorX = nextX + 220;
        step.branches.forEach((branch, branchIndex) => {
          const branchY = startY + (branchIndex - Math.floor(step.branches.length / 2)) * 180;
          if (branch.steps.length === 0) {
            branchExitKeys.push(step.id);
            return;
          }
          const branchResult = serializeSteps(branch.steps, step.id, branchCursorX, branchY);
          branchExitKeys.push(...branchResult.pendingExits);
          branchCursorX = Math.max(branchCursorX, branchResult.nextX);
        });
        pendingExits = branchExitKeys.length > 0 ? branchExitKeys : [step.id];
        nextX = Math.max(nextX + 220, branchCursorX);
        return;
      }

      const nodePayload =
        step.type === "approval"
          ? {
              key: step.id,
              type: "approval",
              name: step.name,
              approvalMode: step.approvalMode,
              assigneeRule: serializeRule(step.assigneeRule),
              actions: {
                allowTransfer: step.actions.allowTransfer,
                allowReject: step.actions.allowReject,
                autoApproveWhenSubmitterIsApprover:
                  step.actions.autoApproveWhenSubmitterIsApprover,
              },
              x: nextX,
              y: startY,
            }
          : {
              key: step.id,
              type: "cc",
              name: step.name,
              ccRule: serializeRule(step.ccRule),
              x: nextX,
              y: startY,
            };

      nodes.push(nodePayload);
      pendingExits.forEach((sourceKey) => {
        edges.push({ source: sourceKey, target: step.id });
      });
      pendingExits = [step.id];
      nextX += 220;
    });

    return { firstKey, pendingExits, nextX };
  }
}

function serializeDesignerState(document: ApprovalDesignerDocument) {
  return {
    start: {
      name: document.start.name,
    },
    steps: document.steps.map(serializeDocumentStep),
    end: {
      name: document.end.name,
      ccRule: serializeRule(document.end.ccRule),
    },
    variables: document.variables.map((item) => ({
      field: item.field,
      label: item.label,
      type: item.type,
      required: Boolean(item.required),
    })),
    settings: {
      allowCancelByApplicant: document.settings.allowCancelByApplicant,
      rejectToApplicantOnly: document.settings.rejectToApplicantOnly,
    },
  };
}

function serializeDocumentStep(step: ApprovalDesignerStep): Record<string, unknown> {
  if (step.type === "approval") {
    return {
      id: step.id,
      type: step.type,
      name: step.name,
      approvalMode: step.approvalMode,
      assigneeRule: serializeRule(step.assigneeRule),
      actions: {
        allowTransfer: step.actions.allowTransfer,
        allowReject: step.actions.allowReject,
        autoApproveWhenSubmitterIsApprover:
          step.actions.autoApproveWhenSubmitterIsApprover,
      },
    };
  }
  if (step.type === "cc") {
    return {
      id: step.id,
      type: step.type,
      name: step.name,
      ccRule: serializeRule(step.ccRule),
    };
  }
  return {
    id: step.id,
    type: step.type,
    name: step.name,
    branches: step.branches.map((branch) => ({
      id: branch.id,
      name: branch.name,
      priority: branch.priority,
      isDefault: branch.isDefault,
      conditionGroup: branch.isDefault
        ? undefined
        : serializeConditionGroup(branch.conditionGroup),
      steps: branch.steps.map(serializeDocumentStep),
    })),
  };
}

/**
 * Create one designer id.
 */
export function createDesignerId(prefix: string) {
  return `${prefix}_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-4)}`;
}

function parseVariable(raw: Record<string, unknown>): ApprovalDesignerVariable {
  return {
    field: String(raw.field ?? ""),
    label: String(raw.label ?? raw.field ?? ""),
    type: String(raw.type ?? "string"),
    required: Boolean(raw.required),
  };
}

function createConditionBranch(
  name: string,
  priority: number,
  isDefault: boolean,
): ApprovalDesignerConditionBranch {
  return {
    id: createDesignerId("branch"),
    name,
    priority,
    isDefault,
    conditionGroup: createEmptyConditionGroup(),
    steps: isDefault ? [createApprovalStep("审批")] : [createApprovalStep("审批")],
  };
}

function serializeRule(rule: DesignerRule) {
  return {
    type: rule.type,
    userIds: rule.userIds,
    roleCodes: rule.roleCodes,
  };
}

function serializeConditionGroup(group: ApprovalDesignerConditionGroup) {
  return {
    logic: group.logic,
    items: group.items
      .filter((item) => item.field.trim())
      .map((item) => ({
        field: item.field.trim(),
        operator: item.operator,
        value: parseConditionValue(item.value, item.operator),
      })),
  };
}

function parseConditionValue(value: string, operator: ConditionOperator) {
  if (operator === "IN" || operator === "NOT_IN") {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }
  const numericValue = Number(value);
  if (value !== "" && !Number.isNaN(numericValue) && /^-?\d+(\.\d+)?$/.test(value)) {
    return numericValue;
  }
  return value;
}
