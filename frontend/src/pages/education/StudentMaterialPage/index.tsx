import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Card,
  Drawer,
  Form,
  Input,
  InputNumber,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import { fetchWorkTypes, type WorkTypeItem } from "@/api/certificates";
import {
  createMaterialField,
  createWorkMaterialTemplate,
  fetchMaterialFields,
  fetchWorkMaterialTemplates,
  updateMaterialField,
  updateWorkMaterialTemplate,
  type MaterialField,
  type MaterialFieldPayload,
  type TemplateFieldPayload,
  type WorkMaterialTemplate,
} from "@/api/educationLifecycle";

type FieldFilter = {
  keyword?: string;
  fieldType?: string;
  status?: string;
};

type TemplateFilter = {
  keyword?: string;
  workTypeId?: number;
  status?: string;
};

type FieldFormValues = MaterialFieldPayload;

type TemplateFormValues = {
  workTypeId: number;
  templateName: string;
  status: "ACTIVE" | "DISABLED";
  description?: string;
  fields: Array<TemplateFieldPayload & { key?: number }>;
};

type StudentMaterialPageProps = {
  embedded?: boolean;
};

const FIELD_TYPE_OPTIONS = [
  { value: "TEXT", label: "文本" },
  { value: "TEXTAREA", label: "长文本" },
  { value: "NUMBER", label: "数字" },
  { value: "DATE", label: "日期" },
  { value: "TIME", label: "时间" },
  { value: "SELECT", label: "下拉选择" },
  { value: "RADIO", label: "单选" },
  { value: "CHECKBOX", label: "多选" },
  { value: "BOOLEAN", label: "布尔" },
  { value: "PHONE", label: "手机号" },
  { value: "ID_CARD", label: "身份证号" },
  { value: "EMAIL", label: "邮箱" },
  { value: "ADDRESS", label: "地址" },
  { value: "IMAGE", label: "图片" },
  { value: "FILE", label: "文件" },
];

const VALUE_SOURCE_OPTIONS = [
  { value: "MATERIAL", label: "报名资料" },
  { value: "STUDENT", label: "学员主档" },
  { value: "ORDER", label: "订单信息" },
];

const STATUS_OPTIONS = [
  { value: "ACTIVE", label: "启用" },
  { value: "DISABLED", label: "停用" },
];

function statusTag(status: string) {
  return status === "ACTIVE" ? (
    <StatusTag variant="success" label="启用" />
  ) : (
    <StatusTag variant="info" label="停用" />
  );
}

/** Render material fields and work-type material template configuration. */
function StudentMaterialPage({ embedded = false }: StudentMaterialPageProps) {
  const [fieldFilterForm] = Form.useForm<FieldFilter>();
  const [templateFilterForm] = Form.useForm<TemplateFilter>();
  const [fieldForm] = Form.useForm<FieldFormValues>();
  const [templateForm] = Form.useForm<TemplateFormValues>();
  const [fields, setFields] = useState<MaterialField[]>([]);
  const [fieldTotal, setFieldTotal] = useState(0);
  const [fieldPage, setFieldPage] = useState(1);
  const [fieldPageSize, setFieldPageSize] = useState(20);
  const [templates, setTemplates] = useState<WorkMaterialTemplate[]>([]);
  const [templateTotal, setTemplateTotal] = useState(0);
  const [templatePage, setTemplatePage] = useState(1);
  const [templatePageSize, setTemplatePageSize] = useState(20);
  const [workTypes, setWorkTypes] = useState<WorkTypeItem[]>([]);
  const [fieldLoading, setFieldLoading] = useState(false);
  const [templateLoading, setTemplateLoading] = useState(false);
  const [editingField, setEditingField] = useState<MaterialField | null>(null);
  const [editingTemplate, setEditingTemplate] = useState<WorkMaterialTemplate | null>(null);
  const [fieldDrawerOpen, setFieldDrawerOpen] = useState(false);
  const [templateDrawerOpen, setTemplateDrawerOpen] = useState(false);

  const fieldOptions = useMemo(
    () => fields.map((item) => ({ value: item.id, label: `${item.fieldName}（${item.fieldCode}）` })),
    [fields],
  );
  const workTypeOptions = useMemo(
    () => workTypes.map((item) => ({ value: item.id, label: item.name })),
    [workTypes],
  );

  async function loadFields(nextPage = fieldPage, nextPageSize = fieldPageSize) {
    const values = fieldFilterForm.getFieldsValue();
    setFieldLoading(true);
    try {
      const data = await fetchMaterialFields({
        keyword: values.keyword?.trim(),
        fieldType: values.fieldType,
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setFields(data.items);
      setFieldTotal(data.total);
      setFieldPage(data.page);
      setFieldPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "资料字段加载失败");
    } finally {
      setFieldLoading(false);
    }
  }

  async function loadTemplates(nextPage = templatePage, nextPageSize = templatePageSize) {
    const values = templateFilterForm.getFieldsValue();
    setTemplateLoading(true);
    try {
      const data = await fetchWorkMaterialTemplates({
        keyword: values.keyword?.trim(),
        workTypeId: values.workTypeId,
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setTemplates(data.items);
      setTemplateTotal(data.total);
      setTemplatePage(data.page);
      setTemplatePageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "工种资料模板加载失败");
    } finally {
      setTemplateLoading(false);
    }
  }

  useEffect(() => {
    loadFields(1, fieldPageSize);
    loadTemplates(1, templatePageSize);
    fetchWorkTypes({ status: "ACTIVE" }).then(setWorkTypes).catch(() => setWorkTypes([]));
  }, []);

  function openFieldDrawer(record?: MaterialField) {
    setEditingField(record || null);
    setFieldDrawerOpen(true);
    fieldForm.setFieldsValue(
      record
        ? {
            fieldCode: record.fieldCode,
            fieldName: record.fieldName,
            fieldType: record.fieldType,
            valueSource: record.valueSource,
            optionSource: record.optionSource,
            placeholder: record.placeholder,
            helpText: record.helpText,
            exampleFileUrl: record.exampleFileUrl,
            isSensitive: record.isSensitive,
            isFile: record.isFile || record.fieldType === "FILE" || record.fieldType === "IMAGE",
            status: record.status,
            remark: record.remark,
          }
        : {
            fieldType: "TEXT",
            valueSource: "MATERIAL",
            isSensitive: false,
            isFile: false,
            status: "ACTIVE",
          },
    );
  }

  async function submitField() {
    const values = await fieldForm.validateFields();
    if (editingField) {
      await updateMaterialField(editingField.id, values);
      message.success("资料字段已更新");
    } else {
      await createMaterialField(values);
      message.success("资料字段已新增");
    }
    setEditingField(null);
    setFieldDrawerOpen(false);
    fieldForm.resetFields();
    loadFields();
  }

  function openTemplateDrawer(record?: WorkMaterialTemplate) {
    setEditingTemplate(record || null);
    setTemplateDrawerOpen(true);
    templateForm.setFieldsValue(
      record
        ? {
            workTypeId: record.workTypeId,
            templateName: record.templateName,
            status: record.status,
            description: record.description,
            fields: record.fields.map((item, index) => ({
              fieldId: item.fieldId,
              groupName: item.groupName,
              sort: item.sort ?? index + 1,
              isRequired: item.isRequired,
              allowStudentFill: item.allowStudentFill,
              allowAdminFill: item.allowAdminFill,
              needReview: item.needReview,
              includeInOfficialSubmit: item.includeInOfficialSubmit,
              customLabel: item.customLabel,
              customPlaceholder: item.customPlaceholder,
              customHelpText: item.customHelpText,
            })),
          }
        : {
            status: "ACTIVE",
            fields: [],
          },
    );
  }

  async function submitTemplate() {
    const values = await templateForm.validateFields();
    const payload = {
      ...values,
      fields: (values.fields || []).map((item, index) => ({
        ...item,
        sort: item.sort ?? index + 1,
        isRequired: Boolean(item.isRequired),
        allowStudentFill: item.allowStudentFill !== false,
        allowAdminFill: item.allowAdminFill !== false,
        needReview: Boolean(item.needReview),
        includeInOfficialSubmit: item.includeInOfficialSubmit !== false,
      })),
    };
    if (editingTemplate) {
      await updateWorkMaterialTemplate(editingTemplate.id, payload);
      message.success("工种资料模板已更新");
    } else {
      await createWorkMaterialTemplate(payload);
      message.success("工种资料模板已新增");
    }
    setEditingTemplate(null);
    setTemplateDrawerOpen(false);
    templateForm.resetFields();
    loadTemplates();
  }

  const fieldColumns: TableColumnsType<MaterialField> = [
    { title: "字段名称", dataIndex: "fieldName", width: 160 },
    { title: "字段编码", dataIndex: "fieldCode", width: 180 },
    {
      title: "字段类型",
      dataIndex: "fieldType",
      width: 120,
      render: (value) => FIELD_TYPE_OPTIONS.find((item) => item.value === value)?.label || value,
    },
    {
      title: "来源",
      dataIndex: "valueSource",
      width: 110,
      render: (value) => VALUE_SOURCE_OPTIONS.find((item) => item.value === value)?.label || value,
    },
    {
      title: "属性",
      width: 150,
      render: (_, record) => (
        <Space size={4}>
          {record.isSensitive ? <Tag color="orange">敏感</Tag> : null}
          {record.isFile ? <Tag color="blue">文件</Tag> : null}
        </Space>
      ),
    },
    { title: "状态", dataIndex: "status", width: 100, render: statusTag },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:student-material-field:manage">
            <Button size="small" color="default" variant="filled" onClick={() => openFieldDrawer(record)}>
              编辑
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const templateColumns: TableColumnsType<WorkMaterialTemplate> = [
    { title: "模板名称", dataIndex: "templateName", width: 180 },
    { title: "适用工种", dataIndex: "workTypeName", width: 160 },
    {
      title: "字段数",
      dataIndex: "fields",
      width: 100,
      render: (value: WorkMaterialTemplate["fields"]) => `${value?.length || 0} 项`,
    },
    {
      title: "字段预览",
      dataIndex: "fields",
      width: 420,
      render: (value: WorkMaterialTemplate["fields"]) => (
        <Space size={4} wrap>
          {(value || []).slice(0, 6).map((item) => (
            <Tag key={item.fieldId} color={item.isRequired ? "blue" : undefined}>
              {item.fieldName}
            </Tag>
          ))}
          {(value || []).length > 6 ? <Tag>+{value.length - 6}</Tag> : null}
        </Space>
      ),
    },
    { title: "状态", dataIndex: "status", width: 100, render: statusTag },
    {
      title: "操作",
      key: "actions",
      width: 90,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:work-material-template:manage">
            <Button size="small" color="default" variant="filled" onClick={() => openTemplateDrawer(record)}>
              编辑
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {!embedded ? <PageHeader title="学员资料管理" /> : null}
      <Tabs
        items={[
          {
            key: "fields",
            label: "资料字段",
            children: (
              <Card>
                <Form form={fieldFilterForm} layout="vertical">
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                    <Form.Item name="keyword" label="字段名称/编码">
                      <Input allowClear placeholder="输入关键字" />
                    </Form.Item>
                    <Form.Item name="fieldType" label="字段类型">
                      <Select allowClear showSearch options={FIELD_TYPE_OPTIONS} placeholder="全部类型" />
                    </Form.Item>
                    <Form.Item name="status" label="状态">
                      <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
                    </Form.Item>
                    <Form.Item label="操作">
                      <Space>
                        <Button type="primary" icon={<SearchOutlined />} onClick={() => loadFields(1, fieldPageSize)}>
                          查询
                        </Button>
                        <Button icon={<ReloadOutlined />} onClick={() => loadFields()}>
                          刷新
                        </Button>
                        <PermissionControl permission="education:student-material-field:manage">
                          <Button icon={<PlusOutlined />} onClick={() => openFieldDrawer()}>
                            新增
                          </Button>
                        </PermissionControl>
                      </Space>
                    </Form.Item>
                  </div>
                </Form>
                <DataTable<MaterialField>
                  rowKey="id"
                  loading={fieldLoading}
                  columns={fieldColumns}
                  dataSource={fields}
                  pagination={{
                    current: fieldPage,
                    pageSize: fieldPageSize,
                    total: fieldTotal,
                    showSizeChanger: true,
                    showTotal: (total) => `共 ${total} 条`,
                    onChange: loadFields,
                  }}
                />
              </Card>
            ),
          },
          {
            key: "templates",
            label: "工种资料模板",
            children: (
              <Card>
                <Form form={templateFilterForm} layout="vertical">
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                    <Form.Item name="keyword" label="模板/工种">
                      <Input allowClear placeholder="输入关键字" />
                    </Form.Item>
                    <Form.Item name="workTypeId" label="工种">
                      <Select allowClear showSearch options={workTypeOptions} placeholder="全部工种" />
                    </Form.Item>
                    <Form.Item name="status" label="状态">
                      <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
                    </Form.Item>
                    <Form.Item label="操作">
                      <Space>
                        <Button type="primary" icon={<SearchOutlined />} onClick={() => loadTemplates(1, templatePageSize)}>
                          查询
                        </Button>
                        <Button icon={<ReloadOutlined />} onClick={() => loadTemplates()}>
                          刷新
                        </Button>
                        <PermissionControl permission="education:work-material-template:manage">
                          <Button icon={<PlusOutlined />} onClick={() => openTemplateDrawer()}>
                            新增
                          </Button>
                        </PermissionControl>
                      </Space>
                    </Form.Item>
                  </div>
                </Form>
                <DataTable<WorkMaterialTemplate>
                  rowKey="id"
                  loading={templateLoading}
                  columns={templateColumns}
                  dataSource={templates}
                  pagination={{
                    current: templatePage,
                    pageSize: templatePageSize,
                    total: templateTotal,
                    showSizeChanger: true,
                    showTotal: (total) => `共 ${total} 条`,
                    onChange: loadTemplates,
                  }}
                />
              </Card>
            ),
          },
        ]}
      />

      <Drawer
        title={editingField ? "编辑资料字段" : "新增资料字段"}
        width={560}
        open={fieldDrawerOpen}
        onClose={() => {
          setEditingField(null);
          setFieldDrawerOpen(false);
          fieldForm.resetFields();
        }}
        extra={(
          <PermissionControl permission="education:student-material-field:manage">
            <Button type="primary" onClick={submitField}>保存</Button>
          </PermissionControl>
        )}
        destroyOnClose
      >
        <Form form={fieldForm} layout="vertical">
          <Form.Item name="fieldName" label="字段名称" rules={[{ required: true, message: "请输入字段名称" }, { max: 100 }]}>
            <Input placeholder="例如：身份证正面照" />
          </Form.Item>
          <Form.Item name="fieldCode" label="字段编码" rules={[{ required: true, message: "请输入字段编码" }, { max: 64 }]}>
            <Input placeholder="例如：id_card_front" />
          </Form.Item>
          <Form.Item name="fieldType" label="字段类型" rules={[{ required: true, message: "请选择字段类型" }]}>
            <Select options={FIELD_TYPE_OPTIONS} />
          </Form.Item>
          <Form.Item name="valueSource" label="字段来源" rules={[{ required: true, message: "请选择字段来源" }]}>
            <Select options={VALUE_SOURCE_OPTIONS} />
          </Form.Item>
          <Form.Item name="placeholder" label="占位文案" rules={[{ max: 255 }]}>
            <Input />
          </Form.Item>
          <Form.Item name="helpText" label="帮助说明" rules={[{ max: 500 }]}>
            <Input.TextArea rows={3} />
          </Form.Item>
          <div className="grid grid-cols-2 gap-3">
            <Form.Item name="isSensitive" label="敏感字段" valuePropName="checked">
              <Switch />
            </Form.Item>
          <Form.Item name="isFile" label="文件字段" valuePropName="checked">
            <Switch />
          </Form.Item>
        </div>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item name="remark" label="备注">
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Drawer>

      <Drawer
        title={editingTemplate ? "编辑工种资料模板" : "新增工种资料模板"}
        width={760}
        open={templateDrawerOpen}
        onClose={() => {
          setEditingTemplate(null);
          setTemplateDrawerOpen(false);
          templateForm.resetFields();
        }}
        extra={(
          <PermissionControl permission="education:work-material-template:manage">
            <Button type="primary" onClick={submitTemplate}>保存</Button>
          </PermissionControl>
        )}
        destroyOnClose
      >
        <Form form={templateForm} layout="vertical">
          <Form.Item name="workTypeId" label="适用工种" rules={[{ required: true, message: "请选择工种" }]}>
            <Select showSearch options={workTypeOptions} placeholder="选择工种" />
          </Form.Item>
          <Form.Item name="templateName" label="模板名称" rules={[{ required: true, message: "请输入模板名称" }, { max: 100 }]}>
            <Input placeholder="例如：消防设施操作员报名资料模板" />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={STATUS_OPTIONS} />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.List name="fields">
            {(items, { add, remove }) => (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="font-medium text-slate-800">模板字段</div>
                  <PermissionControl permission="education:work-material-template:manage">
                    <Button size="small" icon={<PlusOutlined />} onClick={() => add({ sort: items.length + 1, isRequired: true, allowStudentFill: true, allowAdminFill: true, needReview: false, includeInOfficialSubmit: true })}>
                      添加字段
                    </Button>
                  </PermissionControl>
                </div>
                {items.map((item) => (
                  <Card key={item.key} size="small">
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                      <Form.Item name={[item.name, "fieldId"]} label="资料字段" rules={[{ required: true, message: "请选择资料字段" }]}>
                        <Select showSearch options={fieldOptions} />
                      </Form.Item>
                      <Form.Item name={[item.name, "groupName"]} label="分组">
                        <Input placeholder="例如：基础信息" />
                      </Form.Item>
                      <Form.Item name={[item.name, "sort"]} label="排序">
                        <InputNumber className="w-full" min={0} />
                      </Form.Item>
                    </div>
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
                      <Form.Item name={[item.name, "isRequired"]} label="必填" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                      <Form.Item name={[item.name, "allowStudentFill"]} label="学员填写" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                      <Form.Item name={[item.name, "allowAdminFill"]} label="后台代填" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                      <Form.Item name={[item.name, "needReview"]} label="人工复核" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                      <Form.Item name={[item.name, "includeInOfficialSubmit"]} label="官方报名" valuePropName="checked">
                        <Switch />
                      </Form.Item>
                    </div>
                    <PermissionControl permission="education:work-material-template:manage">
                      <Button danger size="small" onClick={() => remove(item.name)}>
                        移除字段
                      </Button>
                    </PermissionControl>
                  </Card>
                ))}
              </div>
            )}
          </Form.List>
        </Form>
      </Drawer>
    </div>
  );
}

export default StudentMaterialPage;
