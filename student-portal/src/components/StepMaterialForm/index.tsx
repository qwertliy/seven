import { useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import MaterialFieldRenderer, { fieldLabel } from "@/components/MaterialFieldRenderer";
import MaterialStepProgress from "@/components/MaterialStepProgress";
import { saveMaterialContext } from "@/api/profile";
import type { MaterialContext, MaterialField, MaterialSubmissionItem, MaterialValue, MaterialValues } from "@/types/material";
import { MATERIAL_SUCCESS_STATE_KEY, ROUTES, replaceTo, setStorageText } from "@/utils/platform";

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

function optionLabelValue(field: MaterialField, value: MaterialValue): string | null {
  if (typeof value !== "string" && typeof value !== "number") return null;
  const rawValue = String(value).trim();
  if (!rawValue) return null;
  const option = (field.options || []).find((item) => {
    const label = String(item.label || "").trim();
    const optionValue = String(item.value || item.label || "").trim();
    return rawValue === label || rawValue === optionValue;
  });
  return option ? String(option.label || "").trim() || rawValue : rawValue;
}

function normalizeSubmissionValue(field: MaterialField, value: MaterialValue): MaterialSubmissionItem {
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return { fieldId: field.fieldId, fileItems: Array.isArray(value) ? value as MaterialSubmissionItem["fileItems"] : [] };
  }
  if (field.fieldType === "SELECT" || field.fieldType === "RADIO") {
    return { fieldId: field.fieldId, valueText: optionLabelValue(field, value) || undefined };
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

/** Render the legacy step-by-step material form in cross-end components. */
function StepMaterialForm({ context, onToast }: StepMaterialFormProps) {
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
      setStorageText(MATERIAL_SUCCESS_STATE_KEY, JSON.stringify({ student: context.student, order: context.order }));
      void replaceTo(ROUTES.materialSuccess);
    } catch (error) {
      onToast(error instanceof Error ? error.message : "资料保存失败");
    } finally {
      setSaving(false);
    }
  }

  if (!context.template || !steps.length) {
    return (
      <View className="material-card">
        <Text className="step-title">当前工种暂未配置资料模板</Text>
      </View>
    );
  }

  return (
    <>
      <MaterialStepProgress total={steps.length} current={current} />
      <View className="assistant-bot" />
      <View className="material-card">
        <Text className="step-title">{currentStep.title}</Text>
        {currentStep.fields.map((field) => (
          <View key={field.fieldId} className="material-field-card">
            <View className="material-field-head">
              <Text className="material-field-label">{fieldLabel(field)}</Text>
              <View className="field-badges">
                {field.isRequired ? <Text className="field-badge required">必填</Text> : null}
                {field.allowStudentFill === false ? <Text className="field-badge muted">老师填写</Text> : null}
              </View>
            </View>
            <MaterialFieldRenderer
              field={field}
              value={values[String(field.fieldId)]}
              disabled={field.allowStudentFill === false}
              onChange={(value) => updateValue(field, value)}
              onBusyChange={setUploading}
            />
            {field.customHelpText ? <Text className="field-help">{field.customHelpText}</Text> : null}
          </View>
        ))}
      </View>
      <View className="material-footer">
        <View className={current > 0 ? "step-actions" : ""}>
          {current > 0 ? (
            <Button className="secondary-button" onClick={() => setCurrent((value) => Math.max(0, value - 1))}>上一步</Button>
          ) : null}
          <Button
            className="primary-button"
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
          </Button>
        </View>
      </View>
    </>
  );
}

export default StepMaterialForm;
