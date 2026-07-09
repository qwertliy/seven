import { type ReactNode } from "react";
import { Button, Input, Switch } from "antd";
import PermissionControl from "@/components/auth/PermissionControl";
import DepartmentTreeSelect from "@/components/DepartmentTreeSelect";
import Select from "@/components/Select";
import type { RoleListItem, UserListItem } from "@/api/auth";
import type {
  ApprovalDesignerConditionBranch,
  ApprovalDesignerDocument,
  ApprovalDesignerSelection,
  ApprovalDesignerStep,
  ApprovalDesignerVariable,
  ConditionOperator,
  DesignerConditionItem,
  DesignerRule,
  RuleType,
} from "../../designerTypes";

type DesignerConfigPanelProps = {
  document: ApprovalDesignerDocument;
  selection: ApprovalDesignerSelection | null;
  selectedEntity: unknown;
  users: UserListItem[];
  roles: RoleListItem[];
  onUpdateStart: (patch: Partial<ApprovalDesignerDocument["start"]>) => void;
  onUpdateEnd: (patch: Partial<ApprovalDesignerDocument["end"]>) => void;
  onUpdateStep: (
    stepId: string,
    updater: (step: ApprovalDesignerStep) => ApprovalDesignerStep
  ) => void;
  onUpdateBranch: (
    branchId: string,
    updater: (
      branch: ApprovalDesignerConditionBranch
    ) => ApprovalDesignerConditionBranch
  ) => void;
  onAddBranch: (parentStepId: string) => void;
  onMoveBranch: (
    parentStepId: string,
    branchId: string,
    offset: -1 | 1
  ) => void;
};

type ConditionFieldMeta = {
  value: string;
  label: string;
  type:
    | "string"
    | "number"
    | "date"
    | "boolean"
    | "user"
    | "department"
    | "role";
};

type ConditionValueKind = "scalar" | "user" | "department" | "role";

const RULE_TYPE_OPTIONS = [
  { value: "DIRECT_MANAGER", label: "直属上级" },
  { value: "DEPT_LEADER", label: "部门负责人" },
  { value: "USER", label: "指定成员" },
  { value: "ROLE", label: "指定角色" },
];

const APPROVAL_MODE_OPTIONS = [
  { value: "ANY_ONE", label: "任一审批人通过" },
  { value: "ALL", label: "所有审批人通过" },
];

const OPERATOR_OPTIONS: Array<{ value: ConditionOperator; label: string }> = [
  { value: "EQ", label: "等于" },
  { value: "NE", label: "不等于" },
  { value: "GT", label: "大于" },
  { value: "GTE", label: "大于等于" },
  { value: "LT", label: "小于" },
  { value: "LTE", label: "小于等于" },
  { value: "CONTAINS", label: "包含" },
  { value: "NOT_CONTAINS", label: "不包含" },
  { value: "IN", label: "属于" },
  { value: "NOT_IN", label: "不属于" },
];

/**
 * Render the right-side property panel for the approval designer.
 */
function DesignerConfigPanel({
  document,
  selection,
  selectedEntity,
  users,
  roles,
  onUpdateStart,
  onUpdateEnd,
  onUpdateStep,
  onUpdateBranch,
  onAddBranch,
  onMoveBranch,
}: DesignerConfigPanelProps) {
  const userOptions = users.map((user) => ({
    value: user.id,
    label: user.realName,
  }));
  const roleOptions = roles.map((role) => ({
    value: role.code,
    label: role.name,
  }));

  if (!selection || !selectedEntity) {
    return (
      <div className="rounded-[28px] border border-slate-200 bg-white p-5 shadow-sm">
        <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
          节点配置
        </div>
        <div className="mt-4 rounded-[20px] border border-dashed border-slate-200 bg-slate-50 px-4 py-10 text-sm leading-7 text-slate-500">
          请选择左侧的开始节点、审批节点、条件分支或结束节点进行配置。
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-[28px] border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
          节点配置
        </div>
        <div className="rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-600">
          {selection.kind === "branch"
            ? "条件分支"
            : selection.kind === "step"
            ? "流程节点"
            : selection.kind === "start"
            ? "开始节点"
            : "结束节点"}
        </div>
      </div>

      <div className="mt-4 space-y-5">
        {selection.kind === "start" ? (
          <Section title="开始节点">
            <Field label="节点名称">
              <Input
                value={
                  (selectedEntity as ApprovalDesignerDocument["start"]).name
                }
                onChange={(event) =>
                  onUpdateStart({ name: event.target.value })
                }
              />
            </Field>
            <Field label="提交范围">
              <div className="rounded-2xl bg-slate-50 px-3 py-3 text-sm text-slate-500">
                当前默认全员可提交。后续如需限制提交人范围，可以继续扩展到角色/部门维度。
              </div>
            </Field>
          </Section>
        ) : null}

        {selection.kind === "end" ? (
          <Section title="结束节点">
            <Field label="节点名称">
              <Input
                value={(selectedEntity as ApprovalDesignerDocument["end"]).name}
                onChange={(event) => onUpdateEnd({ name: event.target.value })}
              />
            </Field>
            <RuleEditor
              label="抄送设置"
              rule={(selectedEntity as ApprovalDesignerDocument["end"]).ccRule}
              userOptions={userOptions}
              roleOptions={roleOptions}
              onChange={(rule) => onUpdateEnd({ ccRule: rule })}
            />
          </Section>
        ) : null}

        {selection.kind === "step" ? (
          <StepEditor
            step={selectedEntity as ApprovalDesignerStep}
            userOptions={userOptions}
            roleOptions={roleOptions}
            onUpdate={(updater) => onUpdateStep(selection.id, updater)}
            onAddBranch={() => onAddBranch(selection.id)}
          />
        ) : null}

        {selection.kind === "branch" ? (
          <BranchEditor
            branch={selectedEntity as ApprovalDesignerConditionBranch}
            users={users}
            roles={roles}
            variables={document.variables}
            onUpdate={(updater) => onUpdateBranch(selection.id, updater)}
            onMoveLeft={() =>
              onMoveBranch(selection.parentStepId, selection.id, -1)
            }
            onMoveRight={() =>
              onMoveBranch(selection.parentStepId, selection.id, 1)
            }
          />
        ) : null}
      </div>
    </div>
  );
}

function StepEditor({
  step,
  userOptions,
  roleOptions,
  onUpdate,
  onAddBranch,
}: {
  step: ApprovalDesignerStep;
  userOptions: Array<{ value: number; label: string }>;
  roleOptions: Array<{ value: string; label: string }>;
  onUpdate: (
    updater: (step: ApprovalDesignerStep) => ApprovalDesignerStep
  ) => void;
  onAddBranch: () => void;
}) {
  if (step.type === "approval") {
    const approvalStep = step;
    return (
      <Section title="审批节点">
        <Field label="节点名称">
          <Input
            value={approvalStep.name}
            onChange={(event) =>
              onUpdate((current) => ({ ...current, name: event.target.value }))
            }
          />
        </Field>
        <Field label="审批方式">
          <Select
            className="w-full"
            searchMode="off"
            value={approvalStep.approvalMode}
            options={APPROVAL_MODE_OPTIONS}
            onChange={(value) =>
              onUpdate((current) => ({ ...current, approvalMode: value }))
            }
          />
        </Field>
        <RuleEditor
          label="审批人设置"
          rule={approvalStep.assigneeRule}
          userOptions={userOptions}
          roleOptions={roleOptions}
          onChange={(rule) =>
            onUpdate((current) => ({ ...current, assigneeRule: rule }))
          }
        />
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          <ToggleField
            label="允许转交"
            checked={approvalStep.actions.allowTransfer}
            onChange={(checked) =>
              onUpdate((current) =>
                current.type === "approval"
                  ? {
                      ...current,
                      actions: { ...current.actions, allowTransfer: checked },
                    }
                  : current
              )
            }
          />
          <ToggleField
            label="允许驳回"
            checked={approvalStep.actions.allowReject}
            onChange={(checked) =>
              onUpdate((current) =>
                current.type === "approval"
                  ? {
                      ...current,
                      actions: { ...current.actions, allowReject: checked },
                    }
                  : current
              )
            }
          />
        </div>
        <ToggleField
          label="提交人与审批人相同时自动通过"
          description="开启后，运行时解析到提交人本人作为本节点审批人时，会自动记录通过并继续按审批方式流转。"
          checked={approvalStep.actions.autoApproveWhenSubmitterIsApprover}
          onChange={(checked) =>
            onUpdate((current) =>
              current.type === "approval"
                ? {
                    ...current,
                    actions: {
                      ...current.actions,
                      autoApproveWhenSubmitterIsApprover: checked,
                    },
                  }
                : current
            )
          }
        />
      </Section>
    );
  }

  if (step.type === "cc") {
    return (
      <Section title="抄送节点">
        <Field label="节点名称">
          <Input
            value={step.name}
            onChange={(event) =>
              onUpdate((current) => ({ ...current, name: event.target.value }))
            }
          />
        </Field>
        <RuleEditor
          label="抄送对象"
          rule={step.ccRule}
          userOptions={userOptions}
          roleOptions={roleOptions}
          onChange={(rule) =>
            onUpdate((current) => ({ ...current, ccRule: rule }))
          }
        />
      </Section>
    );
  }

  return (
    <Section title="条件节点">
      <Field label="节点名称">
        <Input
          value={step.name}
          onChange={(event) =>
            onUpdate((current) => ({ ...current, name: event.target.value }))
          }
        />
      </Field>
      <div className="rounded-[18px] border border-slate-200 bg-slate-50 p-3">
        <div className="flex items-center justify-between">
          <div className="text-sm font-semibold text-slate-700">分支管理</div>
          <PermissionControl permission="approval:definition:update">
            <Button type="link" className="!px-0" onClick={onAddBranch}>
              + 添加条件分支
            </Button>
          </PermissionControl>
        </div>
        <div className="mt-3 space-y-2">
          {step.branches.map((branch) => (
            <div
              key={branch.id}
              className="rounded-2xl border border-white bg-white px-3 py-3 text-sm text-slate-600"
            >
              <div className="font-medium text-slate-800">{branch.name}</div>
              <div className="mt-1 text-xs text-slate-500">
                {branch.isDefault
                  ? "默认兜底分支"
                  : `优先级 ${branch.priority}，共 ${branch.steps.length} 个下游节点`}
              </div>
            </div>
          ))}
        </div>
      </div>
    </Section>
  );
}

function BranchEditor({
  branch,
  users,
  roles,
  variables,
  onUpdate,
  onMoveLeft,
  onMoveRight,
}: {
  branch: ApprovalDesignerConditionBranch;
  users: UserListItem[];
  roles: RoleListItem[];
  variables: ApprovalDesignerVariable[];
  onUpdate: (
    updater: (
      branch: ApprovalDesignerConditionBranch
    ) => ApprovalDesignerConditionBranch
  ) => void;
  onMoveLeft: () => void;
  onMoveRight: () => void;
}) {
  const fieldOptions: ConditionFieldMeta[] = variables.map((variable) => ({
    value: variable.field,
    label: `${variable.label} (${variable.field})`,
    type: mapVariableTypeToConditionType(variable.type),
  }));
  const builtInFieldOptions: ConditionFieldMeta[] = [
    { value: "applicantId", label: "提交人 (applicantId)", type: "user" },
    {
      value: "applicantRoleCodes",
      label: "提交人所属角色 (applicantRoleCodes)",
      type: "role",
    },
    {
      value: "applicantDepartmentId",
      label: "提交部门 (applicantDepartmentId)",
      type: "department",
    },
  ];
  const mergedFieldOptions = [...builtInFieldOptions, ...fieldOptions].filter(
    (option, index, source) =>
      source.findIndex((item) => item.value === option.value) === index
  );

  return (
    <Section title="条件分支">
      <Field label="分支名称">
        <Input
          value={branch.name}
          onChange={(event) =>
            onUpdate((current) => ({ ...current, name: event.target.value }))
          }
        />
      </Field>

      <PermissionControl permission="approval:definition:update">
        <div className="flex flex-wrap gap-2">
          <Button
            disabled={branch.isDefault}
            onClick={onMoveLeft}
            icon={<i className="bi bi-arrow-left" />}
          >
            左移优先级
          </Button>
          <Button
            disabled={branch.isDefault}
            onClick={onMoveRight}
            icon={<i className="bi bi-arrow-right" />}
          >
            右移优先级
          </Button>
        </div>
      </PermissionControl>

      {branch.isDefault ? (
        <div className="rounded-[18px] bg-slate-50 px-4 py-4 text-sm leading-7 text-slate-500">
          当前为默认分支，无需配置命中条件。当其他分支都不满足时，将流转到该分支。
        </div>
      ) : (
        <>
          <Field label="条件关系">
            <Select
              className="w-full"
              searchMode="off"
              value={branch.conditionGroup.logic}
              options={[
                { value: "AND", label: "满足全部条件" },
                { value: "OR", label: "满足任一条件" },
              ]}
              onChange={(value) =>
                onUpdate((current) => ({
                  ...current,
                  conditionGroup: { ...current.conditionGroup, logic: value },
                }))
              }
            />
          </Field>

          <div className="space-y-3">
            {branch.conditionGroup.items.map((item, index) => (
              <ConditionItemEditor
                key={item.id}
                item={item}
                index={index}
                fieldOptions={mergedFieldOptions}
                userOptions={users.map((user) => ({
                  value: user.id,
                  label: user.realName,
                }))}
                roleOptions={roles.map((role) => ({
                  value: role.code,
                  label: role.name,
                }))}
                onChange={(nextItem) =>
                  onUpdate((current) => ({
                    ...current,
                    conditionGroup: {
                      ...current.conditionGroup,
                      items: current.conditionGroup.items.map((entry) =>
                        entry.id === nextItem.id ? nextItem : entry
                      ),
                    },
                  }))
                }
                onDelete={() =>
                  onUpdate((current) => ({
                    ...current,
                    conditionGroup: {
                      ...current.conditionGroup,
                      items:
                        current.conditionGroup.items.length > 1
                          ? current.conditionGroup.items.filter(
                              (entry) => entry.id !== item.id
                            )
                          : current.conditionGroup.items,
                    },
                  }))
                }
              />
            ))}

            <PermissionControl permission="approval:definition:update">
              <Button
                type="dashed"
                block
                onClick={() =>
                  onUpdate((current) => ({
                    ...current,
                    conditionGroup: {
                      ...current.conditionGroup,
                      items: [
                        ...current.conditionGroup.items,
                        {
                          id: `condition_${Date.now()}`,
                          field: "",
                          operator: "EQ",
                          value: "",
                        },
                      ],
                    },
                  }))
                }
              >
                + 添加条件
              </Button>
            </PermissionControl>
          </div>
        </>
      )}
    </Section>
  );
}

function RuleEditor({
  label,
  rule,
  userOptions,
  roleOptions,
  onChange,
}: {
  label: string;
  rule: DesignerRule;
  userOptions: Array<{ value: number; label: string }>;
  roleOptions: Array<{ value: string; label: string }>;
  onChange: (rule: DesignerRule) => void;
}) {
  return (
    <div className="space-y-3! rounded-[18px] border border-slate-200 bg-slate-50 p-4">
      <div className="text-sm font-semibold text-slate-700">{label}</div>
      <Select
        className="w-full"
        searchMode="off"
        value={rule.type}
        options={RULE_TYPE_OPTIONS}
        onChange={(value) => {
          const nextType = value as RuleType;
          onChange({
            type: nextType,
            userIds: nextType === "USER" ? rule.userIds : [],
            roleCodes: nextType === "ROLE" ? rule.roleCodes : [],
          });
        }}
      />

      {rule.type === "USER" ? (
        <Select
          className="w-full"
          mode="multiple"
          value={rule.userIds}
          options={userOptions}
          placeholder="请选择成员"
          onChange={(value) => onChange({ ...rule, userIds: value })}
        />
      ) : null}

      {rule.type === "ROLE" ? (
        <Select
          className="w-full"
          mode="multiple"
          value={rule.roleCodes}
          options={roleOptions}
          placeholder="请选择角色"
          onChange={(value) => onChange({ ...rule, roleCodes: value })}
        />
      ) : null}

      {rule.type === "DIRECT_MANAGER" || rule.type === "DEPT_LEADER" ? (
        <div className="rounded-2xl bg-white px-3 py-3 text-xs leading-6 text-slate-500">
          该规则将在审批运行时根据提交人的组织关系自动解析审批人。
        </div>
      ) : null}
    </div>
  );
}

function ConditionItemEditor({
  item,
  index,
  fieldOptions,
  userOptions,
  roleOptions,
  onChange,
  onDelete,
}: {
  item: DesignerConditionItem;
  index: number;
  fieldOptions: ConditionFieldMeta[];
  userOptions: Array<{ value: number; label: string }>;
  roleOptions: Array<{ value: string; label: string }>;
  onChange: (item: DesignerConditionItem) => void;
  onDelete: () => void;
}) {
  const selectedFieldMeta = fieldOptions.find(
    (option) => option.value === item.field
  );
  const valueKind = resolveConditionValueKind(selectedFieldMeta?.type);
  const operatorOptions = getOperatorOptionsByFieldType(
    selectedFieldMeta?.type
  );
  const normalizedOperator = operatorOptions.some(
    (option) => option.value === item.operator
  )
    ? item.operator
    : operatorOptions[0]?.value ?? "EQ";
  const multiValue =
    normalizedOperator === "IN" || normalizedOperator === "NOT_IN";

  return (
    <div className="rounded-[18px] border border-slate-200 bg-slate-50 p-3">
      <div className="mb-3 flex items-center justify-between">
        <div className="text-sm font-medium text-slate-700">
          条件 {index + 1}
        </div>
        <PermissionControl permission="approval:definition:update">
          <Button type="text" danger onClick={onDelete}>
            删除
          </Button>
        </PermissionControl>
      </div>
      <div className="grid grid-cols-1 gap-3">
        <Select
          className="w-full"
          value={item.field || undefined}
          options={fieldOptions.map((option) => ({
            value: option.value,
            label: option.label,
          }))}
          placeholder="选择字段"
          onChange={(value) => {
            const nextFieldMeta = fieldOptions.find(
              (option) => option.value === value
            );
            const nextOperator =
              getOperatorOptionsByFieldType(nextFieldMeta?.type)[0]?.value ??
              "EQ";
            onChange({
              ...item,
              field: value,
              operator: nextOperator,
              value: "",
            });
          }}
        />
        <Select
          className="w-full"
          searchMode="off"
          value={normalizedOperator}
          options={operatorOptions}
          onChange={(value) =>
            onChange({
              ...item,
              operator: value as ConditionOperator,
              value: normalizeConditionEditorValue(
                item.value,
                value as ConditionOperator
              ),
            })
          }
        />
        <ConditionValueEditor
          item={{ ...item, operator: normalizedOperator }}
          fieldType={selectedFieldMeta?.type}
          valueKind={valueKind}
          userOptions={userOptions}
          roleOptions={roleOptions}
          onChange={(value) =>
            onChange({ ...item, operator: normalizedOperator, value })
          }
          multiple={multiValue}
        />
      </div>
    </div>
  );
}

function ConditionValueEditor({
  item,
  fieldType,
  valueKind,
  userOptions,
  roleOptions,
  onChange,
  multiple,
}: {
  item: DesignerConditionItem;
  fieldType?: ConditionFieldMeta["type"];
  valueKind: ConditionValueKind;
  userOptions: Array<{ value: number; label: string }>;
  roleOptions: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
  multiple: boolean;
}) {
  if (valueKind === "user") {
    const value = parseSelectValue(item.value, multiple);
    return (
      <Select
        className="w-full"
        mode={multiple ? "multiple" : undefined}
        value={value}
        options={userOptions}
        placeholder={multiple ? "请选择成员，可多选" : "请选择成员"}
        onChange={(value) => onChange(formatSelectValue(value))}
      />
    );
  }

  if (valueKind === "role") {
    const value = parseStringSelectValue(item.value, multiple);
    return (
      <Select
        className="w-full"
        mode={multiple ? "multiple" : undefined}
        value={value}
        options={roleOptions}
        placeholder={multiple ? "请选择角色，可多选" : "请选择角色"}
        onChange={(value) => onChange(formatSelectValue(value))}
      />
    );
  }

  if (valueKind === "department") {
    const value = parseSelectValue(item.value, multiple);
    return (
      <DepartmentTreeSelect
        className="w-full"
        multiple={multiple}
        value={value}
        placeholder={multiple ? "请选择部门，可多选" : "请选择部门"}
        onChange={(nextValue) => onChange(formatSelectValue(nextValue))}
      />
    );
  }

  if (fieldType === "boolean") {
    return (
      <Select
        className="w-full"
        searchMode="off"
        value={item.value || undefined}
        options={[
          { value: "true", label: "是" },
          { value: "false", label: "否" },
        ]}
        placeholder="请选择布尔值"
        onChange={(value) => onChange(String(value))}
      />
    );
  }

  return (
    <Input
      placeholder={multiple ? "比较值，多个值可用逗号分隔" : "请输入比较值"}
      value={item.value}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function resolveConditionValueKind(
  fieldType?: ConditionFieldMeta["type"]
): ConditionValueKind {
  if (fieldType === "user") {
    return "user";
  }
  if (fieldType === "role") {
    return "role";
  }
  if (fieldType === "department") {
    return "department";
  }
  return "scalar";
}

/**
 * Map one variable type to the condition field type used by the editor.
 */
function mapVariableTypeToConditionType(
  type: string
): ConditionFieldMeta["type"] {
  if (type === "number") {
    return "number";
  }
  if (type === "date") {
    return "date";
  }
  if (type === "boolean") {
    return "boolean";
  }
  return "string";
}

/**
 * Resolve operator options according to one field type.
 */
function getOperatorOptionsByFieldType(
  fieldType: ConditionFieldMeta["type"] | undefined
) {
  if (fieldType === "number" || fieldType === "date") {
    return OPERATOR_OPTIONS.filter((option) =>
      ["EQ", "NE", "GT", "GTE", "LT", "LTE", "IN", "NOT_IN"].includes(
        option.value
      )
    );
  }
  if (
    fieldType === "user" ||
    fieldType === "department" ||
    fieldType === "role"
  ) {
    return OPERATOR_OPTIONS.filter((option) =>
      ["EQ", "NE", "IN", "NOT_IN"].includes(option.value)
    );
  }
  if (fieldType === "boolean") {
    return OPERATOR_OPTIONS.filter((option) =>
      ["EQ", "NE"].includes(option.value)
    );
  }
  return OPERATOR_OPTIONS.filter((option) =>
    ["EQ", "NE", "CONTAINS", "NOT_CONTAINS", "IN", "NOT_IN"].includes(
      option.value
    )
  );
}

/**
 * Parse one stored comma-separated value into select-compatible value.
 */
function parseSelectValue(value: string, multiple: boolean) {
  if (multiple) {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean)
      .map((item) => Number(item))
      .filter((item) => !Number.isNaN(item));
  }
  if (!value) {
    return undefined;
  }
  const numericValue = Number(value);
  return Number.isNaN(numericValue) ? undefined : numericValue;
}

/**
 * Parse one stored comma-separated string value into select-compatible string values.
 */
function parseStringSelectValue(value: string, multiple: boolean) {
  if (multiple) {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return value || undefined;
}

/**
 * Convert one select value back to the string format used by the designer.
 */
function formatSelectValue(value: unknown) {
  if (Array.isArray(value)) {
    return value.map((item) => String(item)).join(",");
  }
  if (typeof value === "undefined" || value === null) {
    return "";
  }
  return String(value);
}

/**
 * Normalize one stored editor value after the operator changes.
 */
function normalizeConditionEditorValue(
  value: string,
  operator: ConditionOperator
) {
  if (operator === "IN" || operator === "NOT_IN") {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean)
      .join(",");
  }
  return (
    value
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean)[0] ?? ""
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-4">
      <div className="text-sm font-semibold text-slate-800">{title}</div>
      {children}
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-2">
      <div className="text-xs font-medium text-slate-500">{label}</div>
      {children}
    </div>
  );
}

function ToggleField({
  label,
  description,
  checked,
  onChange,
}: {
  label: string;
  description?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-4 rounded-[18px] border border-slate-200 px-4 py-3">
      <div className="min-w-0">
        <div className="text-sm text-slate-700">{label}</div>
        {description ? (
          <div className="mt-1 text-xs leading-5 text-slate-400">
            {description}
          </div>
        ) : null}
      </div>
      <Switch checked={checked} onChange={onChange} />
    </div>
  );
}

export default DesignerConfigPanel;
