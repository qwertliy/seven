import { useEffect, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Space, Switch, Table, Tag, message, type TableColumnsType } from "antd";
import {
  createFieldDefinition,
  createFieldOption,
  fetchFieldDefinitions,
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

type FieldManagementPageProps = {
  embedded?: boolean;
};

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
  const [editingField, setEditingField] = useState<FieldDefinitionItem | null>(null);
  const [fieldModalOpen, setFieldModalOpen] = useState(false);
  const [optionTarget, setOptionTarget] = useState<FieldDefinitionItem | null>(null);
  const [editingOption, setEditingOption] = useState<FieldManagementOption | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFieldDefinitions({ keyword: keyword || undefined, page, pageSize });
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
    { title: "来源", dataIndex: "sourceType", width: 140 },
    { title: "排序", dataIndex: "sort", width: 80 },
    { title: "状态", dataIndex: "status", width: 100, render: (value: string) => <Tag color={value === "ACTIVE" ? "green" : "default"}>{value === "ACTIVE" ? "启用" : "禁用"}</Tag> },
    { title: "选项数", width: 90, render: (_, record) => record.options.length },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:field:update">
            <Button size="small" onClick={() => { setEditingField(record); setFieldModalOpen(true); }}>编辑</Button>
          </PermissionControl>
          <PermissionControl permission="settings:field-option:create">
            <Button size="small" type="primary" onClick={() => { setOptionTarget(record); setEditingOption(null); }}>新增选项</Button>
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
            <div className="text-base font-semibold text-slate-900">数据字典</div>
            <div className="mt-1 text-xs text-slate-500">维护可配置字段、中文名称、颜色、排序和启停状态</div>
          </div>
          <PermissionControl permission="settings:field:create">
            <Button type="primary" icon={<i className="bi bi-plus-lg" />} onClick={() => { setEditingField(null); setFieldModalOpen(true); }}>新增字段</Button>
          </PermissionControl>
        </div>
      ) : (
        <PageHeader
          title="数据字典"
          actions={
            <PermissionControl permission="settings:field:create">
              <Button type="primary" icon={<i className="bi bi-plus-lg" />} onClick={() => { setEditingField(null); setFieldModalOpen(true); }}>新增字段</Button>
            </PermissionControl>
          }
        />
      )}
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="字段名称 / 编码" />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <Table<FieldDefinitionItem>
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
                      color={option.status === "ACTIVE" ? option.color || "blue" : "default"}
                      className="cursor-pointer"
                      onClick={() => { setOptionTarget(record); setEditingOption(option); }}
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
        onCancel={() => { setFieldModalOpen(false); setEditingField(null); }}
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
        initialValues={editingOption}
        onCancel={() => { setOptionTarget(null); setEditingOption(null); }}
        onSubmit={async (payload) => {
          if (!optionTarget) return;
          if (editingOption) {
            await updateFieldOption(optionTarget.id, editingOption.id, payload);
          } else {
            await createFieldOption(optionTarget.id, payload);
          }
          messageApi.success("选项已保存");
          setOptionTarget(null);
          setEditingOption(null);
          setQueryKey((previous) => previous + 1);
        }}
      />
    </div>
  );
}

function FieldModal({ open, initialValues, onCancel, onSubmit }: {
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
      sourceType: initialValues?.sourceType ?? "manual",
      isSystem: initialValues?.isSystem ?? false,
      sort: initialValues?.sort ?? 0,
      status: initialValues?.status ?? "ACTIVE",
      remark: initialValues?.remark,
    });
  }, [form, initialValues, open]);
  const submit = async () => onSubmit(await form.validateFields());
  return (
    <Modal destroyOnHidden open={open} title={initialValues ? "编辑字段" : "新增字段"} onCancel={onCancel} onOk={submit}>
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item label="字段编码" name="fieldCode" rules={[{ required: !initialValues, message: "请输入字段编码" }]}>
          <Input disabled={Boolean(initialValues)} placeholder="例如 CLUE_CHANNEL" />
        </Form.Item>
        <Form.Item label="字段名称" name="fieldName" rules={[{ required: true, message: "请输入字段名称" }]}>
          <Input placeholder="请输入字段名称" />
        </Form.Item>
        <Form.Item label="业务类型" name="bizType"><Input /></Form.Item>
        <Form.Item label="来源类型" name="sourceType"><Input /></Form.Item>
        <Form.Item label="系统字段" name="isSystem" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item label="排序" name="sort"><InputNumber className="w-full" /></Form.Item>
        <Form.Item label="状态" name="status"><Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "禁用", value: "DISABLED" }]} /></Form.Item>
      </Form>
    </Modal>
  );
}

function OptionModal({ open, field, initialValues, onCancel, onSubmit }: {
  open: boolean;
  field: FieldDefinitionItem | null;
  initialValues: FieldManagementOption | null;
  onCancel: () => void;
  onSubmit: (payload: FieldOptionPayload) => Promise<void>;
}) {
  const [form] = Form.useForm<FieldOptionPayload>();
  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      optionValue: initialValues?.optionValue ?? "",
      optionLabel: initialValues?.optionLabel ?? "",
      color: initialValues?.color,
      sort: initialValues?.sort ?? 0,
      status: initialValues?.status ?? "ACTIVE",
      remark: initialValues?.remark,
    });
  }, [form, initialValues, open]);
  const submit = async () => onSubmit(await form.validateFields());
  return (
    <Modal destroyOnHidden open={open} title={`${field?.fieldName || ""}选项`} onCancel={onCancel} onOk={submit}>
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <Form.Item label="选项值" name="optionValue" rules={[{ required: true, message: "请输入选项值" }]}><Input /></Form.Item>
        <Form.Item label="中文名称" name="optionLabel" rules={[{ required: true, message: "请输入中文名称" }]}><Input /></Form.Item>
        <Form.Item label="颜色" name="color"><Input placeholder="例如 blue / #1677ff" /></Form.Item>
        <Form.Item label="排序" name="sort"><InputNumber className="w-full" /></Form.Item>
        <Form.Item label="状态" name="status"><Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "禁用", value: "DISABLED" }]} /></Form.Item>
      </Form>
    </Modal>
  );
}

export default FieldManagementPage;
