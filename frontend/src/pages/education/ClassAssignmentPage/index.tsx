import { useCallback, useEffect, useMemo, useState, type Key } from "react";
import { Button, Card, DatePicker, Form, Input, Modal, Select, Space, Tabs, Tag, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import dayjs, { type Dayjs } from "dayjs";
import DataTable from "@/components/DataTable";
import MaskedCopyText from "@/components/MaskedCopyText";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  backfillEducationClassAssignments,
  batchAssignEducationClassStudents,
  batchConfirmEducationClassStudents,
  batchRetryEducationClassAssignments,
  fetchEducationClassAssignmentStats,
  fetchEducationClassAssignments,
  fetchEducationHeadTeacherOptions,
  fetchEducationClassRules,
  fetchEducationClasses,
  retryEducationClassAssignment,
  type EducationClassAssignmentRecord,
  type EducationClassAssignmentStatus,
  type EducationClassItem,
  type EducationClassRuleItem,
  type SystemUserOption,
} from "@/api/educationClasses";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import { formatDateTimeSecond } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";

const STATUS_LABELS: Record<EducationClassAssignmentStatus, string> = {
  SUCCESS: "已自动分班",
  FAILED: "待分班",
  PENDING_CONFIRM: "待确认管理",
  IGNORED: "已手动分班",
};

const PENDING_STATUS_OPTIONS = [{ label: "待分班", value: "FAILED" }];
const PENDING_CONFIRM_STATUS_OPTIONS = [{ label: "待确认管理", value: "PENDING_CONFIRM" }];
const ASSIGNED_STATUS_OPTIONS = [
  { label: "已自动分班", value: "SUCCESS" },
  { label: "已手动分班", value: "IGNORED" },
];

const STATS_META = [
  { key: "pendingCount", label: "待分班" },
  { key: "pendingConfirmCount", label: "待确认" },
  { key: "autoAssignedCount", label: "已自动分班" },
  { key: "manualAssignedCount", label: "已手动分班" },
  { key: "todayHeadTeacherAssignedCount", label: "班主任今日分配学员" },
] as const;

const ASSIGNED_DATE_RANGE_OPTIONS = [
  { key: "lastQuarter", label: "上季度" },
  { key: "lastMonth", label: "上月" },
  { key: "lastWeek", label: "上周" },
  { key: "yesterday", label: "昨天" },
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "本年" },
] as const;

type TabKey = "pending" | "pendingConfirm" | "assigned";
type AssignedDateRangeValue = [Dayjs, Dayjs] | null;
type AssignedDateRangeShortcutKey = (typeof ASSIGNED_DATE_RANGE_OPTIONS)[number]["key"];
type AssignedDateRangeKey = "all" | AssignedDateRangeShortcutKey | undefined;
type PendingConfirmDateRangeKey = AssignedDateRangeKey;

type ClassAssignmentStats = {
  pendingCount: number;
  pendingConfirmCount: number;
  autoAssignedCount: number;
  manualAssignedCount: number;
  todayHeadTeacherAssignedCount: number;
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

const TAB_PERMISSIONS: Record<TabKey, string> = {
  pending: "education:class-assignment:pending:view",
  pendingConfirm: "education:class-assignment:pending-confirm:view",
  assigned: "education:class-assignment:assigned:view",
};

function createListState(): ListState {
  return { items: [], loading: false, page: 1, pageSize: 10, total: 0, selectedRowKeys: [] };
}

function statusTag(status: EducationClassAssignmentStatus) {
  const color = status === "SUCCESS" ? "green" : status === "FAILED" ? "red" : status === "PENDING_CONFIRM" ? "orange" : "blue";
  return <Tag color={color}>{STATUS_LABELS[status] || status}</Tag>;
}

function weekStart(value: Dayjs) {
  return value.startOf("day").subtract((value.day() + 6) % 7, "day");
}

function quarterRange(value: Dayjs): AssignedDateRangeValue {
  const quarterStartMonth = Math.floor(value.month() / 3) * 3;
  const start = value.month(quarterStartMonth).startOf("month");
  return [start, start.add(2, "month").endOf("month")];
}

function assignedDateRangeFor(key: AssignedDateRangeShortcutKey): AssignedDateRangeValue {
  const now = dayjs();
  if (key === "lastQuarter") {
    return quarterRange(now.subtract(3, "month"));
  }
  if (key === "lastMonth") {
    const previous = now.subtract(1, "month");
    return [previous.startOf("month"), previous.endOf("month")];
  }
  if (key === "lastWeek") {
    const start = weekStart(now).subtract(7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "yesterday") {
    const previous = now.subtract(1, "day");
    return [previous.startOf("day"), previous.endOf("day")];
  }
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = weekStart(now);
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") return quarterRange(now);
  return [now.startOf("year"), now.endOf("year")];
}

function ClassAssignmentPage() {
  const { user } = useAuth();
  const visibleTabs = useMemo(() => (Object.keys(TAB_PERMISSIONS) as TabKey[]).filter((tab) => hasPermission(user, TAB_PERMISSIONS[tab])), [user]);
  const [messageApi, contextHolder] = message.useMessage();
  const [pendingFilterForm] = Form.useForm();
  const [pendingConfirmFilterForm] = Form.useForm();
  const [assignedFilterForm] = Form.useForm();
  const [batchAssignForm] = Form.useForm<{ classId?: number }>();
  const [activeTab, setActiveTab] = useState<TabKey>(visibleTabs[0] || "pending");
  const [pendingState, setPendingState] = useState<ListState>(() => createListState());
  const [pendingConfirmState, setPendingConfirmState] = useState<ListState>(() => createListState());
  const [assignedState, setAssignedState] = useState<ListState>(() => createListState());
  const [statsLoading, setStatsLoading] = useState(false);
  const [stats, setStats] = useState<ClassAssignmentStats>({
    pendingCount: 0,
    pendingConfirmCount: 0,
    autoAssignedCount: 0,
    manualAssignedCount: 0,
    todayHeadTeacherAssignedCount: 0,
    totalCount: 0,
  });
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [ruleOptions, setRuleOptions] = useState<EducationClassRuleItem[]>([]);
  const [classOptions, setClassOptions] = useState<EducationClassItem[]>([]);
  const [headTeacherOptions, setHeadTeacherOptions] = useState<SystemUserOption[]>([]);
  const currentUserId = user?.id;
  const [assignedDateRangeKey, setAssignedDateRangeKey] = useState<AssignedDateRangeKey>("all");
  const [assignedDateRange, setAssignedDateRange] = useState<AssignedDateRangeValue>(null);
  const [pendingConfirmDateRangeKey, setPendingConfirmDateRangeKey] = useState<PendingConfirmDateRangeKey>("all");
  const [pendingConfirmDateRange, setPendingConfirmDateRange] = useState<AssignedDateRangeValue>(null);
  const [batchRetrying, setBatchRetrying] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [retryingRecordId, setRetryingRecordId] = useState<number | null>(null);
  const [batchAssigning, setBatchAssigning] = useState(false);
  const [batchConfirming, setBatchConfirming] = useState(false);
  const [confirmingRecordId, setConfirmingRecordId] = useState<number | null>(null);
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

  const loadHeadTeachers = useCallback(async (keyword?: string) => {
    const data = await fetchEducationHeadTeacherOptions({ keyword, page: 1, pageSize: 50 });
    setHeadTeacherOptions(data.items);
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
    async (tab: TabKey, nextPage = 1, nextPageSize = 10, nextAssignedDateRange?: AssignedDateRangeValue) => {
      const isPending = tab === "pending";
      const isPendingConfirm = tab === "pendingConfirm";
      const form = isPending ? pendingFilterForm : isPendingConfirm ? pendingConfirmFilterForm : assignedFilterForm;
      const updateState = isPending ? setPendingState : isPendingConfirm ? setPendingConfirmState : setAssignedState;
      updateState((state) => ({ ...state, loading: true }));
      try {
        const values = form.getFieldsValue();
        const activeAssignedDateRange =
          nextAssignedDateRange === undefined
            ? isPendingConfirm
              ? pendingConfirmDateRange
              : assignedDateRange
            : nextAssignedDateRange;
        const data = await fetchEducationClassAssignments({
          keyword: values.keyword,
          productName: values.productName?.trim(),
          productId: values.productId,
          ruleId: values.ruleId,
          headTeacherId: isPending ? undefined : values.headTeacherId,
          assignedAtStart: isPending ? undefined : activeAssignedDateRange?.[0]?.startOf("day").toISOString(),
          assignedAtEnd: isPending ? undefined : activeAssignedDateRange?.[1]?.endOf("day").toISOString(),
          status: values.status,
          assignmentScope: isPending ? "PENDING" : isPendingConfirm ? "PENDING_CONFIRM" : "ASSIGNED",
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
    [assignedDateRange, assignedFilterForm, pendingConfirmDateRange, pendingConfirmFilterForm, pendingFilterForm],
  );

  const refreshTab = useCallback(
    async (tab: TabKey, nextPage?: number, nextPageSize?: number, nextAssignedDateRange?: AssignedDateRangeValue) => {
      await Promise.all([loadStats(), loadRecords(tab, nextPage, nextPageSize, nextAssignedDateRange)]);
    },
    [loadRecords, loadStats],
  );

  const refreshAll = useCallback(async () => {
    await Promise.all([loadStats(), ...visibleTabs.map((tab) => loadRecords(tab, 1, 10))]);
  }, [loadRecords, loadStats, visibleTabs]);

  const updateSelectedKeys = useCallback((tab: TabKey, keys: Key[]) => {
    const updateState = tab === "pending" ? setPendingState : tab === "pendingConfirm" ? setPendingConfirmState : setAssignedState;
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
        loadRecords("pendingConfirm", pendingConfirmState.page, pendingConfirmState.pageSize),
        loadRecords("assigned", assignedState.page, assignedState.pageSize),
      ]);
    } finally {
      setBatchAssigning(false);
    }
  }

  async function batchConfirm() {
    if (!pendingConfirmState.selectedRowKeys.length) {
      messageApi.warning("请选择待确认记录");
      return;
    }
    const selectedItems = pendingConfirmState.items.filter((item) => pendingConfirmState.selectedRowKeys.includes(item.id));
    const ownItems = selectedItems.filter((item) => item.headTeacherId === currentUserId);
    if (selectedItems.length !== ownItems.length) {
      messageApi.warning("只能确认分配给本人的待确认记录");
      return;
    }
    if (!ownItems.length) {
      messageApi.warning("只能确认分配给本人的待确认记录");
      return;
    }
    setBatchConfirming(true);
    try {
      const result = await batchConfirmEducationClassStudents({
        recordIds: ownItems.map((item) => item.id),
      });
      messageApi.success(`批量确认完成，成功${result.successCount}条`);
      clearSelectedKeys("pendingConfirm");
      await Promise.all([
        loadStats(),
        loadRecords("pendingConfirm", pendingConfirmState.page, pendingConfirmState.pageSize),
        loadRecords("assigned", assignedState.page, assignedState.pageSize),
      ]);
    } finally {
      setBatchConfirming(false);
    }
  }

  const confirmRecord = useCallback(
    async (record: EducationClassAssignmentRecord) => {
      if (record.headTeacherId !== currentUserId) {
        messageApi.warning("只能确认分配给本人的待确认记录");
        return;
      }
      setConfirmingRecordId(record.id);
      try {
        const result = await batchConfirmEducationClassStudents({ recordIds: [record.id] });
        if (result.successCount > 0) {
          messageApi.success("确认接收完成");
          await Promise.all([
            loadStats(),
            loadRecords("pendingConfirm", pendingConfirmState.page, pendingConfirmState.pageSize),
            loadRecords("assigned", assignedState.page, assignedState.pageSize),
          ]);
        }
      } finally {
        setConfirmingRecordId(null);
      }
    },
    [assignedState.page, assignedState.pageSize, currentUserId, loadRecords, loadStats, messageApi, pendingConfirmState.page, pendingConfirmState.pageSize],
  );

  useEffect(() => {
    if (!visibleTabs.includes(activeTab)) {
      setActiveTab(visibleTabs[0] || "pending");
      return;
    }
    void loadProducts();
    void loadRules();
    void loadHeadTeachers();
    void refreshAll();
    // Initial option and list loading only; filter changes trigger explicit searches.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, visibleTabs]);

  const applyAssignedDateRangeShortcut = useCallback(
    async (key: AssignedDateRangeShortcutKey) => {
      const nextRange = assignedDateRangeFor(key);
      setAssignedDateRangeKey(key);
      setAssignedDateRange(nextRange);
      await refreshTab("assigned", 1, assignedState.pageSize, nextRange);
    },
    [assignedState.pageSize, refreshTab],
  );

  const applyAssignedDateRangeAll = useCallback(async () => {
    setAssignedDateRangeKey("all");
    setAssignedDateRange(null);
    await refreshTab("assigned", 1, assignedState.pageSize, null);
  }, [assignedState.pageSize, refreshTab]);

  const resetAssignedFilters = useCallback(async () => {
    assignedFilterForm.resetFields();
    setAssignedDateRangeKey("all");
    setAssignedDateRange(null);
    await refreshTab("assigned", 1, assignedState.pageSize, null);
  }, [assignedFilterForm, assignedState.pageSize, refreshTab]);

  const applyPendingConfirmDateRangeShortcut = useCallback(
    async (key: AssignedDateRangeShortcutKey) => {
      const nextRange = assignedDateRangeFor(key);
      setPendingConfirmDateRangeKey(key);
      setPendingConfirmDateRange(nextRange);
      await refreshTab("pendingConfirm", 1, pendingConfirmState.pageSize, nextRange);
    },
    [pendingConfirmState.pageSize, refreshTab],
  );

  const applyPendingConfirmDateRangeAll = useCallback(async () => {
    setPendingConfirmDateRangeKey("all");
    setPendingConfirmDateRange(null);
    await refreshTab("pendingConfirm", 1, pendingConfirmState.pageSize, null);
  }, [pendingConfirmState.pageSize, refreshTab]);

  const resetPendingConfirmFilters = useCallback(async () => {
    pendingConfirmFilterForm.resetFields();
    setPendingConfirmDateRangeKey("all");
    setPendingConfirmDateRange(null);
    await refreshTab("pendingConfirm", 1, pendingConfirmState.pageSize, null);
  }, [pendingConfirmFilterForm, pendingConfirmState.pageSize, refreshTab]);

  const sharedColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      { title: "状态", dataIndex: "status", width: 120, render: (value: EducationClassAssignmentStatus) => statusTag(value) },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 150,
        render: (_, record) =>
          record.studentId || record.studentName ? (
            <StudentProfilePopover studentId={record.studentId} name={record.studentName || ""} phone={record.phone} idCardNo={record.idCardNo} maskPhone maskIdCard />
          ) : (
            ""
          ),
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        width: 180,
        render: (value) => (
          <MaskedCopyText
            value={value}
            masked
            maskType="idCard"
            tooltipTitle="点击复制身份证号"
            copySuccessMessage="身份证号已复制"
            copyErrorMessage="复制身份证号失败"
          />
        ),
      },
      {
        title: "产品",
        dataIndex: "productName",
        width: 210,
        ellipsis: true,
        render: (value) => <span className="block max-w-full truncate whitespace-nowrap" title={value || ""}>{value || ""}</span>,
      },
      {
        title: "证书",
        dataIndex: "certificateName",
        width: 190,
        ellipsis: true,
        render: (value) => <span className="block max-w-full truncate whitespace-nowrap" title={value || ""}>{value || ""}</span>,
      },
      { title: "订单号", dataIndex: "orderNo", width: 170, render: (value) => value || "" },
      { title: "班级", dataIndex: "className", width: 160, render: (value) => value || "" },
      {
        title: "班主任",
        dataIndex: "headTeacherName",
        width: 150,
        render: (_, record) => (record.headTeacherId ? <UserProfilePopover userId={record.headTeacherId} name={record.headTeacherName || ""} /> : ""),
      },
      { title: "分班规则", dataIndex: "ruleName", width: 160, render: (value) => value || "" },
      { title: "失败原因", dataIndex: "failureReason", width: 260, ellipsis: true, render: (value) => value || "" },
      { title: "重试次数", dataIndex: "retryCount", width: 100, render: (value) => value || 0 },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
      { title: "处理时间", dataIndex: "handledAt", width: 170, render: (value) => formatDateTimeSecond(value, "") },
    ],
    [],
  );

  const pendingRecordColumns = useMemo(
    () => sharedColumns.filter((column) => "dataIndex" in column && column.dataIndex !== "className" && column.dataIndex !== "headTeacherName"),
    [sharedColumns],
  );

  const pendingColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      ...pendingRecordColumns,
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
    [openAssignModal, pendingRecordColumns, retryRecord, retryingRecordId],
  );

  const assignedColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      ...sharedColumns,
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
    [openAssignModal, sharedColumns],
  );

  const pendingConfirmColumns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
    () => [
      ...sharedColumns,
      {
        title: "操作",
        key: "actions",
        width: 140,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:class-assignment:batch-confirm">
              {record.headTeacherId === currentUserId ? (
                <Button size="small" color="default" variant="filled" loading={confirmingRecordId === record.id} onClick={() => void confirmRecord(record)}>
                  确认接收
                </Button>
              ) : null}
            </PermissionControl>
          </div>
        ),
      },
    ],
    [confirmRecord, confirmingRecordId, currentUserId, sharedColumns],
  );

  function filterFormNode(tab: TabKey) {
    const isPending = tab === "pending";
    const isPendingConfirm = tab === "pendingConfirm";
    const form = isPending ? pendingFilterForm : isPendingConfirm ? pendingConfirmFilterForm : assignedFilterForm;
    const current = isPending ? pendingState : isPendingConfirm ? pendingConfirmState : assignedState;
    const statusOptions = isPending ? PENDING_STATUS_OPTIONS : isPendingConfirm ? PENDING_CONFIRM_STATUS_OPTIONS : ASSIGNED_STATUS_OPTIONS;
    const isAssigned = tab === "assigned";
    return (
      <>
        <Form form={form} className="prototype-filter-card" onKeyDown={submitOnEnter(() => refreshTab(tab, 1, current.pageSize))}>
          <div className={isAssigned || isPendingConfirm ? "grid grid-cols-1 gap-4 md:grid-cols-5" : "grid grid-cols-1 gap-3 md:grid-cols-[minmax(0,0.95fr)_minmax(0,0.95fr)_minmax(0,1fr)_minmax(0,1fr)_auto]"}>
            <Form.Item name="keyword" label="关键词" className="mb-0">
              <Input allowClear placeholder="订单号 / 学员 / 手机号" />
            </Form.Item>
            <Form.Item name="productName" label="产品名称" className="mb-0">
              <Input allowClear placeholder="输入中文名称模糊匹配" />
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
            {!isPending ? (
              <Form.Item name="status" label="状态" className="mb-0">
                <Select allowClear options={statusOptions} placeholder="全部状态" />
              </Form.Item>
            ) : null}
            {!isPending ? (
              <Form.Item name="headTeacherId" label="班主任" className="mb-0">
                <Select
                  allowClear
                  showSearch
                  filterOption={false}
                  options={headTeacherOptions.map((item) => ({
                    label: item.realName || item.username || `用户${item.id}`,
                    value: item.id,
                  }))}
                  placeholder="全部班主任"
                  onSearch={loadHeadTeachers}
                />
              </Form.Item>
            ) : null}
            {!isAssigned ? (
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
            ) : null}
          </div>
        </Form>
        {isAssigned || isPendingConfirm ? (
          <div className="crm-created-shortcut-bar" style={{ margin: "0 0 16px" }}>
            <div className="flex flex-wrap gap-2">
              <Button
                size="small"
                type={(isAssigned ? assignedDateRangeKey : pendingConfirmDateRangeKey) === "all" ? "primary" : "default"}
                onClick={() => void (isAssigned ? applyAssignedDateRangeAll() : applyPendingConfirmDateRangeAll())}
              >
                全部
              </Button>
              {ASSIGNED_DATE_RANGE_OPTIONS.map((option) => (
                <Button
                  key={option.key}
                  size="small"
                  type={(isAssigned ? assignedDateRangeKey : pendingConfirmDateRangeKey) === option.key ? "primary" : "default"}
                  onClick={() => void (isAssigned ? applyAssignedDateRangeShortcut(option.key) : applyPendingConfirmDateRangeShortcut(option.key))}
                >
                  {option.label}
                </Button>
              ))}
            </div>
            <DatePicker.RangePicker
              className="crm-created-range-picker"
              value={isAssigned ? assignedDateRange : pendingConfirmDateRange}
              onChange={(value) => {
                if (isAssigned) {
                  setAssignedDateRangeKey(value ? undefined : "all");
                  setAssignedDateRange(value as AssignedDateRangeValue);
                  return;
                }
                setPendingConfirmDateRangeKey(value ? undefined : "all");
                setPendingConfirmDateRange(value as AssignedDateRangeValue);
              }}
            />
            <div className="crm-created-shortcut-actions">
              <Button type="primary" onClick={() => refreshTab(tab, 1, current.pageSize)}>
                查询
              </Button>
              <Button onClick={() => void (isAssigned ? resetAssignedFilters() : resetPendingConfirmFilters())}>重置</Button>
            </div>
          </div>
        ) : null}
      </>
    );
  }

  function tableNode(tab: TabKey) {
    const current = tab === "pending" ? pendingState : tab === "pendingConfirm" ? pendingConfirmState : assignedState;
    return (
      <div className="prototype-table-card">
        <DataTable<EducationClassAssignmentRecord>
          rowKey="id"
          columns={tab === "pending" ? pendingColumns : tab === "pendingConfirm" ? pendingConfirmColumns : assignedColumns}
          dataSource={current.items}
          loading={current.loading}
          rowSelection={{
            selectedRowKeys: current.selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: (keys) => updateSelectedKeys(tab, keys),
            getCheckboxProps: (record) => ({
              disabled:
                tab === "pending"
                  ? record.status !== "FAILED"
                  : tab === "pendingConfirm"
                    ? record.status !== "PENDING_CONFIRM" || record.headTeacherId !== currentUserId
                    : record.status === "FAILED",
            }),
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
    if (activeTab === "pendingConfirm") {
      return (
        <Space wrap>
          <Button icon={<ReloadOutlined />} onClick={() => refreshTab("pendingConfirm", pendingConfirmState.page, pendingConfirmState.pageSize)}>
            刷新
          </Button>
          <PermissionControl permission="education:class-assignment:batch-confirm">
            <Button type="primary" loading={batchConfirming} onClick={batchConfirm} disabled={!pendingConfirmState.selectedRowKeys.length}>
              批量确认接收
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
        {STATS_META.filter((item) => item.key === "pendingCount" ? visibleTabs.includes("pending") : item.key === "pendingConfirmCount" ? visibleTabs.includes("pendingConfirm") : visibleTabs.includes("assigned")).map((item) => (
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
            key: "pendingConfirm",
            label: "待确认管理",
            children: (
              <>
                {filterFormNode("pendingConfirm")}
                {tableNode("pendingConfirm")}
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
        ].filter((item) => visibleTabs.includes(item.key as TabKey))}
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
