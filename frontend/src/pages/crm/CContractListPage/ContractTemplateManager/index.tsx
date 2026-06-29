import { useState } from "react";
import { Button, Drawer, Form, Input, Modal, message } from "antd";
import DataTable from "@/components/DataTable";
import ContractRichTextEditor, { type ContractVariable } from "@/components/ContractRichTextEditor";
import Select from "@/components/Select";
import {
  createCContractTemplate,
  createCContractTemplateVariable,
  fetchCContractTemplateVariableFields,
  fetchCContractTemplateVariables,
  fetchCContractTemplateVersions,
  fetchCContractTemplates,
  setDefaultCContractTemplate,
  updateCContractTemplateById,
  type CContractTemplateItem,
  type CContractTemplateVariable,
  type CContractTemplateVariableFieldGroup,
  type CContractTemplateVersionItem,
} from "@/api/crm";
import { dateTimeOrDash, textOrDash } from "../../cCrmShared";

type ContractTemplateManagerProps = {
  open: boolean;
  canUpdate: boolean;
  onClose: () => void;
};

/**
 * Merge built-in variables with template-specific variables for editor insertion.
 */
function mergeContractVariables(baseVariables: ContractVariable[], templateVariables?: ContractVariable[]) {
  const byCode = new Map<string, ContractVariable>();
  baseVariables.forEach((item) => byCode.set(item.code, item));
  (templateVariables || []).forEach((item) => byCode.set(item.code, item));
  return Array.from(byCode.values());
}

/**
 * Render C-end contract template list, editor, variables and versions.
 */
function ContractTemplateManager({ open, canUpdate, onClose }: ContractTemplateManagerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<CContractTemplateItem[]>([]);
  const [editorOpen, setEditorOpen] = useState(false);
  const [variableOpen, setVariableOpen] = useState(false);
  const [template, setTemplate] = useState<CContractTemplateItem | null>(null);
  const [versions, setVersions] = useState<CContractTemplateVersionItem[]>([]);
  const [editingVariables, setEditingVariables] = useState<ContractVariable[]>([]);
  const [variableFieldGroups, setVariableFieldGroups] = useState<CContractTemplateVariableFieldGroup[]>([]);
  const [form] = Form.useForm<{
    templateName: string;
    templateCode?: string;
    isDefault?: boolean;
    content: string;
    status: string;
    remark?: string;
  }>();
  const [variableForm] = Form.useForm<CContractTemplateVariable>();

  const variableFieldOptions = variableFieldGroups.flatMap((group) =>
    group.fields.map((field) => ({
      label: `${field.name}（${field.code}）`,
      value: field.code,
      field,
      group: group.group,
    })),
  );

  const loadTemplates = async () => {
    setLoading(true);
    try {
      const response = await fetchCContractTemplates({ page: 1, pageSize: 100 });
      setItems(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载合同模板失败");
    } finally {
      setLoading(false);
    }
  };

  const openEditor = async (target?: CContractTemplateItem) => {
    const [variables, fieldGroups] = await Promise.all([
      fetchCContractTemplateVariables().catch(() => target?.variablesSchema || []),
      fetchCContractTemplateVariableFields().catch(() => []),
    ]);
    setVariableFieldGroups(fieldGroups);
    setTemplate(target || null);
    setVersions([]);
    if (target) {
      fetchCContractTemplateVersions(target.id).then(setVersions).catch(() => setVersions([]));
    }
    const nextVariables = target ? mergeContractVariables(variables, target.variablesSchema) : variables;
    setEditingVariables(nextVariables);
    form.setFieldsValue({
      templateName: target?.templateName || "",
      templateCode: target?.templateCode,
      content: target?.content || "",
      isDefault: target?.isDefault || false,
      status: target?.status || "ACTIVE",
      remark: target?.remark,
    });
    setEditorOpen(true);
  };

  const saveTemplate = async () => {
    setLoading(true);
    try {
      const values = await form.validateFields();
      const payload = {
        ...values,
        variablesSchema: editingVariables,
        isDefault: Boolean(values.isDefault),
      };
      const saved = template
        ? await updateCContractTemplateById(template.id, payload)
        : await createCContractTemplate(payload);
      setTemplate(saved);
      setEditorOpen(false);
      messageApi.success("合同模板已保存");
      await loadTemplates();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存模板失败");
    } finally {
      setLoading(false);
    }
  };

  const addVariable = async () => {
    const values = await variableForm.validateFields();
    const selected = variableFieldOptions.find((item) => item.value === values.code)?.field;
    const variable = selected
      ? {
          ...selected,
          name: values.name || selected.name,
          required: Boolean(values.required ?? selected.required),
        }
      : await createCContractTemplateVariable(values);
    if (!editingVariables.some((item) => item.code === variable.code)) {
      setEditingVariables([...editingVariables, variable]);
    }
    variableForm.resetFields();
    setVariableOpen(false);
  };

  return (
    <Drawer
      open={open}
      title="电子合同模板"
      width={960}
      onClose={onClose}
      afterOpenChange={(visible) => {
        if (visible) void loadTemplates();
      }}
      extra={canUpdate ? <Button type="primary" onClick={() => void openEditor()}>新增模板</Button> : null}
    >
      {contextHolder}
      <DataTable<CContractTemplateItem>
        rowKey="id"
        loading={loading}
        columns={[
          { title: "模板名称", dataIndex: "templateName", fixed: "left", width: 220 },
          { title: "模板编码", dataIndex: "templateCode", width: 160 },
          { title: "版本", dataIndex: "versionNo", width: 90, render: textOrDash },
          { title: "默认", dataIndex: "isDefault", width: 80, render: (value?: boolean) => (value ? "是" : "否") },
          { title: "状态", dataIndex: "status", width: 90, render: (value?: string) => (value === "ACTIVE" ? "启用" : "停用") },
          { title: "更新时间", dataIndex: "updatedAt", width: 180, render: dateTimeOrDash },
          {
            title: "操作",
            fixed: "right",
            width: 220,
            render: (_, record) => (
              <div className="prototype-table-actions">
                <Button size="small" color="default" variant="filled" onClick={() => void openEditor(record)}>
                  编辑
                </Button>
                {canUpdate && !record.isDefault && record.status === "ACTIVE" ? (
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    onClick={async () => {
                      await setDefaultCContractTemplate(record.id);
                      messageApi.success("默认模板已更新");
                      await loadTemplates();
                    }}
                  >
                    设默认
                  </Button>
                ) : null}
              </div>
            ),
          },
        ]}
        dataSource={items}
        pagination={false}
        scroll={{ x: 980 }}
      />
      <Modal
        destroyOnHidden
        open={editorOpen}
        width={980}
        title={template ? "编辑合同模板" : "新增合同模板"}
        confirmLoading={loading}
        onCancel={() => setEditorOpen(false)}
        onOk={canUpdate ? saveTemplate : undefined}
        okText="保存"
        zIndex={1200}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item label="模板名称" name="templateName" rules={[{ required: true, message: "请输入模板名称" }]}>
              <Input />
            </Form.Item>
            <Form.Item label="模板编码" name="templateCode">
              <Input disabled={Boolean(template)} placeholder="不填自动生成" />
            </Form.Item>
          </div>
          <div className="mb-3 flex flex-wrap gap-2">
            {canUpdate ? <Button size="small" onClick={() => setVariableOpen(true)}>自定义变量</Button> : null}
            <span className="text-xs text-slate-500">变量保存到当前模板，点击变量按钮可插入到合同正文。</span>
          </div>
          <Form.Item label="模板内容" name="content" rules={[{ required: true, message: "请输入模板内容" }]}>
            <ContractRichTextEditor variables={editingVariables} readonly={!canUpdate} />
          </Form.Item>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item label="状态" name="status">
              <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
            </Form.Item>
            <Form.Item label="设为默认模板" name="isDefault" valuePropName="checked">
              <input type="checkbox" />
            </Form.Item>
          </div>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} />
          </Form.Item>
          {versions.length ? (
            <div className="rounded-[8px] border border-slate-200 p-3">
              <div className="mb-2 text-sm font-medium">版本记录</div>
              <div className="space-y-1 text-xs text-slate-600">
                {versions.map((item) => <div key={item.id}>{item.versionNo} · {dateTimeOrDash(item.createdAt)}</div>)}
              </div>
            </div>
          ) : null}
        </Form>
      </Modal>
      <Modal
        destroyOnHidden
        open={variableOpen}
        title="自定义变量"
        onCancel={() => setVariableOpen(false)}
        onOk={canUpdate ? addVariable : undefined}
        okText="添加"
        zIndex={1300}
        getContainer={document.body}
        afterClose={() => variableForm.resetFields()}
      >
        <Form form={variableForm} layout="vertical">
          <Form.Item
            label="变量编码"
            name="code"
            rules={[
              { required: true, message: "请输入变量编码" },
              { pattern: /^[A-Za-z][A-Za-z0-9_]*$/, message: "只支持英文、数字、下划线，且以英文开头" },
            ]}
          >
            <Select
              showSearch
              allowClear
              options={variableFieldOptions}
              placeholder="请选择模型字段或手动输入变量编码"
              onChange={(code) => {
                const selectedOption = variableFieldOptions.find((item) => item.value === code);
                const selected = selectedOption?.field;
                if (!selected || !selectedOption) return;
                variableForm.setFieldsValue({
                  code: selected.code,
                  name: selected.name,
                  required: Boolean(selected.required),
                  source: selected.source,
                  group: selectedOption.group,
                });
              }}
              onSearch={(value) => {
                if (/^[A-Za-z][A-Za-z0-9_]*$/.test(value)) {
                  variableForm.setFieldValue("code", value);
                }
              }}
            />
          </Form.Item>
          <Form.Item label="变量名称" name="name" rules={[{ required: true, message: "请输入变量名称" }]}>
            <Input placeholder="例如 身份证号码" />
          </Form.Item>
          <Form.Item label="是否必填" name="required" valuePropName="checked">
            <input type="checkbox" />
          </Form.Item>
        </Form>
      </Modal>
    </Drawer>
  );
}

export default ContractTemplateManager;
