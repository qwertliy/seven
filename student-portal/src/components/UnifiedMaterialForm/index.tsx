import { useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import MaterialFieldRenderer, { fieldLabel } from "@/components/MaterialFieldRenderer";
import type { MaterialContext, MaterialField, MaterialSubmissionItem, MaterialValue, MaterialValues } from "@/types/material";

type UnifiedMaterialFormProps = {
  context: MaterialContext;
  saving?: boolean;
  onSubmit: (items: MaterialSubmissionItem[]) => Promise<void>;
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

function groupFields(fields: MaterialField[]) {
  const sortedFields = [...fields].sort((left, right) => (left.sort || 0) - (right.sort || 0) || left.fieldId - right.fieldId);
  const grouped = new Map<string, MaterialField[]>();
  sortedFields.forEach((field) => {
    const groupName = field.groupName === "联系方式" ? "证书收件信息" : field.groupName || "报名资料";
    grouped.set(groupName, [...(grouped.get(groupName) || []), field]);
  });
  return Array.from(grouped.entries()).map(([groupName, groupFields]) => ({ groupName, fields: groupFields }));
}

function fieldValueByCode(fields: MaterialField[], values: MaterialValues, fieldCode: string) {
  const field = fields.find((item) => item.fieldCode === fieldCode);
  return field ? values[String(field.fieldId)] : null;
}

function isWorkFieldRequired(fields: MaterialField[], values: MaterialValues) {
  const identity = fieldValueByCode(fields, values, "fire_signup_candidate_identity");
  return Boolean(identity) && identity !== "FRESH_GRADUATE" && identity !== "应届毕业生";
}

function isFreshGraduate(fields: MaterialField[], values: MaterialValues) {
  const identity = fieldValueByCode(fields, values, "fire_signup_candidate_identity");
  return identity === "FRESH_GRADUATE" || identity === "应届毕业生";
}

function isFieldVisible(field: MaterialField, fields: MaterialField[], values: MaterialValues) {
  if (field.fieldCode === "fire_signup_work_unit" || field.fieldCode === "fire_signup_work_start_date") {
    return !isFreshGraduate(fields, values);
  }
  return true;
}

function isFieldRequired(field: MaterialField, fields: MaterialField[], values: MaterialValues) {
  if (field.fieldCode === "fire_signup_work_unit" || field.fieldCode === "fire_signup_work_start_date") {
    return isWorkFieldRequired(fields, values);
  }
  return field.isRequired;
}

/** Render all configured material fields in one continuous mobile form. */
function UnifiedMaterialForm({ context, saving = false, onSubmit, onToast }: UnifiedMaterialFormProps) {
  const fields = context.template?.fields || [];
  const itemByFieldId = useMemo(() => new Map((context.items || []).map((item) => [item.fieldId, item])), [context.items]);
  const [values, setValues] = useState<MaterialValues>(() =>
    fields.reduce<MaterialValues>((result, field) => {
      result[String(field.fieldId)] = normalizeInitialValue(field, itemByFieldId.get(field.fieldId));
      return result;
    }, {}),
  );
  const [uploading, setUploading] = useState(false);
  const groups = useMemo(() => groupFields(fields), [fields]);

  function updateValue(field: MaterialField, value: MaterialValue) {
    setValues((previous) => ({ ...previous, [String(field.fieldId)]: value }));
  }

  function validateAll() {
    const missing = fields.filter(
      (field) =>
        isFieldVisible(field, fields, values) &&
        field.allowStudentFill !== false &&
        isFieldRequired(field, fields, values) &&
        !hasMaterialValue(values[String(field.fieldId)]),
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
    if (!validateAll()) return;
    const items = fields
      .filter((field) => isFieldVisible(field, fields, values) && field.allowStudentFill !== false)
      .map((field) => normalizeSubmissionValue(field, values[String(field.fieldId)]));
    await onSubmit(items);
  }

  if (!context.template || !groups.length) {
    return (
      <View className="material-card">
        <Text className="step-title">当前工种暂未配置资料模板</Text>
      </View>
    );
  }

  return (
    <>
      <View className="material-card unified-material-card">
        <View className="unified-section-head">
          <Text className="step-title">报名资料</Text>
          <Text className="unified-section-desc">根据后台配置生成，带“必填”的内容需要完整填写。</Text>
        </View>
        {groups.map((group) => (
          <View className="material-field-group" key={group.groupName}>
            <Text className="material-group-title">{group.groupName}</Text>
            {group.fields.filter((field) => isFieldVisible(field, fields, values)).map((field) => (
              <View key={field.fieldId} className="material-field-card">
                <View className="material-field-head">
                  <Text className="material-field-label">{fieldLabel(field)}</Text>
                  <View className="field-badges">
                    {isFieldRequired(field, fields, values) ? <Text className="field-badge required">必填</Text> : null}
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
        ))}
      </View>
      <View className="material-footer">
        <Button className="primary-button" disabled={saving || uploading} onClick={() => void submit()}>
          {uploading ? "文件上传中" : saving ? "保存中" : "保存全部资料"}
        </Button>
      </View>
    </>
  );
}

export default UnifiedMaterialForm;
