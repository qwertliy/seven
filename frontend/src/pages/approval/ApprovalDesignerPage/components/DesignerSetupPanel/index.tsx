import type { ReactNode } from "react";
import { Button, Input, Switch } from "antd";
import type {
  ApprovalDefinitionItem,
  ApprovalDefinitionUpdatePayload,
} from "@/api/approval";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import type {
  ApprovalDesignerDocument,
  ApprovalDesignerVariable,
} from "../../designerTypes";

type DesignerSetupPanelProps = {
  tab: "basic" | "fields" | "settings";
  definition: ApprovalDefinitionItem | null;
  document: ApprovalDesignerDocument;
  onDefinitionChange: (patch: Partial<ApprovalDefinitionItem>) => void;
  onUpdateStart: (patch: Partial<ApprovalDesignerDocument["start"]>) => void;
  onUpdateEnd: (patch: Partial<ApprovalDesignerDocument["end"]>) => void;
  onVariablesChange: (variables: ApprovalDesignerVariable[]) => void;
  onSettingsChange: (
    patch: Partial<ApprovalDesignerDocument["settings"]>
  ) => void;
};

const VARIABLE_TYPE_OPTIONS = [
  { value: "string", label: "文本" },
  { value: "number", label: "数值" },
  { value: "enum", label: "枚举" },
  { value: "date", label: "日期" },
  { value: "boolean", label: "布尔" },
];

/**
 * Render the non-flow setup tabs for the approval designer.
 */
function DesignerSetupPanel({
  tab,
  definition,
  document,
  onDefinitionChange,
  onUpdateStart,
  onUpdateEnd,
  onVariablesChange,
  onSettingsChange,
}: DesignerSetupPanelProps) {
  if (tab === "basic") {
    return (
      <div className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
        <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
          基础信息
        </div>
        <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.2fr)_minmax(340px,0.8fr)]">
          <div className="space-y-5">
            <Section title="审批定义">
              <Field label="定义名称">
                <Input
                  value={definition?.name}
                  placeholder="请输入审批定义名称"
                  onChange={(event) =>
                    onDefinitionChange({ name: event.target.value })
                  }
                />
              </Field>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <Field label="定义编码">
                  <Input value={definition?.code} disabled />
                </Field>
                <Field label="业务类型">
                  <Input value={definition?.bizType} disabled />
                </Field>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <Field label="分类">
                  <Input
                    value={definition?.category}
                    placeholder="例如 crm / finance"
                    onChange={(event) =>
                      onDefinitionChange({ category: event.target.value })
                    }
                  />
                </Field>
                <Field label="当前状态">
                  <Input value={definition?.status} disabled />
                </Field>
              </div>
              <Field label="描述">
                <Input.TextArea
                  rows={4}
                  value={definition?.description}
                  placeholder="请输入审批定义描述"
                  onChange={(event) =>
                    onDefinitionChange({ description: event.target.value })
                  }
                />
              </Field>
            </Section>
          </div>

          <div className="space-y-5">
            <Section title="流程基础配置">
              <Field label="开始节点名称">
                <Input
                  value={document.start.name}
                  onChange={(event) =>
                    onUpdateStart({ name: event.target.value })
                  }
                />
              </Field>
              <Field label="结束节点名称">
                <Input
                  value={document.end.name}
                  onChange={(event) =>
                    onUpdateEnd({ name: event.target.value })
                  }
                />
              </Field>
              <div className="rounded-[20px] border border-slate-200 bg-slate-50 px-4 py-4 text-sm leading-7 text-slate-500">
                当前提交范围默认全员可提交。流程设计阶段可继续配置审批节点、抄送节点和条件分支。
              </div>
            </Section>

            <InfoCard
              title="保存说明"
              description="点击页面右上角保存时，会一并保存这里的基础信息、表单字段和流程设计内容。"
            />
          </div>
        </div>
      </div>
    );
  }

  if (tab === "fields") {
    return (
      <div className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
        <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
          表单字段
        </div>
        <div className="mt-2 text-sm text-slate-500">
          条件分支会基于这里定义的字段做判断，也可直接使用内置字段“提交人”和“提交部门”。
        </div>
        <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-3">
            {document.variables.map((variable, index) => (
              <VariableCard
                key={`${variable.field}-${index}`}
                variable={variable}
                onChange={(patch) =>
                  onVariablesChange(
                    document.variables.map((item, itemIndex) =>
                      itemIndex === index ? { ...item, ...patch } : item
                    )
                  )
                }
                onDelete={() =>
                  onVariablesChange(
                    document.variables.filter(
                      (_, itemIndex) => itemIndex !== index
                    )
                  )
                }
              />
            ))}

            <PermissionControl permission="approval:definition:update">
              <Button
                type="dashed"
                block
                onClick={() =>
                  onVariablesChange([
                    ...document.variables,
                    {
                      field: `field_${document.variables.length + 1}`,
                      label: "新字段",
                      type: "string",
                      required: false,
                    },
                  ])
                }
              >
                + 添加字段
              </Button>
            </PermissionControl>
          </div>

          <div className="space-y-4">
            <InfoCard
              title="内置字段"
              description="系统会自动提供提交人 (applicantId) 和提交部门 (applicantDepartmentId)，无需手动新增即可在条件分支里选择。"
            />
            <InfoCard
              title="使用建议"
              description="业务字段建议使用稳定的编码，例如 amount、contractType、expenseType，方便后续新增审批流程时直接复用。"
            />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-[28px] border border-slate-200 bg-white p-6 shadow-sm">
      <div className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">
        更多设置
      </div>
      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Section title="流程运行设置">
          <ToggleField
            label="允许提交人撤回审批"
            checked={document.settings.allowCancelByApplicant}
            onChange={(checked) =>
              onSettingsChange({ allowCancelByApplicant: checked })
            }
          />
          <ToggleField
            label="驳回后仅退回提交人"
            checked={document.settings.rejectToApplicantOnly}
            onChange={(checked) =>
              onSettingsChange({ rejectToApplicantOnly: checked })
            }
          />
        </Section>

        <InfoCard
          title="运行说明"
          description="这里的配置作用于整个审批流程，不依赖某个具体节点。后续如果新增超时提醒、自动催办等全局能力，也建议继续放在这个页签里。"
        />
      </div>
    </div>
  );
}

function VariableCard({
  variable,
  onChange,
  onDelete,
}: {
  variable: ApprovalDesignerVariable;
  onChange: (patch: Partial<ApprovalDesignerVariable>) => void;
  onDelete: () => void;
}) {
  return (
    <div className="rounded-[20px] border border-slate-200 p-4">
      <div className="grid grid-cols-1 gap-3">
        <Input
          placeholder="字段编码，如 amount"
          value={variable.field}
          onChange={(event) => onChange({ field: event.target.value })}
        />
        <Input
          placeholder="字段名称，如 合同金额"
          value={variable.label}
          onChange={(event) => onChange({ label: event.target.value })}
        />
        <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-3">
          <Select
            searchMode="off"
            value={variable.type}
            options={VARIABLE_TYPE_OPTIONS}
            onChange={(value) => onChange({ type: value })}
          />
          <PermissionControl permission="approval:definition:update">
            <Button danger onClick={onDelete}>
              删除
            </Button>
          </PermissionControl>
        </div>
      </div>
    </div>
  );
}

function InfoCard({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-[20px] border border-slate-200 bg-slate-50 px-4 py-4">
      <div className="text-sm font-semibold text-slate-800">{title}</div>
      <div className="mt-2 text-sm leading-7 text-slate-500">{description}</div>
    </div>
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
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between rounded-[18px] border border-slate-200 px-4 py-3">
      <div className="text-sm text-slate-700">{label}</div>
      <Switch checked={checked} onChange={onChange} />
    </div>
  );
}

/**
 * Build one definition update payload from the local editable state.
 */
export function buildDefinitionUpdatePayload(
  definition: ApprovalDefinitionItem
): ApprovalDefinitionUpdatePayload {
  return {
    name: definition.name,
    category: definition.category,
    status: definition.status,
    description: definition.description || undefined,
  };
}

export default DesignerSetupPanel;
