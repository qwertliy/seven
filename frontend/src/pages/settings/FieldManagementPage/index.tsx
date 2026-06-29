import { useEffect, useMemo, useState, type DragEvent } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  ColorPicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Switch,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import {
  createFieldDefinition,
  createFieldOption,
  deleteFieldOption,
  fetchFieldDefinitions,
  sortFieldOptions,
  updateFieldDefinition,
  updateFieldOption,
  type FieldDefinitionItem,
  type FieldDefinitionPayload,
  type FieldManagementOption,
  type FieldOptionPayload,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

type FieldManagementPageProps = { embedded?: boolean };
type MessageApi = ReturnType<typeof message.useMessage>[0];

/**
 * Manage configurable field definitions and dictionary options.
 */
function FieldManagementPage({ embedded = false }: FieldManagementPageProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FieldDefinitionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [editingField, setEditingField] = useState<FieldDefinitionItem | null>(
    null
  );
  const [fieldModalOpen, setFieldModalOpen] = useState(false);
  const [optionTarget, setOptionTarget] = useState<FieldDefinitionItem | null>(
    null
  );

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFieldDefinitions({
        keyword: keyword || undefined,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载字段失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<FieldDefinitionItem> = [
    { title: "字段名称", dataIndex: "fieldName", fixed: "left", width: 160 },
    { title: "字段编码", dataIndex: "fieldCode", width: 180 },
    { title: "排序", dataIndex: "sort", width: 80 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <Tag color={value === "ACTIVE" ? "green" : "default"}>
          {value === "ACTIVE" ? "启用" : "禁用"}
        </Tag>
      ),
    },
    {
      title: "选项数",
      width: 90,
      render: (_, record) => record.options.length,
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:field:update">
            <Button
              size="small"
              onClick={() => {
                setEditingField(record);
                setFieldModalOpen(true);
              }}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl
            anyOf={[
              "settings:field-option:create",
              "settings:field-option:update",
              "settings:field-option:delete",
              "settings:field-option:sort",
            ]}
          >
            <Button
              size="small"
              onClick={() => {
                setOptionTarget(record);
              }}
            >
              选项配置
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className={embedded ? "" : "prototype-page-shell"}>
      {contextHolder}
      {embedded ? (
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="text-base font-semibold text-slate-900">
              数据字典
            </div>
            <div className="mt-1 text-xs text-slate-500">
              维护可配置字段、中文名称、颜色、排序和启停状态
            </div>
          </div>
          <PermissionControl permission="settings:field:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => {
                setEditingField(null);
                setFieldModalOpen(true);
              }}
            >
              新增字段
            </Button>
          </PermissionControl>
        </div>
      ) : (
        <PageHeader
          title="数据字典"
          actions={
            <PermissionControl permission="settings:field:create">
              <Button
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => {
                  setEditingField(null);
                  setFieldModalOpen(true);
                }}
              >
                新增字段
              </Button>
            </PermissionControl>
          }
        />
      )}
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="字段名称 / 编码"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FieldDefinitionItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          expandable={{
            expandedRowRender: (record) => (
              <div className="p-2">
                <Space wrap>
                  {record.options.map((option) => (
                    <Tag
                      key={option.id}
                      color={
                        option.status === "ACTIVE"
                          ? option.color || "blue"
                          : "default"
                      }
                    >
                      {option.optionLabel}({option.optionValue})
                    </Tag>
                  ))}
                </Space>
              </div>
            ),
          }}
          scroll={{ x: 980 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 20);
          }}
        />
      </div>
      <FieldModal
        open={fieldModalOpen}
        initialValues={editingField}
        onCancel={() => {
          setFieldModalOpen(false);
          setEditingField(null);
        }}
        onSubmit={async (payload) => {
          if (editingField) {
            await updateFieldDefinition(editingField.id, payload);
          } else {
            await createFieldDefinition(payload);
          }
          messageApi.success("字段已保存");
          setFieldModalOpen(false);
          setEditingField(null);
          setQueryKey((previous) => previous + 1);
        }}
      />
      <OptionModal
        open={Boolean(optionTarget)}
        field={optionTarget}
        onCancel={() => {
          setOptionTarget(null);
        }}
        messageApi={messageApi}
        onChanged={() => {
          setQueryKey((previous) => previous + 1);
        }}
      />
    </div>
  );
}

function FieldModal({
  open,
  initialValues,
  onCancel,
  onSubmit,
}: {
  open: boolean;
  initialValues: FieldDefinitionItem | null;
  onCancel: () => void;
  onSubmit: (payload: FieldDefinitionPayload) => Promise<void>;
}) {
  const [form] = Form.useForm<FieldDefinitionPayload>();
  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      fieldCode: initialValues?.fieldCode,
      fieldName: initialValues?.fieldName ?? "",
      bizType: initialValues?.bizType ?? "crm_c",
      isSystem: initialValues?.isSystem ?? false,
      sort: initialValues?.sort ?? 0,
      status: initialValues?.status ?? "ACTIVE",
      remark: initialValues?.remark,
    });
  }, [form, initialValues, open]);
  const submit = async () => onSubmit(await form.validateFields());
  return (
    <Modal
      destroyOnHidden
      open={open}
      title={initialValues ? "编辑字段" : "新增字段"}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item
          label="字段编码"
          name="fieldCode"
          rules={[{ required: !initialValues, message: "请输入字段编码" }]}
        >
          <Input
            disabled={Boolean(initialValues)}
            placeholder="例如 CLUE_CHANNEL"
          />
        </Form.Item>
        <Form.Item
          label="字段名称"
          name="fieldName"
          rules={[{ required: true, message: "请输入字段名称" }]}
        >
          <Input placeholder="请输入字段名称" />
        </Form.Item>
        <Form.Item label="业务类型" name="bizType">
          <Input />
        </Form.Item>
        <Form.Item label="系统字段" name="isSystem" valuePropName="checked">
          <Switch />
        </Form.Item>
        <Form.Item label="排序" name="sort">
          <InputNumber className="w-full" />
        </Form.Item>
        <Form.Item label="状态" name="status">
          <Select
            searchMode="off"
            options={[
              { label: "启用", value: "ACTIVE" },
              { label: "禁用", value: "DISABLED" },
            ]}
          />
        </Form.Item>
      </Form>
    </Modal>
  );
}

type OptionConfigModalProps = {
  open: boolean;
  field: FieldDefinitionItem | null;
  messageApi: MessageApi;
  onCancel: () => void;
  onChanged: () => void;
};

function OptionModal({
  open,
  field,
  messageApi,
  onCancel,
  onChanged,
}: OptionConfigModalProps) {
  const [form] = Form.useForm<FieldOptionPayload>();
  const [options, setOptions] = useState<FieldManagementOption[]>([]);
  const [editingOption, setEditingOption] =
    useState<FieldManagementOption | null>(null);
  const [saving, setSaving] = useState(false);
  const [sorting, setSorting] = useState(false);
  const [draggingId, setDraggingId] = useState<number | null>(null);

  useEffect(() => {
    if (!open || !field) return;
    setOptions([...field.options].sort(sortOptions));
    setEditingOption(null);
  }, [field, open]);

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      optionValue: editingOption?.optionValue ?? "",
      optionLabel: editingOption?.optionLabel ?? "",
      color: editingOption?.color,
      sort: editingOption?.sort ?? (options.length + 1) * 10,
      status: editingOption?.status ?? "ACTIVE",
      remark: editingOption?.remark,
    });
  }, [editingOption, form, open, options.length]);

  const sortedOptions = useMemo(() => [...options].sort(sortOptions), [options]);
  const submit = async () => {
    if (!field) return;
    const payload = await form.validateFields();
    setSaving(true);
    try {
      const savedOption = editingOption
        ? await updateFieldOption(field.id, editingOption.id, payload)
        : await createFieldOption(field.id, payload);
      setOptions((current) => {
        const exists = current.some((item) => item.id === savedOption.id);
        const next = exists
          ? current.map((item) => (item.id === savedOption.id ? savedOption : item))
          : [...current, savedOption];
        return next.sort(sortOptions);
      });
      setEditingOption(null);
      form.resetFields();
      messageApi.success("选项已保存");
      onChanged();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存选项失败");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = (option: FieldManagementOption) => {
    if (!field) return;
    Modal.confirm({
      title: "删除选项",
      content: `确认删除选项「${option.optionLabel}」？`,
      okText: "确认删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        try {
          await deleteFieldOption(field.id, option.id);
          setOptions((current) => current.filter((item) => item.id !== option.id));
          if (editingOption?.id === option.id) {
            setEditingOption(null);
            form.resetFields();
          }
          messageApi.success("选项已删除");
          onChanged();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "删除选项失败");
        }
      },
    });
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>, targetId: number) => {
    event.preventDefault();
    if (draggingId === null || draggingId === targetId) {
      setDraggingId(null);
      return;
    }
    setOptions((current) => moveOption(current, draggingId, targetId));
    setDraggingId(null);
  };

  const saveSort = async () => {
    if (!field) return;
    setSorting(true);
    try {
      const savedOptions = await sortFieldOptions(field.id, {
        optionIds: sortedOptions.map((item) => item.id),
      });
      setOptions(savedOptions);
      messageApi.success("排序已保存");
      onChanged();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存排序失败");
    } finally {
      setSorting(false);
    }
  };

  return (
    <Modal
      destroyOnHidden
      open={open}
      title={`${field?.fieldName || ""}选项配置`}
      onCancel={onCancel}
      footer={null}
      width={860}
    >
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-medium text-slate-900">选项列表</div>
            <PermissionControl permission="settings:field-option:sort">
              <Button size="small" loading={sorting} onClick={saveSort}>
                保存排序
              </Button>
            </PermissionControl>
          </div>
          <div className="space-y-2">
            {sortedOptions.length === 0 ? (
              <div className="rounded border border-dashed border-slate-200 p-6 text-center text-sm text-slate-500">
                暂无选项
              </div>
            ) : (
              sortedOptions.map((option, index) => (
                <div
                  key={option.id}
                  draggable
                  onDragStart={() => setDraggingId(option.id)}
                  onDragOver={(event) => event.preventDefault()}
                  onDrop={(event) => handleDrop(event, option.id)}
                  onDragEnd={() => setDraggingId(null)}
                  className={`flex cursor-move items-center gap-3 rounded border px-3 py-2 transition ${
                    draggingId === option.id
                      ? "border-blue-300 bg-blue-50"
                      : "border-slate-200 bg-white hover:border-blue-200"
                  }`}
                >
                  <i className="bi bi-grip-vertical text-slate-400" />
                  <span className="w-8 text-xs text-slate-400">{index + 1}</span>
                  <Tag
                    color={
                      option.status === "ACTIVE"
                        ? option.color || "blue"
                        : "default"
                    }
                    className="m-0 shrink-0"
                  >
                    {option.optionLabel}
                  </Tag>
                  <span className="min-w-0 flex-1 truncate text-sm text-slate-600">
                    {option.optionValue}
                  </span>
                  <PermissionControl permission="settings:field-option:update">
                    <Button
                      size="small"
                      color="default"
                      variant="filled"
                      onClick={() => setEditingOption(option)}
                    >
                      编辑
                    </Button>
                  </PermissionControl>
                  <PermissionControl permission="settings:field-option:delete">
                    <Button
                      size="small"
                      color="danger"
                      variant="filled"
                      onClick={() => handleDelete(option)}
                    >
                      删除
                    </Button>
                  </PermissionControl>
                </div>
              ))
            )}
          </div>
        </div>
        <PermissionControl
          permission={
            editingOption
              ? "settings:field-option:update"
              : "settings:field-option:create"
          }
        >
          <div className="rounded border border-slate-200 bg-slate-50 p-3">
            <div className="mb-3 flex items-center justify-between">
              <div className="text-sm font-medium text-slate-900">
                {editingOption ? "编辑选项" : "新增选项"}
              </div>
              {editingOption ? (
                <PermissionControl permission="settings:field-option:create">
                  <Button
                    size="small"
                    onClick={() => {
                      setEditingOption(null);
                      form.resetFields();
                    }}
                  >
                    新增
                  </Button>
                </PermissionControl>
              ) : null}
            </div>
            <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
              <Form.Item
                label="选项值"
                name="optionValue"
                rules={[{ required: true, message: "请输入选项值" }]}
              >
                <Input />
              </Form.Item>
              <Form.Item
                label="中文名称"
                name="optionLabel"
                rules={[{ required: true, message: "请输入中文名称" }]}
              >
                <Input />
              </Form.Item>
              <Form.Item
                label="颜色"
                name="color"
                getValueFromEvent={(color) => color?.toHexString?.() ?? color}
              >
                <ColorPicker showText />
              </Form.Item>
              <Form.Item label="排序" name="sort">
                <InputNumber className="w-full" min={0} />
              </Form.Item>
              <Form.Item label="状态" name="status">
                <Select
                  searchMode="off"
                  options={[
                    { label: "启用", value: "ACTIVE" },
                    { label: "禁用", value: "DISABLED" },
                  ]}
                />
              </Form.Item>
              <PermissionControl permission={editingOption ? "settings:field-option:update" : "settings:field-option:create"}>
                <Button type="primary" block loading={saving} onClick={submit}>
                  {editingOption ? "保存选项" : "新增选项"}
                </Button>
              </PermissionControl>
            </Form>
          </div>
        </PermissionControl>
      </div>
    </Modal>
  );
}

function sortOptions(
  first: FieldManagementOption,
  second: FieldManagementOption
) {
  return first.sort - second.sort || first.id - second.id;
}

function moveOption(
  options: FieldManagementOption[],
  draggingId: number,
  targetId: number
) {
  const sorted = [...options].sort(sortOptions);
  const fromIndex = sorted.findIndex((item) => item.id === draggingId);
  const toIndex = sorted.findIndex((item) => item.id === targetId);
  if (fromIndex < 0 || toIndex < 0) return sorted;
  const [moving] = sorted.splice(fromIndex, 1);
  sorted.splice(toIndex, 0, moving);
  return sorted.map((item, index) => ({ ...item, sort: index + 1 }));
}

export default FieldManagementPage;
