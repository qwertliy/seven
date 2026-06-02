export type RuleType = "USER" | "ROLE" | "DIRECT_MANAGER" | "DEPT_LEADER";

export type ApprovalMode = "ANY_ONE" | "ALL";

export type ConditionLogic = "AND" | "OR";

export type ConditionOperator =
  | "EQ"
  | "NE"
  | "GT"
  | "GTE"
  | "LT"
  | "LTE"
  | "IN"
  | "NOT_IN"
  | "CONTAINS"
  | "NOT_CONTAINS";

export type DesignerRule = {
  type: RuleType;
  userIds: number[];
  roleCodes: string[];
};

export type DesignerConditionItem = {
  id: string;
  field: string;
  operator: ConditionOperator;
  value: string;
};

export type DesignerConditionGroup = {
  logic: ConditionLogic;
  items: DesignerConditionItem[];
};

export type ApprovalDesignerConditionGroup = DesignerConditionGroup;

export type ApprovalDesignerStepBase = {
  id: string;
  name: string;
};

export type ApprovalDesignerApprovalStep = ApprovalDesignerStepBase & {
  type: "approval";
  approvalMode: ApprovalMode;
  assigneeRule: DesignerRule;
  actions: {
    allowTransfer: boolean;
    allowReject: boolean;
    autoApproveWhenSubmitterIsApprover: boolean;
  };
};

export type ApprovalDesignerCcStep = ApprovalDesignerStepBase & {
  type: "cc";
  ccRule: DesignerRule;
};

export type ApprovalDesignerConditionBranch = {
  id: string;
  name: string;
  priority: number;
  isDefault: boolean;
  conditionGroup: DesignerConditionGroup;
  steps: ApprovalDesignerStep[];
};

export type ApprovalDesignerConditionStep = ApprovalDesignerStepBase & {
  type: "condition";
  branches: ApprovalDesignerConditionBranch[];
};

export type ApprovalDesignerStep =
  | ApprovalDesignerApprovalStep
  | ApprovalDesignerCcStep
  | ApprovalDesignerConditionStep;

export type ApprovalDesignerStart = {
  id: "start";
  name: string;
  submitterScope: "ALL";
};

export type ApprovalDesignerEnd = {
  id: "end";
  name: string;
  ccRule: DesignerRule;
};

export type ApprovalDesignerVariable = {
  field: string;
  label: string;
  type: string;
  required?: boolean;
};

export type ApprovalDesignerDocument = {
  start: ApprovalDesignerStart;
  steps: ApprovalDesignerStep[];
  end: ApprovalDesignerEnd;
  variables: ApprovalDesignerVariable[];
  settings: {
    allowCancelByApplicant: boolean;
    rejectToApplicantOnly: boolean;
  };
  meta: Record<string, unknown>;
};

export type ApprovalDesignerSelection =
  | { kind: "start"; id: "start" }
  | { kind: "end"; id: "end" }
  | { kind: "step"; id: string }
  | { kind: "branch"; id: string; parentStepId: string };
