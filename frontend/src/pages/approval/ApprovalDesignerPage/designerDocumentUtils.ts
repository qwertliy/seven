import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerDocument,
  ApprovalDesignerSelection,
  ApprovalDesignerStep,
} from "./designerTypes";

/**
 * Insert one step into the root or a branch.
 */
export function insertStep(
  document: ApprovalDesignerDocument,
  parent:
    | { kind: "root"; index: number }
    | { kind: "branch"; branchId: string; index: number },
  step: ApprovalDesignerStep,
): ApprovalDesignerDocument {
  if (parent.kind === "root") {
    return {
      ...document,
      steps: insertAt(document.steps, parent.index, step),
    };
  }
  return {
    ...document,
    steps: document.steps.map((item) =>
      updateBranchInStep(item, parent.branchId, (branch) => ({
        ...branch,
        steps: insertAt(branch.steps, parent.index, step),
      })),
    ),
  };
}

/**
 * Remove one step by id.
 */
export function removeStep(
  document: ApprovalDesignerDocument,
  stepId: string,
): ApprovalDesignerDocument {
  return {
    ...document,
    steps: removeStepFromList(document.steps, stepId),
  };
}

/**
 * Update one step by id.
 */
export function updateStep(
  document: ApprovalDesignerDocument,
  stepId: string,
  updater: (step: ApprovalDesignerStep) => ApprovalDesignerStep,
): ApprovalDesignerDocument {
  return {
    ...document,
    steps: updateStepList(document.steps, stepId, updater),
  };
}

/**
 * Add one branch into the target condition step.
 */
export function addBranch(
  document: ApprovalDesignerDocument,
  parentStepId: string,
  branch: ApprovalDesignerConditionBranch,
): ApprovalDesignerDocument {
  return updateStep(document, parentStepId, (step) => {
    if (step.type !== "condition") {
      return step;
    }
    const branches = step.branches
      .filter((item) => !item.isDefault)
      .concat(branch)
      .concat(step.branches.filter((item) => item.isDefault));
    return {
      ...step,
      branches: normalizeBranchPriority(branches),
    };
  });
}

/**
 * Update one branch by id.
 */
export function updateBranch(
  document: ApprovalDesignerDocument,
  branchId: string,
  updater: (branch: ApprovalDesignerConditionBranch) => ApprovalDesignerConditionBranch,
): ApprovalDesignerDocument {
  return {
    ...document,
    steps: document.steps.map((item) =>
      updateBranchInStep(item, branchId, updater),
    ),
  };
}

/**
 * Remove one branch by id.
 */
export function removeBranch(
  document: ApprovalDesignerDocument,
  parentStepId: string,
  branchId: string,
): ApprovalDesignerDocument {
  return updateStep(document, parentStepId, (step) => {
    if (step.type !== "condition") {
      return step;
    }
    const remaining = step.branches.filter((branch) => branch.id !== branchId);
    return {
      ...step,
      branches: normalizeBranchPriority(remaining),
    };
  });
}

/**
 * Move one branch left or right.
 */
export function moveBranch(
  document: ApprovalDesignerDocument,
  parentStepId: string,
  branchId: string,
  offset: -1 | 1,
): ApprovalDesignerDocument {
  return updateStep(document, parentStepId, (step) => {
    if (step.type !== "condition") {
      return step;
    }
    const branches = [...step.branches];
    const index = branches.findIndex((branch) => branch.id === branchId);
    const targetIndex = index + offset;
    if (index < 0 || targetIndex < 0 || targetIndex >= branches.length) {
      return step;
    }
    const current = branches[index];
    const target = branches[targetIndex];
    if (current.isDefault || target.isDefault) {
      return step;
    }
    branches[index] = target;
    branches[targetIndex] = current;
    return {
      ...step,
      branches: normalizeBranchPriority(branches),
    };
  });
}

/**
 * Resolve one selected step or branch entity.
 */
export function resolveSelectionEntity(
  document: ApprovalDesignerDocument,
  selection: ApprovalDesignerSelection | null,
) {
  if (!selection) {
    return null;
  }
  if (selection.kind === "start") {
    return document.start;
  }
  if (selection.kind === "end") {
    return document.end;
  }
  if (selection.kind === "step") {
    return findStep(document.steps, selection.id);
  }
  return findBranch(document.steps, selection.id);
}

function findStep(
  steps: ApprovalDesignerStep[],
  stepId: string,
): ApprovalDesignerStep | null {
  for (const step of steps) {
    if (step.id === stepId) {
      return step;
    }
    if (step.type === "condition") {
      for (const branch of step.branches) {
        const branchStep = findStep(branch.steps, stepId);
        if (branchStep) {
          return branchStep;
        }
      }
    }
  }
  return null;
}

function findBranch(
  steps: ApprovalDesignerStep[],
  branchId: string,
): ApprovalDesignerConditionBranch | null {
  for (const step of steps) {
    if (step.type !== "condition") {
      continue;
    }
    const branch = step.branches.find((item) => item.id === branchId);
    if (branch) {
      return branch;
    }
    for (const child of step.branches) {
      const nested = findBranch(child.steps, branchId);
      if (nested) {
        return nested;
      }
    }
  }
  return null;
}

function insertAt<T>(items: T[], index: number, value: T): T[] {
  return [...items.slice(0, index), value, ...items.slice(index)];
}

/**
 * Count one step's index within its parent collection.
 */
export function getStepLocation(
  document: ApprovalDesignerDocument,
  stepId: string,
):
  | { kind: "root"; index: number }
  | { kind: "branch"; branchId: string; index: number }
  | null {
  const rootIndex = document.steps.findIndex((step) => step.id === stepId);
  if (rootIndex >= 0) {
    return { kind: "root", index: rootIndex };
  }
  return findStepLocationInBranches(document.steps, stepId);
}

function removeStepFromList(
  steps: ApprovalDesignerStep[],
  stepId: string,
): ApprovalDesignerStep[] {
  return steps
    .filter((step) => step.id !== stepId)
    .map((step) => {
      if (step.type !== "condition") {
        return step;
      }
      return {
        ...step,
        branches: step.branches.map((branch) => ({
          ...branch,
          steps: removeStepFromList(branch.steps, stepId),
        })),
      };
    });
}

function findStepLocationInBranches(
  steps: ApprovalDesignerStep[],
  stepId: string,
):
  | { kind: "branch"; branchId: string; index: number }
  | null {
  for (const step of steps) {
    if (step.type !== "condition") {
      continue;
    }
    for (const branch of step.branches) {
      const index = branch.steps.findIndex((child) => child.id === stepId);
      if (index >= 0) {
        return { kind: "branch", branchId: branch.id, index };
      }
      const nested = findStepLocationInBranches(branch.steps, stepId);
      if (nested) {
        return nested;
      }
    }
  }
  return null;
}

function updateStepList(
  steps: ApprovalDesignerStep[],
  stepId: string,
  updater: (step: ApprovalDesignerStep) => ApprovalDesignerStep,
): ApprovalDesignerStep[] {
  return steps.map((step) => {
    if (step.id === stepId) {
      return updater(step);
    }
    if (step.type !== "condition") {
      return step;
    }
    return {
      ...step,
      branches: step.branches.map((branch) => ({
        ...branch,
        steps: updateStepList(branch.steps, stepId, updater),
      })),
    };
  });
}

function updateBranchInStep(
  step: ApprovalDesignerStep,
  branchId: string,
  updater: (branch: ApprovalDesignerConditionBranch) => ApprovalDesignerConditionBranch,
): ApprovalDesignerStep {
  if (step.type !== "condition") {
    return step;
  }
  return {
    ...step,
    branches: step.branches.map((branch) => {
      if (branch.id === branchId) {
        return updater(branch);
      }
      return {
        ...branch,
        steps: branch.steps.map((child) => updateBranchInStep(child, branchId, updater)),
      };
    }),
  };
}

function normalizeBranchPriority(branches: ApprovalDesignerConditionBranch[]) {
  const normalBranches = branches.filter((item) => !item.isDefault);
  const defaultBranches = branches.filter((item) => item.isDefault);
  return [...normalBranches, ...defaultBranches].map((branch, index) => ({
    ...branch,
    priority: index + 1,
  }));
}
