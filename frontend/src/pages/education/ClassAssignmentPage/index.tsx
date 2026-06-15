import { useCallback, useEffect, useMemo, useState, type Key } from "react";
import { Button, Card, Form, Input, Modal, Select, Space, Tabs, Tag, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  backfillEducationClassAssignments,
  batchAssignEducationClassStudents,
  batchRetryEducationClassAssignments,
  fetchEducationClassAssignmentStats,
  fetchEducationClassAssignments,
  fetchEducationClassRules,
  fetchEducationClasses,
  retryEducationClassAssignment,
  type EducationClassAssignmentRecord,
  type EducationClassAssignmentStatus,
  type EducationClassItem,
  type EducationClassRuleItem,
} from "@/api/educationClasses";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import { formatDateTimeSecond } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";

const STATUS_LABELS: Record<EducationClassAssignmentStatus, string> = {
  SUCCESS: "已自动分班",
  FAILED: "待分班",
  IGNORED: "已手动分班",
};

const PENDING_STATUS_OPTIONS = [{ label: "待分班", value: "FAILED" }];
const ASSIGNED_STATUS_OPTIONS = [
  { label: "已自动分班", value: "SUCCESS" },
  { label: "已手动分班", value: "IGNORED" },
];

const STATS_META = [
  { key: "pendingCount", label: "待分班" },
  { key: "autoAssignedCount", label: "已自动分班" },
  { key: "manualAssignedCount", label: "已手动分班" },
] as const;

type TabKey = "pending" | "assigned";

type ClassAssignmentStats = {
  pendingCount: number;
  autoAssignedCount: number;
  manualAssignedCount: number;
  totalCount: number;
};

type ListState = {
  items: EducationClassAssignmentRecord[];
  loading: boolean;
  page: number;
  pageSize: number;
  total: number;
  selectedRowKeys: Key[];
};

type AssignMode = "assign" | "reassign";

function createListState(): ListState {
  return { items: [], loading: false, page: 1, pageSize: 10, total: 0, selectedRowKeys: [] };
}

function statusTag(status: EducationClassAssignmentStatus) {
  const color = status === "SUCCESS" ? "green" : status === "FAILED" ? "red" : "blue";
  return <Tag color={color}>{STATUS_LABELS[status] || status}</Tag>;
}

function ClassAssignmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [pendingFilterForm] = Form.useForm();
  const [assignedFilterForm] = Form.useForm();
  const [batchAssignForm] = Form.useForm<{ classId?: number }>();
  const [activeTab, setActiveTab] = useState<TabKey>("pending");
  const [pendingState, setPendingState] = useState<ListState>(() => createListState());
  const [assignedState, setAssignedState] = useState<ListState>(() => createListState());
  const [statsLoading, setStatsLoading] = useState(false);
  const [stats, setStats] = useState<ClassAssignmentStats>({ pendingCount: 0, autoAssignedCount: 0, manualAssignedCount: 0, totalCount: 0 });
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [ruleOptions, setRuleOptions] = useState<EducationClassRuleItem[]>([]);
  const [classOptions, setClassOptions] = useState<EducationClassItem[]>([]);
  const [batchRetrying, setBatchRetrying] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [retryingRecordId, setRetryingRecordId] = useState<number | null>(null);
  const [batchAssigning, setBatchAssigning] = useState(false);
  const [assignModalOpen, setAssignModalOpen] = useState(false);
  const [assignMode, setAssignMode] = useState<AssignMode>("assign");
  const [assignRecordIds, setAssignRecordIds] = useState<number[]>([]);

  const loadProducts = useCallback(async (keyword?: string) => {
    const data = await fetchCourseProductOptions({ keyword, page: 1, pageSize: 50 });
    setProductOptions(data.items);
  }, []);

  const loadRules = useCallback(async (keyword?: string) => {
    const data = await fetchEducationClassRules({ keyword, page: 1, pageSize: 50 });
    setRuleOptions(data.items);
  }, []);

  const loadClasses = useCallback(async (keyword?: string) => {
    const data = await fetchEducationClasses({ keyword, status: "ACTIVE", page: 1, pageSize: 50 });
    setClassOptions(data.items);
  }, []);

  const loadStats = useCallback(async () => {
    setStatsLoading(true);
    try {
      setStats(await fetchEducationClassAssignmentStats());
    } finally {
      setStatsLoading(false);
    }
  }, []);

  const loadRecords = useCallback(
    async (tab: TabKey, nextPage = 1, nextPageSize = 10) => {
      const isPending = tab === "pending";
      const form = isPending ? pendingFilterForm : assignedFilterForm;
      const updateState = isPending ? setPendingState : setAssignedState;
      updateState((state) => ({ ...state, loading: true }));
      try {
        const values = form.getFieldsValue();
        const data = await fetchEducationClassAssignments({
          keyword: values.keyword,
          productId: values.productId,
          ruleId: values.ruleId,
          status: values.status,
          assignmentScope: isPending ? "PENDING" : "ASSIGNED",
          page: nextPage,
          pageSize: nextPageSize,
        });
        updateState((state) => ({
          ...state,
          items: data.items,
          page: data.page,
          pageSize: data.pageSize,
          total: data.total,
          loading: false,
        }));
      } catch (error) {
        updateState((state) => ({ ...state, loading: false }));
        throw error;
      }
    },
    [assignedFilterForm, pendingFilterForm],
  );

  const refreshTab = useCallback(
    async (tab: TabKey, nextPage?: number, nextPageSize?: number) => {
      await Promise.all([loadStats(), loadRecords(tab, nextPage, nextPageSize)]);
    },
    [loadRecords, loadStats],
  );

  const refreshAll = useCallback(async () => {
    await Promise.all([loadStats(), loadRecords("pending", 1, 10), loadRecords("assigned", 1, 10)]);
  }, [loadRecords, loadStats]);

  const updateSelectedKeys = useCallback((tab: TabKey, keys: Key[]) => {
    const updateState = tab === "pending" ? setPendingState : setAssignedState;
    updateState((state) => ({ ...state, selectedRowKeys: keys }));
  }, []);

  const clearSelectedKeys = useCallback((tab: TabKey) => {
    updateSelectedKeys(tab, []);
  }, [updateSelectedKeys]);

  const retryRecord = useCallback(
    async (record: EducationClassAssignmentRecord) => {
      setRetryingRecordId(record.id);
      try {
        await retryEducationClassAssignment(record.id);
        messageApi.success("已重试自动分班记录");
        await refreshTab("pending", pendingState.page, pendingState.pageSize);
      } finally {
        setRetryingRecordId(null);
      }
    },
    [messageApi, pendingState.page, pendingState.pageSize, refreshTab],
  );

  async function batchRetry() {
    if (!pendingState.selectedRowKeys.length) {
      messageApi.warning("请选择待分班记录");
      return;
    }
    setBatchRetrying(true);
    try {
      const result = await batchRetryEducationClassAssignments(pendingState.selectedRowKeys.map(Number));
      messageApi.success(`批量重试完成，成功${result.successCount}条`);
      clearSelectedKeys("pending");
      await refreshTab("pending", pendingState.page, pendingState.pageSize);
    } finally {
      setBatchRetrying(false);
    }
  }

  async function backfillAssignments() {
    setBackfilling(true);
    try {
      const result = await backfillEducationClassAssignments();
      messageApi.success(`补偿完成，成功${result.successCount}条，待分班${result.failedCount}条`);
      await refreshTab("pending", 1, pendingState.pageSize);
    } finally {
      setBackfilling(false);
    }
  }

  const openAssignModal = useCallback(
    (mode: AssignMode, recordIds: Key[]) => {
      const nextSelected = recordIds.map(Number);
      if (!nextSelected.length) {
        messageApi.warning(mode === "assign" ? "请选择要分班的记录" : "请选择要重新分班的记录");
        return;
      }
      setAssignMode(mode);
      setAssignRecordIds(nextSelected);
      batchAssignForm.resetFields();
      setAssignModalOpen(true);
      void loadClasses();
    },
    [batchAssignForm, loadClasses, messageApi],
  );

  async function submitAssign() {
    const values = await batchAssignForm.validateFields();
    setBatchAssigning(true);
    try {
      const result = await batchAssignEducationClassStudents({ classId: values.classId!, recordIds: assignRecordIds });
      messageApi.success(`${assignMode === "assign" ? "分班" : "重新分班"}完成，成功${result.successCount}条，失败${result.failedCount}条`);
      setAssignModalOpen(false);
      setAssignRecordIds([]);
      clearSelectedKeys(assignMode === "assign" ? "pending" : "assigned");
      await Promise.all([
        loadStats(),
        loadRecords("pending", pendingState.page, pendingState.pageSize),
        loadRecords("assigned", assignedState.page, assignedState.pageSize),
      ]);
    } finally {
      setBatchAssigning(false);
    }
  }

  useEffect(() => {
    void loadProducts();
    void loadRules();
    void refreshAll();
  }, [loadProducts, loadRules, refreshAll]);

  const baseColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      { title: "状态", dataIndex: "status", width: 120, render: (value: EducationClassAssignmentStatus) => statusTag(value) },
      { title: "订单号", dataIndex: "orderNo", width: 170, render: (value) => value || "" },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 190,
        render: (_, record) =>
          record.studentId || record.studentName ? (
            <StudentProfilePopover studentId={record.studentId} name={record.studentName || ""} phone={record.phone} />
          ) : (
            ""
          ),
      },
      { title: "产品", dataIndex: "productName", width: 190, render: (value) => value || "" },
      { title: "证书", dataIndex: "certificateName", width: 170, render: (value) => value || "" },
      { title: "分班规则", dataIndex: "ruleName", width: 160, render: (value) => value || "" },
      { title: "班级", dataIndex: "className", width: 160, render: (value) => value || "" },
      {
        title: "班主任",
        dataIndex: "headTeacherName",
        width: 150,
        render: (_, record) => (record.headTeacherId ? <UserProfilePopover userId={record.headTeacherId} name={record.headTeacherName || ""} /> : ""),
      },
      { title: "失败原因", dataIndex: "failureReason", width: 260, ellipsis: true, render: (value) => value || "" },
      { title: "重试次数", dataIndex: "retryCount", width: 100, render: (value) => value || 0 },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
      { title: "处理时间", dataIndex: "handledAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    ],
    [],
  );

  const pendingColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      ...baseColumns,
      {
        title: "操作",
        key: "actions",
        width: 220,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:class-assignment:retry">
              <Button size="small" color="default" variant="filled" loading={retryingRecordId === record.id} onClick={() => void retryRecord(record)}>
                重试
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:class-assignment:batch-assign">
              <Button size="small" color="default" variant="filled" onClick={() => openAssignModal("assign", [record.id])}>
                班主任分配
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [baseColumns, openAssignModal, retryRecord, retryingRecordId],
  );

  const assignedColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      ...baseColumns,
      {
        title: "操作",
        key: "actions",
        width: 150,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:class-assignment:batch-assign">
              <Button size="small" color="default" variant="filled" onClick={() => openAssignModal("reassign", [record.id])}>
                重新分班
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [baseColumns, openAssignModal],
  );

  function filterFormNode(tab: TabKey) {
    const form = tab === "pending" ? pendingFilterForm : assignedFilterForm;
    const current = tab === "pending" ? pendingState : assignedState;
    const statusOptions = tab === "pending" ? PENDING_STATUS_OPTIONS : ASSIGNED_STATUS_OPTIONS;
    return (
      <Form form={form} className="prototype-filter-card" onKeyDown={submitOnEnter(() => refreshTab(tab, 1, current.pageSize))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-5">
          <Form.Item name="keyword" label="关键词" className="mb-0">
            <Input allowClear placeholder="订单号 / 学员 / 手机号" />
          </Form.Item>
          <Form.Item name="productId" label="产品" className="mb-0">
            <Select
              allowClear
              showSearch
              filterOption={false}
              options={productOptions.map((item) => ({ label: item.productName, value: item.id }))}
              placeholder="全部产品"
              onSearch={loadProducts}
            />
          </Form.Item>
          <Form.Item name="ruleId" label="分班规则" className="mb-0">
            <Select
              allowClear
              showSearch
              filterOption={false}
              options={ruleOptions.map((item) => ({ label: item.ruleName, value: item.id }))}
              placeholder="全部规则"
              onSearch={loadRules}
            />
          </Form.Item>
          <Form.Item name="status" label="状态" className="mb-0">
            <Select allowClear options={statusOptions} placeholder="全部状态" />
          </Form.Item>
          <div className="flex items-end justify-end gap-3">
            <Button type="primary" icon={<SearchOutlined />} onClick={() => refreshTab(tab, 1, current.pageSize)}>
              查询
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                form.resetFields();
                void refreshTab(tab, 1, current.pageSize);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </Form>
    );
  }

  function tableNode(tab: TabKey) {
    const current = tab === "pending" ? pendingState : assignedState;
    return (
      <div className="prototype-table-card">
        <DataTable<EducationClassAssignmentRecord>
          rowKey="id"
          columns={tab === "pending" ? pendingColumns : assignedColumns}
          dataSource={current.items}
          loading={current.loading}
          rowSelection={{
            selectedRowKeys: current.selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: (keys) => updateSelectedKeys(tab, keys),
            getCheckboxProps: (record) => ({ disabled: tab === "pending" ? record.status !== "FAILED" : record.status === "FAILED" }),
          }}
          pagination={{ current: current.page, pageSize: current.pageSize, total: current.total, showSizeChanger: true }}
          onChange={(pagination) => refreshTab(tab, pagination.current || 1, pagination.pageSize || 10)}
        />
      </div>
    );
  }

  function tabActions() {
    if (activeTab === "pending") {
      return (
        <Space wrap>
          <Button icon={<ReloadOutlined />} onClick={() => refreshTab("pending", pendingState.page, pendingState.pageSize)}>
            刷新
          </Button>
          <PermissionControl permission="education:class-assignment:batch-assign">
            <Button type="primary" onClick={() => openAssignModal("assign", pendingState.selectedRowKeys)} disabled={!pendingState.selectedRowKeys.length}>
              批量分班
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:class-assignment:retry">
            <Button type="primary" loading={batchRetrying} onClick={batchRetry} disabled={!pendingState.selectedRowKeys.length}>
              批量重试
            </Button>
          </PermissionControl>
          <PermissionControl permission="education:class-assignment:backfill">
            <Button type="primary" loading={backfilling} onClick={backfillAssignments}>
              补偿未分班订单
            </Button>
          </PermissionControl>
        </Space>
      );
    }
    return (
      <Space wrap>
        <Button icon={<ReloadOutlined />} onClick={() => refreshTab("assigned", assignedState.page, assignedState.pageSize)}>
          刷新
        </Button>
        <PermissionControl permission="education:class-assignment:batch-assign">
          <Button type="primary" onClick={() => openAssignModal("reassign", assignedState.selectedRowKeys)} disabled={!assignedState.selectedRowKeys.length}>
            批量重新分班
          </Button>
        </PermissionControl>
      </Space>
    );
  }

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="分班管理" actions={tabActions()} />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        {STATS_META.map((item) => (
          <Card key={item.key} size="small" loading={statsLoading}>
            <div className="text-sm text-slate-500">{item.label}</div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">{stats[item.key]}</div>
          </Card>
        ))}
      </div>

      <Tabs
        activeKey={activeTab}
        onChange={(key) => setActiveTab(key as TabKey)}
        items={[
          {
            key: "pending",
            label: "待分班管理",
            children: (
              <>
                {filterFormNode("pending")}
                {tableNode("pending")}
              </>
            ),
          },
          {
            key: "assigned",
            label: "已分班记录",
            children: (
              <>
                {filterFormNode("assigned")}
                {tableNode("assigned")}
              </>
            ),
          },
        ]}
      />

      <Modal
        title={assignMode === "assign" ? "批量分班" : "重新分班"}
        open={assignModalOpen}
        confirmLoading={batchAssigning}
        onOk={() => void submitAssign()}
        onCancel={() => setAssignModalOpen(false)}
        destroyOnHidden
      >
        <Form form={batchAssignForm} layout="vertical" onKeyDown={submitOnEnter(submitAssign)}>
          <Form.Item name="classId" label="班主任班级" rules={[{ required: true, message: "请选择班主任班级" }]}>
            <Select
              showSearch
              allowClear
              filterOption={false}
              placeholder="请选择班主任班级"
              options={classOptions.map((item) => ({
                label: `${item.className} / ${item.headTeacherName}`,
                value: item.id,
              }))}
              onSearch={loadClasses}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default ClassAssignmentPage;
