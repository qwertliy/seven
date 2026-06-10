import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import MaterialFieldRenderer, { fieldLabel } from "@/components/MaterialFieldRenderer";
import MaterialStepProgress from "@/components/MaterialStepProgress";
import { saveMaterialContext } from "@/api/profile";
import type { MaterialContext, MaterialField, MaterialSubmissionItem, MaterialValue, MaterialValues } from "@/types/material";

type StepMaterialFormProps = {
  context: MaterialContext;
  onToast: (message: string) => void;
};

function hasMaterialValue(value: MaterialValue) {
  if (typeof value === "string") return value.trim().length > 0;
  if (Array.isArray(value)) return value.length > 0;
  if (value && typeof value === "object") return Object.values(value).some((item) => item !== "" && item !== null && item !== undefined);
  return value !== null && value !== undefined;
}

function normalizeInitialValue(field: MaterialField, item?: MaterialSubmissionItem): MaterialValue {
  if (!item) return field.fieldType === "BOOLEAN" ? false : "";
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") return item.fileItems || [];
  if (field.fieldType === "CHECKBOX") return Array.isArray(item.valueJson) ? item.valueJson as string[] : [];
  if (field.fieldType === "ADDRESS") return item.valueJson as MaterialValue ?? item.valueText ?? null;
  return item.valueText ?? item.valueJson as MaterialValue ?? null;
}

function normalizeSubmissionValue(field: MaterialField, value: MaterialValue): MaterialSubmissionItem {
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return { fieldId: field.fieldId, fileItems: Array.isArray(value) ? value as MaterialSubmissionItem["fileItems"] : [] };
  }
  if (field.fieldType === "CHECKBOX") {
    return { fieldId: field.fieldId, valueJson: Array.isArray(value) ? value : [] };
  }
  if (field.fieldType === "ADDRESS") {
    return { fieldId: field.fieldId, valueJson: value };
  }
  if (field.fieldType === "DATE") {
    return { fieldId: field.fieldId, valueText: typeof value === "string" ? value.slice(0, 10) : undefined };
  }
  if (typeof value === "string") {
    return { fieldId: field.fieldId, valueText: value };
  }
  return { fieldId: field.fieldId, valueJson: value };
}

function buildSteps(fields: MaterialField[]) {
  const visibleFields = fields
    .sort((left, right) => (left.sort || 0) - (right.sort || 0) || left.fieldId - right.fieldId);
  const grouped = new Map<string, MaterialField[]>();
  visibleFields.forEach((field) => {
    const groupName = field.groupName || "报名资料";
    grouped.set(groupName, [...(grouped.get(groupName) || []), field]);
  });
  return Array.from(grouped.entries()).map(([groupName, groupFields], index) => ({
    title: `Step${index + 1}·${groupName}`,
    fields: groupFields,
  }));
}

function StepMaterialForm({ context, onToast }: StepMaterialFormProps) {
  const navigate = useNavigate();
  const fields = context.template?.fields || [];
  const itemByFieldId = useMemo(() => new Map((context.items || []).map((item) => [item.fieldId, item])), [context.items]);
  const [values, setValues] = useState<MaterialValues>(() =>
    fields.reduce<MaterialValues>((result, field) => {
      result[String(field.fieldId)] = normalizeInitialValue(field, itemByFieldId.get(field.fieldId));
      return result;
    }, {}),
  );
  const [current, setCurrent] = useState(0);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const steps = useMemo(() => buildSteps(fields), [fields]);
  const currentStep = steps[current];

  function updateValue(field: MaterialField, value: MaterialValue) {
    setValues((previous) => ({ ...previous, [String(field.fieldId)]: value }));
  }

  function validateStep(stepIndex: number) {
    const step = steps[stepIndex];
    const missing = step.fields.filter(
      (field) => field.allowStudentFill !== false && field.isRequired && !hasMaterialValue(values[String(field.fieldId)]),
    );
    if (missing.length) {
      onToast(`请填写${fieldLabel(missing[0])}`);
      return false;
    }
    return true;
  }

  async function submit() {
    if (uploading) {
      onToast("文件正在上传，请稍候");
      return;
    }
    if (!steps.every((_, index) => validateStep(index))) return;
    setSaving(true);
    try {
      const items = fields
        .filter((field) => field.allowStudentFill !== false)
        .map((field) => normalizeSubmissionValue(field, values[String(field.fieldId)]));
      await saveMaterialContext(items);
      navigate("/profile/success", { replace: true, state: { student: context.student, order: context.order } });
    } catch (error) {
      onToast(error instanceof Error ? error.message : "资料保存失败");
    } finally {
      setSaving(false);
    }
  }

  if (!context.template || !steps.length) {
    return (
      <div className="material-card">
        <p className="step-title">当前工种暂未配置资料模板</p>
      </div>
    );
  }

  return (
    <>
      <MaterialStepProgress total={steps.length} current={current} />
      <div className="assistant-bot" />
      <section className="material-card">
        <h1 className="step-title">{currentStep.title}</h1>
        {currentStep.fields.map((field) => (
          <div key={field.fieldId} className="material-field-card">
            <div className="material-field-head">
              <span>{fieldLabel(field)}</span>
              <div>
                {field.isRequired ? <em>必填</em> : null}
                {field.allowStudentFill === false ? <strong>老师填写</strong> : null}
              </div>
            </div>
            <MaterialFieldRenderer
              field={field}
              value={values[String(field.fieldId)]}
              disabled={field.allowStudentFill === false}
              onChange={(value) => updateValue(field, value)}
              onBusyChange={setUploading}
            />
            {field.customHelpText ? <div className="field-help">{field.customHelpText}</div> : null}
          </div>
        ))}
      </section>
      <div className="material-footer">
        <div className={current > 0 ? "step-actions" : ""}>
          {current > 0 ? (
            <button className="secondary-button" type="button" onClick={() => setCurrent((value) => Math.max(0, value - 1))}>上一步</button>
          ) : null}
          <button
            className="primary-button"
            type="button"
            disabled={saving || uploading}
            onClick={() => {
              if (!validateStep(current)) return;
              if (current < steps.length - 1) {
                setCurrent((value) => value + 1);
              } else {
                void submit();
              }
            }}
          >
            {current < steps.length - 1 ? "下一步" : saving ? "保存中" : "保存资料"}
          </button>
        </div>
      </div>
    </>
  );
}

export default StepMaterialForm;
