import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Switch,
  message,
  type TableColumnsType,
} from "antd";
import {
  createCertificate,
  fetchCertificates,
  fetchWorkDimensionTree,
  updateCertificate,
  updateCertificateStatus,
  type CertificateFormPayload,
  type CertificateItem,
  type StatusValue,
  type WorkDimensionTreeNode,
} from "@/api/certificates";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import Select from "@/components/Select";

type FilterValues = {
  keyword: string;
  workTypeId?: string;
  workLevelId?: string;
  workDirectionId?: string;
  status?: StatusValue;
};

type ModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; record: CertificateItem };

type CertificateFormValues = {
  certificateName: string;
  certificateShortName?: string;
  certificateCategory?: string;
  workTypeId?: string;
  workLevelId?: string;
  workDirectionId?: string;
  issuer?: string;
  validityPeriod?: number;
  renewalRequired: boolean;
  renewalPeriod?: number;
  status: StatusValue;
  description?: string;
  remark?: string;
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

function getDefaultCertificateShortName(certificateName?: string) {
  const normalized = certificateName?.trim() || "";
  const knownTokens = ["消防设施操作员", "注册消防工程师", "消防工程师", "安全工程师", "应急救援员"];
  return knownTokens.find((token) => normalized.includes(token)) || normalized.slice(0, 12);
}

function CertificateFormModal({
  mode,
  record,
  tree,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  record?: CertificateItem;
  tree: WorkDimensionTreeNode[];
  onClose: () => void;
  onSaved: (item: CertificateItem) => void;
}) {
  const [form] = Form.useForm<CertificateFormValues>();
  const [saving, setSaving] = useState(false);
  const initialCertificateShortName = record?.certificateShortName?.trim() || getDefaultCertificateShortName(record?.certificateName);
  const [autoShortName, setAutoShortName] = useState(() => (mode === "create" ? initialCertificateShortName : ""));
  const workTypeId = Form.useWatch("workTypeId", form);
  const workLevelId = Form.useWatch("workLevelId", form);
  const renewalRequired = Form.useWatch("renewalRequired", form);
  const certificateName = Form.useWatch("certificateName", form);

  const currentType = useMemo(
    () => tree.find((item) => String(item.id) === workTypeId),
    [tree, workTypeId]
  );
  const levelOptions = useMemo(
    () =>
      (currentType?.levels ?? []).map((item) => ({
        value: String(item.id),
        label: item.name,
      })),
    [currentType]
  );
  const directionOptions = useMemo(() => {
    if (!currentType) return [];
    return currentType.directions
      .filter((item) => {
        if (!workLevelId) {
          return item.workLevelId == null;
        }
        return (
          item.workLevelId == null || String(item.workLevelId) === workLevelId
        );
      })
      .map((item) => ({ value: String(item.id), label: item.name }));
  }, [currentType, workLevelId]);

  useEffect(() => {
    if (!workTypeId) {
      form.setFieldsValue({
        workLevelId: undefined,
        workDirectionId: undefined,
      });
      return;
    }
    if (
      workLevelId &&
      !levelOptions.some((item) => item.value === String(workLevelId))
    ) {
      form.setFieldsValue({
        workLevelId: undefined,
        workDirectionId: undefined,
      });
      return;
    }
    const directionId = form.getFieldValue("workDirectionId");
    if (
      directionId &&
      !directionOptions.some((item) => item.value === String(directionId))
    ) {
      form.setFieldValue("workDirectionId", undefined);
    }
  }, [directionOptions, form, levelOptions, workLevelId, workTypeId]);

  useEffect(() => {
    if (mode === "edit" && !autoShortName) return;
    const currentShortName = form.getFieldValue("certificateShortName")?.trim();
    if (currentShortName && currentShortName !== autoShortName) return;
    const nextShortName = getDefaultCertificateShortName(certificateName);
    form.setFieldValue("certificateShortName", nextShortName);
    setAutoShortName(nextShortName);
  }, [autoShortName, certificateName, form, mode]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: CertificateFormPayload = {
        certificateName: values.certificateName.trim(),
        certificateShortName: values.certificateShortName?.trim() || getDefaultCertificateShortName(values.certificateName),
        certificateCategory: values.certificateCategory?.trim() || undefined,
        workTypeId: Number(values.workTypeId),
        workLevelId: values.workLevelId
          ? Number(values.workLevelId)
          : undefined,
        workDirectionId: values.workDirectionId
          ? Number(values.workDirectionId)
          : undefined,
        issuer: values.issuer?.trim() || undefined,
        validityPeriod: values.validityPeriod ?? undefined,
        renewalRequired: values.renewalRequired,
        renewalPeriod: values.renewalRequired
          ? values.renewalPeriod ?? undefined
          : undefined,
        status: values.status,
        description: values.description?.trim() || undefined,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createCertificate(payload)
          : await updateCertificate(record!.id, payload);
      onSaved(saved);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      form.setFields([
        {
          name: "certificateName",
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
      width={760}
      title={mode === "create" ? "新增证书" : "编辑证书"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "certificate:create" : "certificate:update"}>
            <Button type="primary" loading={saving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          certificateName: record?.certificateName ?? "",
          certificateShortName: initialCertificateShortName,
          certificateCategory: record?.certificateCategory ?? "",
          workTypeId: record?.workTypeId
            ? String(record.workTypeId)
            : undefined,
          workLevelId: record?.workLevelId
            ? String(record.workLevelId)
            : undefined,
          workDirectionId: record?.workDirectionId
            ? String(record.workDirectionId)
            : undefined,
          issuer: record?.issuer ?? "",
          validityPeriod: record?.validityPeriod,
          renewalRequired: record?.renewalRequired ?? false,
          renewalPeriod: record?.renewalPeriod,
          status: record?.status ?? "ACTIVE",
          description: record?.description ?? "",
          remark: record?.remark ?? "",
        }}
      >
        <Form.Item
          name="certificateName"
          label="证书名称"
          rules={[{ required: true, message: "证书名称不能为空" }]}
        >
          <Input placeholder="请输入证书名称" />
        </Form.Item>
        <Form.Item
          name="certificateShortName"
          label="证书简称"
          rules={[{ required: true, message: "证书简称不能为空" }, { max: 64, message: "证书简称不能超过64个字符" }]}
        >
          <Input placeholder="默认根据证书名称自动生成，可手动调整" onChange={() => setAutoShortName("")} />
        </Form.Item>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <Form.Item name="certificateCategory" label="证书类别">
              <Input placeholder="如：职业资格 / 上岗证 / 执业资格" />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="issuer" label="发证机构">
              <Input placeholder="请输入发证机构" />
            </Form.Item>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <Form.Item
              name="workTypeId"
              label="工种"
              rules={[{ required: true, message: "请选择工种" }]}
            >
              <Select
                allowClear
                placeholder="请选择工种"
                options={tree.map((item) => ({
                  value: String(item.id),
                  label: item.name,
                }))}
              />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="workLevelId" label="等级">
              <Select
                allowClear
                placeholder="可不选"
                options={levelOptions}
                disabled={!workTypeId}
              />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="workDirectionId" label="方向">
              <Select
                allowClear
                placeholder="可不选"
                options={directionOptions}
                disabled={!workTypeId}
              />
            </Form.Item>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <Form.Item name="validityPeriod" label="有效期（月）">
              <InputNumber
                min={1}
                precision={0}
                className="w-full"
                placeholder="如：36"
              />
            </Form.Item>
          </div>
          <div>
            <Form.Item
              name="renewalRequired"
              label="是否续证"
              valuePropName="checked"
            >
              <Switch checkedChildren="需要" unCheckedChildren="不需要" />
            </Form.Item>
          </div>
          <div>
            <Form.Item
              name="renewalPeriod"
              label="续证周期（月）"
              rules={
                renewalRequired
                  ? [{ required: true, message: "请填写续证周期" }]
                  : []
              }
            >
              <InputNumber
                min={1}
                precision={0}
                className="w-full"
                disabled={!renewalRequired}
                placeholder="如：36"
              />
            </Form.Item>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <Form.Item name="status" label="状态">
              <Select searchMode="off" options={statusOptions} />
            </Form.Item>
          </div>
          <div>
            <Form.Item name="remark" label="备注">
              <Input placeholder="选填" />
            </Form.Item>
          </div>
        </div>
        <Form.Item name="description" label="说明">
          <Input.TextArea rows={3} placeholder="补充说明、适用范围等" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function CertificatePage() {
  const [loading, setLoading] = useState(false);
  const [tree, setTree] = useState<WorkDimensionTreeNode[]>([]);
  const [data, setData] = useState<CertificateItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [filters, setFilters] = useState<FilterValues>({
    keyword: "",
    status: undefined,
  });
  const [draftFilters, setDraftFilters] = useState<FilterValues>({
    keyword: "",
    status: undefined,
  });
  const [modal, setModal] = useState<ModalState>({ type: "none" });

  const currentType = useMemo(
    () => tree.find((item) => String(item.id) === draftFilters.workTypeId),
    [draftFilters.workTypeId, tree]
  );
  const draftLevelOptions = useMemo(
    () =>
      (currentType?.levels ?? []).map((item) => ({
        value: String(item.id),
        label: item.name,
      })),
    [currentType]
  );
  const draftDirectionOptions = useMemo(() => {
    if (!currentType) return [];
    return currentType.directions
      .filter((item) => {
        if (!draftFilters.workLevelId) return true;
        return (
          item.workLevelId == null ||
          String(item.workLevelId) === draftFilters.workLevelId
        );
      })
      .map((item) => ({ value: String(item.id), label: item.name }));
  }, [currentType, draftFilters.workLevelId]);

  async function loadBaseData() {
    const [treeData, listData] = await Promise.all([
      fetchWorkDimensionTree(),
      fetchCertificates({
        keyword: filters.keyword || undefined,
        workTypeId: filters.workTypeId ? Number(filters.workTypeId) : undefined,
        workLevelId: filters.workLevelId
          ? Number(filters.workLevelId)
          : undefined,
        workDirectionId: filters.workDirectionId
          ? Number(filters.workDirectionId)
          : undefined,
        status: filters.status,
        page,
        pageSize,
      }),
    ]);
    setTree(treeData);
    setData(listData.items);
    setTotal(listData.total);
  }

  async function refresh() {
    setLoading(true);
    try {
      await loadBaseData();
    } catch (error) {
      message.error(
        error instanceof Error ? error.message : "加载证书数据失败"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, [filters, page, pageSize]);

  useEffect(() => {
    setDraftFilters((prev) => {
      const next = { ...prev };
      if (!next.workTypeId) {
        next.workLevelId = undefined;
        next.workDirectionId = undefined;
        return next;
      }
      if (
        next.workLevelId &&
        !draftLevelOptions.some((item) => item.value === next.workLevelId)
      ) {
        next.workLevelId = undefined;
        next.workDirectionId = undefined;
      } else if (
        next.workDirectionId &&
        !draftDirectionOptions.some(
          (item) => item.value === next.workDirectionId
        )
      ) {
        next.workDirectionId = undefined;
      }
      return next;
    });
  }, [draftDirectionOptions, draftLevelOptions]);

  const columns: TableColumnsType<CertificateItem> = [
    { title: "证书名称", dataIndex: "certificateName", width: 180 },
    { title: "证书简称", dataIndex: "certificateShortName", width: 130, render: (value?: string) => value || "-" },
    { title: "证书编码", dataIndex: "certificateCode", width: 150 },
    {
      title: "工种",
      dataIndex: "workTypeName",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "等级",
      dataIndex: "workLevelName",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "方向",
      dataIndex: "workDirectionName",
      width: 160,
      render: (value?: string) => value || "-",
    },
    {
      title: "发证机构",
      dataIndex: "issuer",
      width: 180,
      render: (value?: string) => value || "-",
    },
    {
      title: "有效期",
      dataIndex: "validityPeriod",
      width: 110,
      render: (value?: number) => (value ? `${value}个月` : "-"),
    },
    {
      title: "续证",
      dataIndex: "renewalRequired",
      width: 120,
      render: (_, record) =>
        record.renewalRequired
          ? `需要${
              record.renewalPeriod ? `（${record.renewalPeriod}个月）` : ""
            }`
          : "不需要",
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: StatusValue) => statusTag(value),
    },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 170,
      render: (value?: string) => formatDate(value),
    },
    {
      title: "操作",
      key: "actions",
      fixed: "right",
      width: 180,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="certificate:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setModal({ type: "edit", record })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="certificate:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () => {
                try {
                  const nextStatus =
                    record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
                  await updateCertificateStatus(record.id, nextStatus);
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
        title="证书管理"
        actions={
          <PermissionControl permission="certificate:create">
            <Button type="primary" onClick={() => setModal({ type: "create" })}>
              新增证书
            </Button>
          </PermissionControl>
        }
      />

      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 gap-3 items-end md:grid-cols-2 xl:grid-cols-10">
          <div className="xl:col-span-2">
            <label className="prototype-filter-label">关键字</label>
            <Input
              allowClear
              placeholder="搜索证书名称 / 编码"
              value={draftFilters.keyword}
              onChange={(event) =>
                setDraftFilters((prev) => ({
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
              value={draftFilters.workTypeId}
              options={tree.map((item) => ({
                value: String(item.id),
                label: item.name,
              }))}
              onChange={(value) =>
                setDraftFilters((prev) => ({
                  ...prev,
                  workTypeId: value,
                  workLevelId: undefined,
                  workDirectionId: undefined,
                }))
              }
            />
          </div>
          <div className="xl:col-span-2">
            <label className="prototype-filter-label">等级</label>
            <Select
              allowClear
              placeholder="全部"
              value={draftFilters.workLevelId}
              options={draftLevelOptions}
              disabled={!draftFilters.workTypeId}
              onChange={(value) =>
                setDraftFilters((prev) => ({
                  ...prev,
                  workLevelId: value,
                  workDirectionId: undefined,
                }))
              }
            />
          </div>
          <div className="xl:col-span-2">
            <label className="prototype-filter-label">方向</label>
            <Select
              allowClear
              placeholder="全部"
              value={draftFilters.workDirectionId}
              options={draftDirectionOptions}
              disabled={!draftFilters.workTypeId}
              onChange={(value) =>
                setDraftFilters((prev) => ({ ...prev, workDirectionId: value }))
              }
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">状态</label>
            <Select
              searchMode="off"
              allowClear
              placeholder="全部"
              value={draftFilters.status}
              options={statusOptions}
              onChange={(value) =>
                setDraftFilters((prev) => ({ ...prev, status: value }))
              }
            />
          </div>
          <div className="xl:col-span-1">
            <label className="prototype-filter-label">操作</label>
            <Space size={8} wrap>
              <Button
                type="primary"
                onClick={() => {
                  setPage(1);
                  setFilters({ ...draftFilters });
                }}
              >
                <i className="bi bi-search" /> 查询
              </Button>
              <Button
                onClick={() => {
                  const next = { keyword: "", status: undefined };
                  setDraftFilters(next);
                  setPage(1);
                  setFilters(next);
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
          className="prototype-ant-table"
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={data}
          scroll={{ x: 1500 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </div>

      {modal.type === "create" && (
        <CertificateFormModal
          mode="create"
          tree={tree}
          onClose={() => setModal({ type: "none" })}
          onSaved={() => {
            setModal({ type: "none" });
            message.success("证书新增成功");
            void refresh();
          }}
        />
      )}
      {modal.type === "edit" && (
        <CertificateFormModal
          mode="edit"
          record={modal.record}
          tree={tree}
          onClose={() => setModal({ type: "none" })}
          onSaved={() => {
            setModal({ type: "none" });
            message.success("证书更新成功");
            void refresh();
          }}
        />
      )}
    </div>
  );
}

export default CertificatePage;
