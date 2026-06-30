import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Checkbox,
  Drawer,
  Form,
  Input,
  Popconfirm,
  Radio,
  Select,
  Space,
  Switch,
  Tag,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { Edit3, Plus, RefreshCcw, Search, Trash2 } from "lucide-react";
import {
  deleteAiPhoneCustomerField,
  fetchAiPhoneCustomerFields,
  fetchAiPhoneCustomerFieldDetail,
  syncAiPhoneCustomerFields,
  updateAiPhoneCustomerField,
  type AiPhoneCustomerFieldItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import AiPhoneCustomerConfigTabs from "../components/AiPhoneCustomerConfigTabs";
import "@/styles/common.css";

const FIELD_CATEGORY_LABELS: Record<string, string> = {
  SYSTEM: "系统字段",
  FIXED: "固定字段",
  CUSTOM: "自定义字段",
  USER: "自定义字段",
};

const FIELD_TYPE_LABELS: Record<string, string> = {
  text: "单行文本",
  input: "单行文本",
  string: "单行文本",
  textarea: "多行文本",
  number: "数值",
  select: "单选",
  radio: "单选",
  checkbox: "多选",
  multiple: "多选",
  multi_select: "多选",
  date: "日期",
  datetime: "日期时间",
  image: "图片",
  file: "文件",
};

const FIELD_TYPE_OPTIONS = [
  { label: "单行文本", value: 1 },
  { label: "多行文本", value: 2 },
  { label: "单选", value: 3 },
  { label: "多选", value: 4 },
  { label: "数值", value: 5 },
  { label: "日期", value: 6 },
  { label: "图片", value: 7 },
  { label: "文件", value: 8 },
];

const FIELD_TYPE_VALUE_BY_TEXT: Record<string, number> = {
  单行文本: 1,
  多行文本: 2,
  单选: 3,
  多选: 4,
  数字: 5,
  数值: 5,
  日期: 6,
  图片: 7,
  文件: 8,
};

type FieldFormValues = {
  fieldName: string;
  inputType: number;
  itemEnums: Array<{ label: string }>;
  required: boolean;
  enable: boolean;
  remark?: string;
};

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function normalizeKey(value?: string | null) {
  return String(value || "").trim();
}

function renderFieldType(value?: string | null) {
  const key = normalizeKey(value).toLowerCase();
  return FIELD_TYPE_LABELS[key] || displayText(value);
}

function rawText(record: AiPhoneCustomerFieldItem, key: string) {
  const value = record.rawPayload?.[key];
  return value === undefined || value === null ? "" : String(value);
}

function resolveCategory(record: AiPhoneCustomerFieldItem) {
  return record.fieldCategory || rawText(record, "tagText");
}

function renderCategory(record: AiPhoneCustomerFieldItem) {
  const value = resolveCategory(record);
  const key = normalizeKey(value).toUpperCase();
  const label = FIELD_CATEGORY_LABELS[key] || displayText(value);
  const color = value.includes("自定义") || key === "CUSTOM" || key === "USER" ? "green" : value.includes("固定") || key === "FIXED" ? "red" : "purple";
  return <Tag color={color}>{label}</Tag>;
}

function isFixedField(record: AiPhoneCustomerFieldItem) {
  const category = resolveCategory(record);
  const rawTag = String(record.rawPayload?.tag ?? record.rawPayload?.fieldTag ?? "").trim();
  return category.includes("固定") || normalizeKey(category).toUpperCase() === "FIXED" || rawTag === "1";
}

function optionCount(options: unknown) {
  if (Array.isArray(options)) {
    return options.length;
  }
  if (options && typeof options === "object") {
    return Object.keys(options).length;
  }
  return 0;
}

function normalizeOptions(options: unknown) {
  if (!Array.isArray(options)) {
    return [];
  }
  return options
    .map((item) => {
      if (typeof item === "string") {
        return { label: item };
      }
      if (item && typeof item === "object") {
        const source = item as Record<string, unknown>;
        const label = String(source.label ?? source.value ?? "").trim();
        return label ? { label } : null;
      }
      return null;
    })
    .filter((item): item is { label: string } => Boolean(item));
}

function resolveInputType(record: AiPhoneCustomerFieldItem) {
  const rawInputType = Number(record.rawPayload?.inputType);
  if (Number.isFinite(rawInputType) && rawInputType > 0) {
    return rawInputType;
  }
  return FIELD_TYPE_VALUE_BY_TEXT[String(record.fieldType || "")] || 1;
}

function buildUpdatePayload(
  record: AiPhoneCustomerFieldItem,
  patch: Partial<Pick<FieldFormValues, "required" | "enable">>,
) {
  const inputType = resolveInputType(record);
  return {
    fieldName: record.fieldName || rawText(record, "fieldName") || rawText(record, "name"),
    inputType,
    fieldType: FIELD_TYPE_OPTIONS.find((item) => item.value === inputType)?.label || renderFieldType(record.fieldType),
    itemEnums: normalizeOptions(record.options || record.rawPayload?.itemEnums).map((item) => ({ label: item.label, value: item.label })),
    required: patch.required ?? record.isRequired,
    enable: patch.enable ?? record.enabled,
    remark: rawText(record, "remark"),
  };
}

function previewControl(values?: Partial<FieldFormValues>) {
  const inputType = values?.inputType || 1;
  const options = (values?.itemEnums || []).filter((item) => item?.label);
  if (inputType === 3) {
    return (
      <Radio.Group disabled>
        <Space direction="vertical">
          {options.length ? options.map((item) => <Radio key={item.label}>{item.label}</Radio>) : <Radio>选项</Radio>}
        </Space>
      </Radio.Group>
    );
  }
  if (inputType === 4) {
    return (
      <Checkbox.Group disabled>
        <Space direction="vertical">
          {options.length ? options.map((item) => <Checkbox key={item.label}>{item.label}</Checkbox>) : <Checkbox>选项</Checkbox>}
        </Space>
      </Checkbox.Group>
    );
  }
  return <Input disabled placeholder="字段内容预览" />;
}

export default function AiPhoneCustomerFieldPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneCustomerFieldItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [quickUpdatingIds, setQuickUpdatingIds] = useState<number[]>([]);
  const [keyword, setKeyword] = useState("");
  const [searchKeyword, setSearchKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [editingField, setEditingField] = useState<AiPhoneCustomerFieldItem | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [form] = Form.useForm<FieldFormValues>();
  const watchedValues = Form.useWatch([], form);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneCustomerFields({
        keyword: searchKeyword || undefined,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载AI客户参数配置失败");
    } finally {
      setLoading(false);
    }
  }, [messageApi, page, pageSize, searchKeyword]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleSync() {
    setSyncing(true);
    try {
      const result = await syncAiPhoneCustomerFields();
      messageApi.success(
        `同步完成：拉取 ${result.fetchedCount} 个，新增 ${result.createdCount} 个，更新 ${result.updatedCount} 个`,
      );
      setPage(1);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步AI客户参数配置失败");
    } finally {
      setSyncing(false);
    }
  }

  function handleSearch() {
    setPage(1);
    setSearchKeyword(keyword.trim());
  }

  function handleReset() {
    setKeyword("");
    setSearchKeyword("");
    setPage(1);
  }

  async function openEditDrawer(record: AiPhoneCustomerFieldItem) {
    if (isFixedField(record)) {
      messageApi.warning("固定字段不可编辑");
      return;
    }
    setDrawerOpen(true);
    setDetailLoading(true);
    try {
      const detail = await fetchAiPhoneCustomerFieldDetail(record.id);
      setEditingField(detail);
      form.setFieldsValue({
        fieldName: detail.fieldName || "",
        inputType: resolveInputType(detail),
        itemEnums: normalizeOptions(detail.options || detail.rawPayload?.itemEnums),
        required: detail.isRequired,
        enable: detail.enabled,
        remark: rawText(detail, "remark"),
      });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载字段详情失败");
      setDrawerOpen(false);
    } finally {
      setDetailLoading(false);
    }
  }

  async function submitEdit() {
    if (!editingField) return;
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await updateAiPhoneCustomerField(editingField.id, {
        fieldName: values.fieldName,
        inputType: values.inputType,
        fieldType: FIELD_TYPE_OPTIONS.find((item) => item.value === values.inputType)?.label,
        itemEnums: (values.itemEnums || []).map((item) => ({ label: item.label, value: item.label })),
        required: values.required,
        enable: values.enable,
        remark: values.remark,
      });
      messageApi.success("字段已更新");
      setDrawerOpen(false);
      setEditingField(null);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新字段失败");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete(record: AiPhoneCustomerFieldItem) {
    if (isFixedField(record)) {
      messageApi.warning("固定字段不可删除");
      return;
    }
    setLoading(true);
    try {
      await deleteAiPhoneCustomerField(record.id);
      messageApi.success("字段已删除");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除字段失败");
    } finally {
      setLoading(false);
    }
  }

  async function quickUpdateField(record: AiPhoneCustomerFieldItem, patch: Partial<Pick<FieldFormValues, "required" | "enable">>) {
    if (isFixedField(record)) {
      messageApi.warning("固定字段不可编辑");
      return;
    }
    setQuickUpdatingIds((current) => [...current, record.id]);
    try {
      await updateAiPhoneCustomerField(record.id, buildUpdatePayload(record, patch));
      messageApi.success("字段状态已更新");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新字段状态失败");
    } finally {
      setQuickUpdatingIds((current) => current.filter((id) => id !== record.id));
    }
  }

  const columns = useMemo<TableColumnsType<AiPhoneCustomerFieldItem>>(
    () => [
      {
        title: "字段名称",
        dataIndex: "fieldName",
        width: 180,
        render: (value: string | null | undefined) => displayText(value),
      },
      {
        title: "字段标识",
        dataIndex: "fieldKey",
        width: 180,
        render: (value: string | null | undefined, record) => displayText(value || record.externalId),
      },
      {
        title: "字段类型",
        dataIndex: "fieldType",
        width: 150,
        render: (value: string | null | undefined) => renderFieldType(value),
      },
      {
        title: "字段分类",
        dataIndex: "fieldCategory",
        width: 140,
        render: (_: string | null | undefined, record) => renderCategory(record),
      },
      {
        title: "是否必填",
        dataIndex: "isRequired",
        width: 120,
        render: (value: boolean, record) => (
          <PermissionControl permission="ai-phone:customer-field:update" fallback={value ? <Tag color="blue">是</Tag> : <Tag>否</Tag>}>
            <Switch
              size="small"
              checked={value}
              checkedChildren="是"
              unCheckedChildren="否"
              disabled={isFixedField(record)}
              loading={quickUpdatingIds.includes(record.id)}
              onChange={(checked) => quickUpdateField(record, { required: checked })}
            />
          </PermissionControl>
        ),
      },
      {
        title: "启用状态",
        dataIndex: "enabled",
        width: 120,
        render: (value: boolean, record) => (
          <PermissionControl permission="ai-phone:customer-field:update" fallback={value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag>}>
            <Switch
              size="small"
              checked={value}
              checkedChildren="启用"
              unCheckedChildren="停用"
              disabled={isFixedField(record)}
              loading={quickUpdatingIds.includes(record.id)}
              onChange={(checked) => quickUpdateField(record, { enable: checked })}
            />
          </PermissionControl>
        ),
      },
      {
        title: "选项数",
        dataIndex: "options",
        width: 100,
        render: (value: unknown) => optionCount(value),
      },
      {
        title: "最近更新时间",
        dataIndex: "thirdUpdatedAt",
        width: 180,
        render: (_: string | null | undefined, record) => (
          <Tooltip title={`同步时间：${formatDateTime(record.lastSyncedAt)}`}>
            <span>{formatDateTime(record.thirdUpdatedAt || record.updatedAt)}</span>
          </Tooltip>
        ),
      },
      {
        title: "操作",
        key: "actions",
        width: 150,
        render: (_: unknown, record) => isFixedField(record) ? (
          <Tag color="red">固定字段</Tag>
        ) : (
          <Space size={4} className="prototype-table-actions">
            <PermissionControl permission="ai-phone:customer-field:update">
              <Button
                size="small"
                color="default"
                variant="filled"
                icon={<Edit3 size={14} />}
                onClick={() => openEditDrawer(record)}
              >
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="ai-phone:customer-field:delete">
              <Popconfirm
                title="确认删除字段？"
                description="删除后会同步删除AI手机后台字段。"
                okText="删除"
                cancelText="取消"
                onConfirm={() => handleDelete(record)}
              >
                <Button size="small" color="danger" variant="filled" icon={<Trash2 size={14} />}>
                  删除
                </Button>
              </Popconfirm>
            </PermissionControl>
          </Space>
        ),
      },
    ],
    [loadData, messageApi, quickUpdatingIds],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="AI客户参数配置"
        actions={
          <PermissionControl permission="ai-phone:customer-field:sync">
            <Button
              type="primary"
              icon={<RefreshCcw size={16} />}
              loading={syncing}
              onClick={handleSync}
            >
              同步字段
            </Button>
          </PermissionControl>
        }
      />
      <AiPhoneCustomerConfigTabs />

      <div className="prototype-toolbar mb-3">
        <Space wrap>
          <Input
            allowClear
            placeholder="搜索字段名称/标识/类型"
            style={{ width: 260 }}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            onPressEnter={handleSearch}
          />
          <Button icon={<Search size={16} />} onClick={handleSearch}>
            查询
          </Button>
          <Button onClick={handleReset}>重置</Button>
        </Space>
      </div>

      <DataTable<AiPhoneCustomerFieldItem>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          onChange: (nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          },
        }}
      />

      <Drawer
        width={960}
        title="编辑字段"
        open={drawerOpen}
        destroyOnHidden
        onClose={() => setDrawerOpen(false)}
        footer={
          <div className="flex justify-end gap-2">
            <Button onClick={() => setDrawerOpen(false)}>取消</Button>
            <PermissionControl permission="ai-phone:customer-field:update">
              <Button type="primary" loading={submitting} onClick={submitEdit}>
                更新
              </Button>
            </PermissionControl>
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-6 md:grid-cols-[1fr_440px]">
          <Form form={form} layout="vertical" disabled={detailLoading || submitting} initialValues={{ required: false, enable: true, itemEnums: [] }}>
            <Form.Item
              label="字段名称"
              name="fieldName"
              rules={[
                { required: true, message: "请输入字段名称" },
                { max: 128, message: "字段名称不能超过 128 个字符" },
              ]}
            >
              <Input placeholder="请输入字段名称" />
            </Form.Item>
            <Form.Item label="字段类型" name="inputType" rules={[{ required: true, message: "请选择字段类型" }]}>
              <Select options={FIELD_TYPE_OPTIONS} placeholder="请选择字段类型" />
            </Form.Item>
            {[3, 4].includes(watchedValues?.inputType || 0) ? (
              <Form.List name="itemEnums">
                {(fields, { add, remove }) => (
                  <div className="mb-4">
                    <div className="mb-2 text-sm text-slate-700">选项配置</div>
                    <Space direction="vertical" className="w-full">
                      {fields.map((field, index) => (
                        <Space key={field.key} align="baseline" className="w-full">
                          <Form.Item
                            {...field}
                            name={[field.name, "label"]}
                            rules={[{ required: true, message: "请输入选项" }]}
                            className="mb-0 flex-1"
                          >
                            <Input placeholder="请输入选项" style={{ width: 330 }} />
                          </Form.Item>
                          {index === fields.length - 1 ? (
                            <PermissionControl permission="ai-phone:customer-field:update">
                              <Button type="text" icon={<Plus size={15} />} onClick={() => add({ label: "" })} />
                            </PermissionControl>
                          ) : null}
                          <PermissionControl permission="ai-phone:customer-field:update">
                            <Button type="text" danger icon={<Trash2 size={15} />} onClick={() => remove(field.name)} />
                          </PermissionControl>
                        </Space>
                      ))}
                      {!fields.length ? (
                        <PermissionControl permission="ai-phone:customer-field:update">
                          <Button icon={<Plus size={15} />} onClick={() => add({ label: "" })}>
                            添加选项
                          </Button>
                        </PermissionControl>
                      ) : null}
                    </Space>
                  </div>
                )}
              </Form.List>
            ) : null}
            <div className="grid grid-cols-2 gap-8">
              <Form.Item label="是否必填" name="required" valuePropName="checked">
                <Switch />
              </Form.Item>
              <Form.Item label="启用状态" name="enable" valuePropName="checked">
                <Switch />
              </Form.Item>
            </div>
            <Form.Item label="备注说明" name="remark" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
              <Input.TextArea rows={4} placeholder="请输入备注说明" />
            </Form.Item>
          </Form>

          <div className="rounded-md bg-slate-50 p-4">
            <div className="mb-3 text-base font-semibold text-slate-900">字段预览</div>
            <div className="mb-2 text-sm text-slate-700">
              {FIELD_TYPE_OPTIONS.find((item) => item.value === watchedValues?.inputType)?.label || "单行文本"}：
            </div>
            <div className="min-h-[120px] rounded-md border border-dashed border-slate-300 bg-white p-4">
              {previewControl(watchedValues)}
            </div>
          </div>
        </div>
      </Drawer>
    </div>
  );
}
