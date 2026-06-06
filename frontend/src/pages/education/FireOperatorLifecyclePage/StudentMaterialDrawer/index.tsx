import { useEffect, useState } from "react";
import { Button, Checkbox, DatePicker, Descriptions, Drawer, Form, Input, InputNumber, Radio, Select, Switch, Tag, message } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import CityCascader from "@/components/CityCascader";
import FileUploader from "@/components/FileUploader";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatRegionParts, normalizeRegionCodes } from "@/utils/region";
import {
  fetchWorkMaterialTemplates,
  fetchFireOperatorMaterials,
  fetchLifecycleMaterials,
  saveFireOperatorMaterials,
  saveLifecycleMaterials,
  type LifecycleStudent,
  type LifecycleFlowType,
  type MaterialSubmissionItemPayload,
  type WorkMaterialTemplate,
} from "@/api/educationLifecycle";
import {
  fetchStudentMaterials,
  saveStudentMaterials,
  type StudentListItem,
} from "@/api/students";

type DrawerMode = "fill" | "view";

type StudentMaterialDrawerProps = {
  open: boolean;
  mode: DrawerMode;
  record: LifecycleStudent | StudentListItem | null;
  source?: "lifecycle" | "student";
  flowType?: LifecycleFlowType;
  onClose: () => void;
};

type MaterialValues = Record<string, unknown>;

function fieldLabel(field: WorkMaterialTemplate["fields"][number]) {
  return field.customLabel || field.fieldName;
}

function fieldPlaceholder(field: WorkMaterialTemplate["fields"][number]) {
  return field.customPlaceholder || `请输入${fieldLabel(field)}`;
}

function requiredRule(field: WorkMaterialTemplate["fields"][number]) {
  return field.isRequired ? [{ required: true, message: `请填写${fieldLabel(field)}` }] : [];
}

function fieldOptions(field: WorkMaterialTemplate["fields"][number]) {
  return (field.options || [])
    .map((item) => ({
      label: String(item.label || "").trim(),
      value: String(item.value || item.label || "").trim(),
    }))
    .filter((item) => item.label && item.value);
}

function materialRecordCertificateName(record: LifecycleStudent | StudentListItem | null) {
  if (!record) return undefined;
  const values = record as Record<string, unknown>;
  return typeof values.latestCertificateName === "string"
    ? values.latestCertificateName
    : typeof values.certificateName === "string"
      ? values.certificateName
      : undefined;
}

function renderFieldEditor(field: WorkMaterialTemplate["fields"][number], disabled: boolean) {
  const placeholder = fieldPlaceholder(field);
  if (field.fieldType === "TEXTAREA") {
    return <Input.TextArea rows={3} placeholder={placeholder} disabled={disabled} />;
  }
  if (field.fieldType === "NUMBER") {
    return <InputNumber className="w-full" placeholder={placeholder} disabled={disabled} />;
  }
  if (field.fieldType === "DATE") {
    return <DatePicker className="w-full" placeholder={placeholder} disabled={disabled} />;
  }
  if (field.fieldType === "BOOLEAN") {
    return <Switch disabled={disabled} />;
  }
  if (field.fieldType === "SELECT") {
    return <Select showSearch options={fieldOptions(field)} placeholder={placeholder} disabled={disabled} />;
  }
  if (field.fieldType === "RADIO") {
    return <Radio.Group options={fieldOptions(field)} disabled={disabled} />;
  }
  if (field.fieldType === "CHECKBOX") {
    return <Checkbox.Group options={fieldOptions(field)} disabled={disabled} />;
  }
  if (field.fieldType === "ADDRESS") {
    return <CityCascader placeholder={placeholder} disabled={disabled} />;
  }
  if (field.fieldType === "FILE" || field.fieldType === "IMAGE") {
    return (
      <FileUploader
        bizType="education/fire-operator/material"
        maxCount={field.fieldType === "IMAGE" ? 5 : 10}
        disabled={disabled}
        buttonText={field.fieldType === "IMAGE" ? "上传图片" : "上传文件"}
      />
    );
  }
  return <Input placeholder={placeholder} disabled={disabled} />;
}

function materialValueName(fieldId: number) {
  return ["materialValues", String(fieldId)];
}


function normalizeSubmissionValue(fieldType: string, value: unknown) {
  if (fieldType === "FILE" || fieldType === "IMAGE") {
    return { fileItems: Array.isArray(value) ? (value as Array<Record<string, unknown>>) : [] };
  }
  if (fieldType === "CHECKBOX") {
    return { valueJson: Array.isArray(value) ? value : [] };
  }
  if (fieldType === "ADDRESS") {
    const codes = normalizeRegionCodes(value) ?? [];
    const names = formatRegionParts(codes);
    return {
      valueJson: {
        codes,
        province: names[0] || "",
        city: names[1] || "",
        district: names[2] || "",
      },
    };
  }
  if (fieldType === "DATE") {
    if (value && typeof (value as Dayjs).format === "function") {
      return { valueText: (value as Dayjs).format("YYYY-MM-DD") };
    }
    return { valueText: typeof value === "string" ? value.slice(0, 10) : undefined };
  }
  if (typeof value === "string") {
    return { valueText: value };
  }
  return { valueJson: value };
}

function normalizeInitialMaterialValue(fieldType: string | undefined, item: { valueText?: string | null; valueJson?: unknown; fileItems?: Array<Record<string, unknown>> }) {
  if (fieldType === "FILE" || fieldType === "IMAGE") {
    return item.fileItems ?? [];
  }
  if (fieldType === "ADDRESS") {
    return normalizeRegionCodes(item.valueJson ?? item.valueText);
  }
  if (fieldType === "DATE") {
    const rawValue = typeof item.valueText === "string" ? item.valueText : typeof item.valueJson === "string" ? item.valueJson : "";
    return rawValue ? dayjs(rawValue.slice(0, 10)) : null;
  }
  return item.valueText ?? item.valueJson ?? item.fileItems ?? null;
}

/** Render the material filling/view drawer for a lifecycle student. */
function StudentMaterialDrawer({ open, mode, record, source = "lifecycle", flowType = "FIRE_OPERATOR", onClose }: StudentMaterialDrawerProps) {
  const [form] = Form.useForm<MaterialValues>();
  const [template, setTemplate] = useState<WorkMaterialTemplate | null>(null);

  useEffect(() => {
    if (!open || !record) {
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      studentName: record.studentName,
      phone: record.phone,
      idCardNo: record.idCardNo,
      orderNo: "orderNo" in record ? record.orderNo : record.latestOrderNo,
      currentNodeName: "currentNodeName" in record ? record.currentNodeName : undefined,
    });
  }, [form, open, record]);

  useEffect(() => {
    let cancelled = false;
    async function loadTemplate() {
      if (!open || !record) {
        setTemplate(null);
        return;
      }
      if (source === "student") {
        return;
      }
      try {
        const result = await fetchWorkMaterialTemplates({
          workTypeId: "workTypeId" in record ? record.workTypeId : undefined,
          status: "ACTIVE",
          page: 1,
          pageSize: 10,
        });
        if (cancelled) {
          return;
        }
        setTemplate(result.items[0] || null);
      } catch (error) {
        if (!cancelled) {
          setTemplate(null);
          message.error(error instanceof Error ? error.message : "资料模板加载失败");
        }
      }
    }
    loadTemplate();
    return () => {
      cancelled = true;
    };
  }, [open, record, source]);

  useEffect(() => {
    let cancelled = false;
    async function loadMaterials() {
      if (!open || !record) {
        return;
      }
      try {
        const result =
          source === "student"
            ? await fetchStudentMaterials(record.id, "latestOrderId" in record ? record.latestOrderId : undefined)
            : flowType === "FIRE_OPERATOR"
              ? await fetchFireOperatorMaterials(record.id)
              : await fetchLifecycleMaterials(record.id);
        if (cancelled) {
          return;
        }
        const initialValues: Record<string, unknown> = {};
        const fields = result.template?.fields || template?.fields || [];
        const fieldTypeById = new Map(fields.map((field) => [field.fieldId, field.fieldType]));
        (result.items || []).forEach((item) => {
          initialValues[String(item.fieldId)] = normalizeInitialMaterialValue(fieldTypeById.get(item.fieldId), item);
        });
        form.setFieldValue("materialValues", initialValues);
        if (result.template) {
          setTemplate(result.template);
          return;
        }
      } catch (error) {
        if (!cancelled) {
          message.error(error instanceof Error ? error.message : "资料详情加载失败");
        }
      }
    }
    loadMaterials();
    return () => {
      cancelled = true;
    };
  }, [form, open, record]);

  const templateFields = template?.fields || [];
  const title = mode === "fill" ? "填写学员资料" : "查看学员资料";

  async function handleSubmit() {
    if (!record || !template) {
      message.warning("当前没有可保存的资料模板");
      return;
    }
    const values = await form.validateFields();
    const items: MaterialSubmissionItemPayload[] = templateFields.map((field) => {
      const rawValue = values.materialValues?.[String(field.fieldId)];
      return {
        fieldId: field.fieldId,
        ...normalizeSubmissionValue(field.fieldType, rawValue),
      };
    });
    if (source === "student") {
      await saveStudentMaterials(record.id, { items }, "latestOrderId" in record ? record.latestOrderId : undefined);
    } else if (flowType === "FIRE_OPERATOR") {
      await saveFireOperatorMaterials(record.id, { items });
    } else {
      await saveLifecycleMaterials(record.id, { items });
    }
    message.success("资料已保存");
    onClose();
  }

  return (
    <Drawer
      title={title}
      width={780}
      open={open}
      onClose={onClose}
      destroyOnClose
      extra={mode === "fill" ? <Button type="primary" onClick={handleSubmit}>保存</Button> : null}
    >
      <div className="space-y-4">
        <Descriptions size="small" bordered column={2}>
          <Descriptions.Item label="学员姓名">
            <StudentProfilePopover
              studentId={record ? ("studentId" in record ? record.studentId : record.id) : undefined}
              name={record?.studentName}
              phone={record?.phone}
              idCardNo={record?.idCardNo}
              certificateName={materialRecordCertificateName(record)}
            />
          </Descriptions.Item>
          <Descriptions.Item label="手机号">{record?.phone || "-"}</Descriptions.Item>
          <Descriptions.Item label="身份证号">{record?.idCardNo || "-"}</Descriptions.Item>
          <Descriptions.Item label="订单编号">{record ? ("orderNo" in record ? record.orderNo : record.latestOrderNo) || "-" : "-"}</Descriptions.Item>
          <Descriptions.Item label="当前节点">{record && "currentNodeName" in record ? record.currentNodeName : "-"}</Descriptions.Item>
          <Descriptions.Item label="工种">{record && "workTypeName" in record ? record.workTypeName : "-"}</Descriptions.Item>
        </Descriptions>

        {template ? (
          <Form form={form} layout="vertical">
            <div className="space-y-4">
              {templateFields.map((field) => (
                <div key={field.fieldId} className="rounded-[8px] border border-slate-200 bg-white px-4 py-4">
                  <div className="mb-2 flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-800">{fieldLabel(field)}</span>
                    {field.isRequired ? <Tag color="blue">必填</Tag> : null}
                    {field.fieldType === "IMAGE" ? <Tag color="cyan">图片</Tag> : null}
                    {field.fieldType === "FILE" ? <Tag color="purple">文件</Tag> : null}
                  </div>
                  <Form.Item
                    name={materialValueName(field.fieldId)}
                    rules={requiredRule(field)}
                    className="mb-0"
                    valuePropName={field.fieldType === "BOOLEAN" ? "checked" : "value"}
                  >
                    {renderFieldEditor(field, mode !== "fill")}
                  </Form.Item>
                  {field.customHelpText ? <div className="mt-2 text-xs text-slate-400">{field.customHelpText}</div> : null}
                </div>
              ))}
            </div>
          </Form>
        ) : (
          <div className="rounded-[8px] border border-dashed border-slate-200 px-4 py-6 text-center text-sm text-slate-400">
            当前工种暂未配置资料模板
          </div>
        )}
      </div>
    </Drawer>
  );
}

export default StudentMaterialDrawer;
