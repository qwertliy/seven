import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import {
  createWorkDirection,
  createWorkLevel,
  createWorkType,
  fetchWorkDimensionTree,
  fetchWorkDirections,
  fetchWorkLevels,
  fetchWorkTypes,
  updateWorkDirection,
  updateWorkDirectionStatus,
  updateWorkLevel,
  updateWorkLevelStatus,
  updateWorkType,
  updateWorkTypeStatus,
  type StatusValue,
  type WorkDirectionFormPayload,
  type WorkDirectionItem,
  type WorkDimensionTreeNode,
  type WorkLevelFormPayload,
  type WorkLevelItem,
  type WorkTypeFormPayload,
  type WorkTypeItem,
} from "@/api/certificates";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/pages/auth/PermissionPage/index.css";
import "@/styles/common.css";
import Select from "@/components/Select";

type ActiveTab = "types" | "levels" | "directions";

type TypeModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; record: WorkTypeItem };

type LevelModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; record: WorkLevelItem };

type DirectionModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; record: WorkDirectionItem };

type TypeFormValues = {
  name: string;
  code?: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

type LevelFormValues = {
  workTypeId?: string;
  name: string;
  code?: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

type DirectionFormValues = {
  workTypeId?: string;
  workLevelId?: string;
  name: string;
  code?: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

type LevelFilters = {
  keyword: string;
  workTypeId?: string;
  status?: StatusValue;
};

type DirectionFilters = {
  keyword: string;
  workTypeId?: string;
  workLevelId?: string;
  status?: StatusValue;
};

const statusOptions = [
  { value: "ACTIVE", label: "启用" },
  { value: "DISABLED", label: "禁用" },
] satisfies Array<{ value: StatusValue; label: string }>;

function statusTag(status: StatusValue) {
  return status === "ACTIVE" ? (
    <StatusTag variant="success" label="启用" />
  ) : (
    <StatusTag variant="danger" label="禁用" />
  );
}

function formatDate(raw?: string) {
  if (!raw) return "-";
  try {
    return new Date(raw).toLocaleString("zh-CN", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return raw;
  }
}

function TypeFormModal({
  mode,
  record,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  record?: WorkTypeItem;
  onClose: () => void;
  onSaved: (item: WorkTypeItem) => void;
}) {
  const [form] = Form.useForm<TypeFormValues>();
  const [saving, setSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: WorkTypeFormPayload = {
        name: values.name.trim(),
        code: values.code?.trim() || undefined,
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createWorkType(payload)
          : await updateWorkType(record!.id, payload);
      onSaved(saved);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      form.setFields([
        {
          name: "name",
          errors: [error instanceof Error ? error.message : "保存失败"],
        },
      ]);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      width={520}
      title={mode === "create" ? "新增工种" : "编辑工种"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={saving} onClick={handleSubmit}>
            确认保存
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          name: record?.name ?? "",
          code: record?.code ?? "",
          sort: record?.sort ?? 0,
          status: record?.status ?? "ACTIVE",
          remark: record?.remark ?? "",
        }}
      >
        <Form.Item
          name="name"
          label="工种名称"
          rules={[{ required: true, message: "工种名称不能为空" }]}
        >
          <Input placeholder="请输入工种名称" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <Form.Item name="code" label="工种编码">
              <Input placeholder="留空自动生成" />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="sort" label="排序">
              <InputNumber min={0} precision={0} className="w-100" />
            </Form.Item>
          </div>
        </div>
        <Form.Item name="status" label="状态">
          <Select searchMode="off" options={statusOptions} />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="选填" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function LevelFormModal({
  mode,
  record,
  tree,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  record?: WorkLevelItem;
  tree: WorkDimensionTreeNode[];
  onClose: () => void;
  onSaved: (item: WorkLevelItem) => void;
}) {
  const [form] = Form.useForm<LevelFormValues>();
  const [saving, setSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: WorkLevelFormPayload = {
        workTypeId: Number(values.workTypeId),
        name: values.name.trim(),
        code: values.code?.trim() || undefined,
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createWorkLevel(payload)
          : await updateWorkLevel(record!.id, payload);
      onSaved(saved);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      form.setFields([
        {
          name: "name",
          errors: [error instanceof Error ? error.message : "保存失败"],
        },
      ]);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      width={560}
      title={mode === "create" ? "新增等级" : "编辑等级"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={saving} onClick={handleSubmit}>
            确认保存
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          workTypeId: record?.workTypeId
            ? String(record.workTypeId)
            : undefined,
          name: record?.name ?? "",
          code: record?.code ?? "",
          sort: record?.sort ?? 0,
          status: record?.status ?? "ACTIVE",
          remark: record?.remark ?? "",
        }}
      >
        <Form.Item
          name="workTypeId"
          label="所属工种"
          rules={[{ required: true, message: "请选择工种" }]}
        >
          <Select
            options={tree.map((item) => ({
              value: String(item.id),
              label: item.name,
            }))}
            placeholder="请选择工种"
          />
        </Form.Item>
        <Form.Item
          name="name"
          label="等级名称"
          rules={[{ required: true, message: "等级名称不能为空" }]}
        >
          <Input placeholder="请输入等级名称" />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <Form.Item name="code" label="等级编码">
              <Input placeholder="留空自动生成" />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="sort" label="排序">
              <InputNumber min={0} precision={0} className="w-100" />
            </Form.Item>
          </div>
        </div>
        <Form.Item name="status" label="状态">
          <Select searchMode="off" options={statusOptions} />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="选填" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function DirectionFormModal({
  mode,
  record,
  tree,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  record?: WorkDirectionItem;
  tree: WorkDimensionTreeNode[];
  onClose: () => void;
  onSaved: (item: WorkDirectionItem) => void;
}) {
  const [form] = Form.useForm<DirectionFormValues>();
  const [saving, setSaving] = useState(false);
  const workTypeId = Form.useWatch("workTypeId", form);
  const currentType = useMemo(
    () => tree.find((item) => String(item.id) === workTypeId),
    [tree, workTypeId]
  );

  useEffect(() => {
    form.setFieldsValue({
      workTypeId: record?.workTypeId ? String(record.workTypeId) : undefined,
      workLevelId: record?.workLevelId ? String(record.workLevelId) : undefined,
      name: record?.name ?? "",
      code: record?.code ?? "",
      sort: record?.sort ?? 0,
      status: record?.status ?? "ACTIVE",
      remark: record?.remark ?? "",
    });
  }, [form, record]);

  useEffect(() => {
    const currentFormWorkTypeId = form.getFieldValue("workTypeId");
    const currentFormWorkLevelId = form.getFieldValue("workLevelId");

    if (!currentFormWorkTypeId) {
      if (currentFormWorkLevelId) {
        form.setFieldValue("workLevelId", undefined);
      }
      return;
    }

    const selectedType = tree.find(
      (item) => String(item.id) === String(currentFormWorkTypeId)
    );
    if (
      currentFormWorkLevelId &&
      !(selectedType?.levels ?? []).some(
        (item) => String(item.id) === String(currentFormWorkLevelId)
      )
    ) {
      form.setFieldValue("workLevelId", undefined);
    }
  }, [form, tree, workTypeId]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: WorkDirectionFormPayload = {
        workTypeId: Number(values.workTypeId),
        workLevelId: values.workLevelId
          ? Number(values.workLevelId)
          : undefined,
        name: values.name.trim(),
        code: values.code?.trim() || undefined,
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createWorkDirection(payload)
          : await updateWorkDirection(record!.id, payload);
      onSaved(saved);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      form.setFields([
        {
          name: "name",
          errors: [error instanceof Error ? error.message : "保存失败"],
        },
      ]);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      width={620}
      title={mode === "create" ? "新增方向" : "编辑方向"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={saving} onClick={handleSubmit}>
            确认保存
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{ status: "ACTIVE", sort: 0 }}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <Form.Item
              name="workTypeId"
              label="所属工种"
              rules={[{ required: true, message: "请选择工种" }]}
            >
              <Select
                placeholder="请选择工种"
                options={tree.map((item) => ({
                  value: String(item.id),
                  label: item.name,
                }))}
              />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="workLevelId" label="所属等级">
              <Select
                allowClear
                placeholder="可不选"
                disabled={!workTypeId}
                options={(currentType?.levels ?? []).map((item) => ({
                  value: String(item.id),
                  label: item.name,
                }))}
              />
            </Form.Item>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4">
          <div>
            <Form.Item
              name="name"
              label="方向名称"
              rules={[{ required: true, message: "方向名称不能为空" }]}
            >
              <Input placeholder="请输入方向名称" />
            </Form.Item>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <Form.Item name="code" label="方向编码">
              <Input placeholder="留空自动生成" />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="sort" label="排序">
              <InputNumber min={0} precision={0} className="w-100" />
            </Form.Item>
          </div>
        </div>
        <Form.Item name="status" label="状态">
          <Select searchMode="off" options={statusOptions} />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="选填" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function CertificateBasicConfigPage() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("types");
  const [loading, setLoading] = useState(false);
  const [tree, setTree] = useState<WorkDimensionTreeNode[]>([]);
  const [types, setTypes] = useState<WorkTypeItem[]>([]);
  const [levels, setLevels] = useState<WorkLevelItem[]>([]);
  const [directions, setDirections] = useState<WorkDirectionItem[]>([]);
  const [typeModal, setTypeModal] = useState<TypeModalState>({ type: "none" });
  const [levelModal, setLevelModal] = useState<LevelModalState>({
    type: "none",
  });
  const [directionModal, setDirectionModal] = useState<DirectionModalState>({
    type: "none",
  });
  const [levelDraft, setLevelDraft] = useState<LevelFilters>({
    keyword: "",
    status: undefined,
  });
  const [levelFilters, setLevelFilters] = useState<LevelFilters>({
    keyword: "",
    status: undefined,
  });
  const [directionDraft, setDirectionDraft] = useState<DirectionFilters>({
    keyword: "",
    status: undefined,
  });
  const [directionFilters, setDirectionFilters] = useState<DirectionFilters>({
    keyword: "",
    status: undefined,
  });

  useEffect(() => {
    if (!directionDraft.workTypeId) {
      setDirectionDraft((prev) => ({ ...prev, workLevelId: undefined }));
    } else {
      const currentType = tree.find(
        (item) => String(item.id) === directionDraft.workTypeId
      );
      if (
        directionDraft.workLevelId &&
        !(currentType?.levels ?? []).some(
          (item) => String(item.id) === directionDraft.workLevelId
        )
      ) {
        setDirectionDraft((prev) => ({ ...prev, workLevelId: undefined }));
      }
    }
  }, [directionDraft.workLevelId, directionDraft.workTypeId, tree]);

  async function refresh() {
    setLoading(true);
    try {
      const [treeData, typeData, levelData, directionData] = await Promise.all([
        fetchWorkDimensionTree(),
        fetchWorkTypes(),
        fetchWorkLevels({
          keyword: levelFilters.keyword || undefined,
          workTypeId: levelFilters.workTypeId
            ? Number(levelFilters.workTypeId)
            : undefined,
          status: levelFilters.status,
        }),
        fetchWorkDirections({
          keyword: directionFilters.keyword || undefined,
          workTypeId: directionFilters.workTypeId
            ? Number(directionFilters.workTypeId)
            : undefined,
          workLevelId: directionFilters.workLevelId
            ? Number(directionFilters.workLevelId)
            : undefined,
          status: directionFilters.status,
        }),
      ]);
      setTree(treeData);
      setTypes(typeData);
      setLevels(levelData);
      setDirections(directionData);
    } catch (error) {
      message.error(
        error instanceof Error ? error.message : "加载基础配置失败"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, [levelFilters, directionFilters]);

  const directionType = useMemo(
    () => tree.find((item) => String(item.id) === directionDraft.workTypeId),
    [directionDraft.workTypeId, tree]
  );

  const typeColumns: TableColumnsType<WorkTypeItem> = [
    { title: "工种名称", dataIndex: "name", width: 180 },
    { title: "工种编码", dataIndex: "code", width: 160 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: StatusValue) => statusTag(value),
    },
    { title: "排序", dataIndex: "sort", width: 100 },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 170,
      render: (value?: string) => formatDate(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="work-type:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setTypeModal({ type: "edit", record })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="work-type:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () => {
                try {
                  await updateWorkTypeStatus(
                    record.id,
                    record.status === "ACTIVE" ? "DISABLED" : "ACTIVE"
                  );
                  await refresh();
                  message.success("状态已更新");
                } catch (error) {
                  message.error(
                    error instanceof Error ? error.message : "更新状态失败"
                  );
                }
              }}
            >
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const levelColumns: TableColumnsType<WorkLevelItem> = [
    { title: "等级名称", dataIndex: "name", width: 180 },
    { title: "等级编码", dataIndex: "code", width: 160 },
    { title: "所属工种", dataIndex: "workTypeName", width: 160 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: StatusValue) => statusTag(value),
    },
    { title: "排序", dataIndex: "sort", width: 100 },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 170,
      render: (value?: string) => formatDate(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="work-level:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setLevelModal({ type: "edit", record })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="work-level:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () => {
                try {
                  await updateWorkLevelStatus(
                    record.id,
                    record.status === "ACTIVE" ? "DISABLED" : "ACTIVE"
                  );
                  await refresh();
                  message.success("状态已更新");
                } catch (error) {
                  message.error(
                    error instanceof Error ? error.message : "更新状态失败"
                  );
                }
              }}
            >
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const directionColumns: TableColumnsType<WorkDirectionItem> = [
    { title: "方向名称", dataIndex: "name", width: 180 },
    { title: "方向编码", dataIndex: "code", width: 160 },
    { title: "所属工种", dataIndex: "workTypeName", width: 160 },
    {
      title: "所属等级",
      dataIndex: "workLevelName",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: StatusValue) => statusTag(value),
    },
    { title: "排序", dataIndex: "sort", width: 100 },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 170,
      render: (value?: string) => formatDate(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="work-direction:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setDirectionModal({ type: "edit", record })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="work-direction:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () => {
                try {
                  await updateWorkDirectionStatus(
                    record.id,
                    record.status === "ACTIVE" ? "DISABLED" : "ACTIVE"
                  );
                  await refresh();
                  message.success("状态已更新");
                } catch (error) {
                  message.error(
                    error instanceof Error ? error.message : "更新状态失败"
                  );
                }
              }}
            >
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="证书基础配置"
        actions={
          <>
            {activeTab === "types" && (
              <PermissionControl permission="work-type:create">
                <Button
                  type="primary"
                  icon={<i className="bi bi-plus-lg" />}
                  onClick={() => setTypeModal({ type: "create" })}
                >
                  新增工种
                </Button>
              </PermissionControl>
            )}
            {activeTab === "levels" && (
              <PermissionControl permission="work-level:create">
                <Button
                  type="primary"
                  icon={<i className="bi bi-plus-lg" />}
                  onClick={() => setLevelModal({ type: "create" })}
                >
                  新增等级
                </Button>
              </PermissionControl>
            )}
            {activeTab === "directions" && (
              <PermissionControl permission="work-direction:create">
                <Button
                  type="primary"
                  icon={<i className="bi bi-plus-lg" />}
                  onClick={() => setDirectionModal({ type: "create" })}
                >
                  新增方向
                </Button>
              </PermissionControl>
            )}
          </>
        }
      />

      <div className="prototype-tab-nav mb-4">
        <button
          type="button"
          className={`prototype-tab-item${
            activeTab === "types" ? " active" : ""
          }`}
          onClick={() => setActiveTab("types")}
        >
          工种管理
        </button>
        <button
          type="button"
          className={`prototype-tab-item${
            activeTab === "levels" ? " active" : ""
          }`}
          onClick={() => setActiveTab("levels")}
        >
          等级管理
        </button>
        <button
          type="button"
          className={`prototype-tab-item${
            activeTab === "directions" ? " active" : ""
          }`}
          onClick={() => setActiveTab("directions")}
        >
          方向管理
        </button>
      </div>

      {activeTab === "types" && (
        <div className="prototype-table-card">
          <DataTable
            rowKey="id"
            loading={loading}
            columns={typeColumns}
            dataSource={types}
            className="prototype-ant-table"
            pagination={false}
          />
        </div>
      )}

      {activeTab === "levels" && (
        <>
          <div className="prototype-filter-card">
            <div className="grid grid-cols-1 gap-3 items-end md:grid-cols-2 xl:grid-cols-6">
              <div className="xl:col-span-2">
                <label className="prototype-filter-label">关键字</label>
                <Input
                  allowClear
                  placeholder="搜索等级名称"
                  value={levelDraft.keyword}
                  onChange={(event) =>
                    setLevelDraft((prev) => ({
                      ...prev,
                      keyword: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="xl:col-span-2">
                <label className="prototype-filter-label">工种</label>
                <Select
                  allowClear
                  placeholder="全部"
                  value={levelDraft.workTypeId}
                  options={tree.map((item) => ({
                    value: String(item.id),
                    label: item.name,
                  }))}
                  onChange={(value) =>
                    setLevelDraft((prev) => ({ ...prev, workTypeId: value }))
                  }
                />
              </div>
              <div className="xl:col-span-1">
                <label className="prototype-filter-label">状态</label>
                <Select
                  searchMode="off"
                  allowClear
                  placeholder="全部"
                  value={levelDraft.status}
                  options={statusOptions}
                  onChange={(value) =>
                    setLevelDraft((prev) => ({ ...prev, status: value }))
                  }
                />
              </div>
              <div className="xl:col-span-1">
                <label className="prototype-filter-label">操作</label>
                <Space size={8} wrap>
                  <Button
                    type="primary"
                    onClick={() => setLevelFilters({ ...levelDraft })}
                  >
                    <i className="bi bi-search" /> 查询
                  </Button>
                  <Button
                    onClick={() => {
                      const next = { keyword: "", status: undefined };
                      setLevelDraft(next);
                      setLevelFilters(next);
                    }}
                  >
                    重置
                  </Button>
                </Space>
              </div>
            </div>
          </div>
          <div className="prototype-table-card">
            <DataTable
              rowKey="id"
              loading={loading}
              columns={levelColumns}
              dataSource={levels}
              className="prototype-ant-table"
              pagination={false}
            />
          </div>
        </>
      )}

      {activeTab === "directions" && (
        <>
          <div className="prototype-filter-card">
            <div className="grid grid-cols-1 gap-3 items-end md:grid-cols-2 xl:grid-cols-8">
              <div className="xl:col-span-2">
                <label className="prototype-filter-label">关键字</label>
                <Input
                  allowClear
                  placeholder="搜索方向名称"
                  value={directionDraft.keyword}
                  onChange={(event) =>
                    setDirectionDraft((prev) => ({
                      ...prev,
                      keyword: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="xl:col-span-2">
                <label className="prototype-filter-label">工种</label>
                <Select
                  allowClear
                  placeholder="全部"
                  value={directionDraft.workTypeId}
                  options={tree.map((item) => ({
                    value: String(item.id),
                    label: item.name,
                  }))}
                  onChange={(value) =>
                    setDirectionDraft((prev) => ({
                      ...prev,
                      workTypeId: value,
                      workLevelId: undefined,
                    }))
                  }
                />
              </div>
              <div className="xl:col-span-2">
                <label className="prototype-filter-label">等级</label>
                <Select
                  allowClear
                  placeholder="全部"
                  value={directionDraft.workLevelId}
                  disabled={!directionDraft.workTypeId}
                  options={(directionType?.levels ?? []).map((item) => ({
                    value: String(item.id),
                    label: item.name,
                  }))}
                  onChange={(value) =>
                    setDirectionDraft((prev) => ({
                      ...prev,
                      workLevelId: value,
                    }))
                  }
                />
              </div>
              <div className="xl:col-span-1">
                <label className="prototype-filter-label">状态</label>
                <Select
                  searchMode="off"
                  allowClear
                  placeholder="全部"
                  value={directionDraft.status}
                  options={statusOptions}
                  onChange={(value) =>
                    setDirectionDraft((prev) => ({ ...prev, status: value }))
                  }
                />
              </div>
              <div className="xl:col-span-1">
                <label className="prototype-filter-label">操作</label>
                <Space size={8} wrap>
                  <Button
                    type="primary"
                    onClick={() => setDirectionFilters({ ...directionDraft })}
                  >
                    <i className="bi bi-search" /> 查询
                  </Button>
                  <Button
                    onClick={() => {
                      const next = { keyword: "", status: undefined };
                      setDirectionDraft(next);
                      setDirectionFilters(next);
                    }}
                  >
                    重置
                  </Button>
                </Space>
              </div>
            </div>
          </div>
          <div className="prototype-table-card">
            <DataTable
              rowKey="id"
              loading={loading}
              columns={directionColumns}
              dataSource={directions}
              className="prototype-ant-table"
              scroll={{ x: 1400 }}
              pagination={false}
            />
          </div>
        </>
      )}

      {typeModal.type === "create" && (
        <TypeFormModal
          mode="create"
          onClose={() => setTypeModal({ type: "none" })}
          onSaved={(item) => {
            setTypeModal({ type: "none" });
            setTypes((prev) => [item, ...prev]);
            void refresh();
            message.success("工种新增成功");
          }}
        />
      )}
      {typeModal.type === "edit" && (
        <TypeFormModal
          mode="edit"
          record={typeModal.record}
          onClose={() => setTypeModal({ type: "none" })}
          onSaved={(item) => {
            setTypeModal({ type: "none" });
            setTypes((prev) =>
              prev.map((current) => (current.id === item.id ? item : current))
            );
            void refresh();
            message.success("工种更新成功");
          }}
        />
      )}

      {levelModal.type === "create" && (
        <LevelFormModal
          mode="create"
          tree={tree}
          onClose={() => setLevelModal({ type: "none" })}
          onSaved={(item) => {
            setLevelModal({ type: "none" });
            setLevels((prev) => [item, ...prev]);
            void refresh();
            message.success("等级新增成功");
          }}
        />
      )}
      {levelModal.type === "edit" && (
        <LevelFormModal
          mode="edit"
          record={levelModal.record}
          tree={tree}
          onClose={() => setLevelModal({ type: "none" })}
          onSaved={(item) => {
            setLevelModal({ type: "none" });
            setLevels((prev) =>
              prev.map((current) => (current.id === item.id ? item : current))
            );
            void refresh();
            message.success("等级更新成功");
          }}
        />
      )}

      {directionModal.type === "create" && (
        <DirectionFormModal
          mode="create"
          tree={tree}
          onClose={() => setDirectionModal({ type: "none" })}
          onSaved={(item) => {
            setDirectionModal({ type: "none" });
            setDirections((prev) => [item, ...prev]);
            void refresh();
            message.success("方向新增成功");
          }}
        />
      )}
      {directionModal.type === "edit" && (
        <DirectionFormModal
          mode="edit"
          record={directionModal.record}
          tree={tree}
          onClose={() => setDirectionModal({ type: "none" })}
          onSaved={(item) => {
            setDirectionModal({ type: "none" });
            setDirections((prev) =>
              prev.map((current) => (current.id === item.id ? item : current))
            );
            void refresh();
            message.success("方向更新成功");
          }}
        />
      )}
    </div>
  );
}

export default CertificateBasicConfigPage;
