import { useCallback, useEffect, useMemo, useState, type Key } from "react";
import { Button, Card, Form, Input, Modal, Select, Space, Tag, message, type TableColumnsType } from "antd";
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

const STATUS_LABELS: Record<EducationClassAssignmentStatus | "PENDING", string> = {
  SUCCESS: "已自动分班",
  FAILED: "待分班",
  IGNORED: "已手动分班",
  PENDING: "待分班",
};

const STATUS_OPTIONS = [
  { label: "已自动分班", value: "SUCCESS" },
  { label: "待分班", value: "FAILED" },
  { label: "已手动分班", value: "IGNORED" },
];

const STATS_META = [
  { key: "pendingCount", label: "待分班", color: "red" },
  { key: "autoAssignedCount", label: "已自动分班", color: "green" },
  { key: "manualAssignedCount", label: "已手动分班", color: "blue" },
] as const;

type ClassAssignmentStats = {
  pendingCount: number;
  autoAssignedCount: number;
  manualAssignedCount: number;
  totalCount: number;
};

function statusTag(status: EducationClassAssignmentStatus) {
  const color = status === "SUCCESS" ? "green" : status === "FAILED" ? "red" : "blue";
  return <Tag color={color}>{STATUS_LABELS[status] || status}</Tag>;
}

function ClassAssignmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm();
  const [batchAssignForm] = Form.useForm<{ classId?: number }>();
  const [items, setItems] = useState<EducationClassAssignmentRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [statsLoading, setStatsLoading] = useState(false);
  const [stats, setStats] = useState<ClassAssignmentStats>({ pendingCount: 0, autoAssignedCount: 0, manualAssignedCount: 0, totalCount: 0 });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [ruleOptions, setRuleOptions] = useState<EducationClassRuleItem[]>([]);
  const [classOptions, setClassOptions] = useState<EducationClassItem[]>([]);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [batchRetrying, setBatchRetrying] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [retryingRecordId, setRetryingRecordId] = useState<number | null>(null);
  const [batchAssigning, setBatchAssigning] = useState(false);
  const [batchAssignOpen, setBatchAssignOpen] = useState(false);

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

  const loadRecords = useCallback(async (nextPage = page, nextPageSize = pageSize) => {
    setLoading(true);
    try {
      const values = filterForm.getFieldsValue();
      const data = await fetchEducationClassAssignments({
        keyword: values.keyword,
        productId: values.productId,
        ruleId: values.ruleId,
        status: values.status,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } finally {
      setLoading(false);
    }
  }, [filterForm, page, pageSize]);

  const refreshAll = useCallback(async (nextPage = page, nextPageSize = pageSize) => {
    await Promise.all([loadStats(), loadRecords(nextPage, nextPageSize)]);
  }, [loadStats, loadRecords, page, pageSize]);

  const retryRecord = useCallback(async (record: EducationClassAssignmentRecord) => {
    setRetryingRecordId(record.id);
    try {
      await retryEducationClassAssignment(record.id);
      messageApi.success("已重试自动分班记录");
      await refreshAll(page, pageSize);
    } finally {
      setRetryingRecordId(null);
    }
  }, [messageApi, page, pageSize, refreshAll]);

  async function batchRetry() {
    if (!selectedRowKeys.length) {
      messageApi.warning("请选择记录");
      return;
    }
    setBatchRetrying(true);
    try {
      const result = await batchRetryEducationClassAssignments(selectedRowKeys.map(Number));
      messageApi.success(`批量重试完成，成功${result.successCount}条`);
      setSelectedRowKeys([]);
      await refreshAll(page, pageSize);
    } finally {
      setBatchRetrying(false);
    }
  }

  async function backfillAssignments() {
    setBackfilling(true);
    try {
      const result = await backfillEducationClassAssignments();
      messageApi.success(`补偿完成，成功${result.successCount}条，待处理${result.failedCount}条`);
      await refreshAll(1, pageSize);
    } finally {
      setBackfilling(false);
    }
  }

  const openBatchAssign = useCallback((recordIds?: Key[]) => {
    const nextSelected = (recordIds && recordIds.length ? recordIds : selectedRowKeys).map(Number);
    if (!nextSelected.length) {
      messageApi.warning("请选择要分班的记录");
      return;
    }
    setSelectedRowKeys(nextSelected);
    batchAssignForm.resetFields();
    setBatchAssignOpen(true);
    void loadClasses();
  }, [batchAssignForm, loadClasses, messageApi, selectedRowKeys]);

  async function submitBatchAssign() {
    const values = await batchAssignForm.validateFields();
    setBatchAssigning(true);
    try {
      const result = await batchAssignEducationClassStudents({ classId: values.classId!, recordIds: selectedRowKeys.map(Number) });
      messageApi.success(`批量分班完成，成功${result.successCount}条，失败${result.failedCount}条`);
      setSelectedRowKeys([]);
      setBatchAssignOpen(false);
      await refreshAll(1, pageSize);
    } finally {
      setBatchAssigning(false);
    }
  }

  useEffect(() => {
    void loadProducts();
    void loadRules();
    void refreshAll(1, 10);
  }, [loadProducts, loadRules, refreshAll]);

  const columns: TableColumnsType<EducationClassAssignmentRecord> = useMemo(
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
      {
        title: "操作",
        key: "actions",
        width: 220,
        render: (_, record) => (
          <div className="prototype-table-actions">
            {record.status === "FAILED" ? (
              <>
                <PermissionControl permission="education:class-assignment:retry">
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    loading={retryingRecordId === record.id}
                    onClick={() => void retryRecord(record)}
                  >
                    重试
                  </Button>
                </PermissionControl>
                <PermissionControl permission="education:class-assignment:batch-assign">
                  <Button size="small" color="default" variant="filled" onClick={() => void openBatchAssign([record.id])}>
                    班主任分配
                  </Button>
                </PermissionControl>
              </>
            ) : null}
          </div>
        ),
      },
    ],
    [openBatchAssign, retryRecord, retryingRecordId],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="自动分班记录"
        actions={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => refreshAll(page, pageSize)}>
              刷新
            </Button>
            <PermissionControl permission="education:class-assignment:batch-assign">
              <Button type="primary" onClick={() => void openBatchAssign()} disabled={!selectedRowKeys.length}>
                批量分班
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:class-assignment:retry">
              <Button type="primary" loading={batchRetrying} onClick={batchRetry} disabled={!selectedRowKeys.length}>
                批量重试
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:class-assignment:backfill">
              <Button type="primary" loading={backfilling} onClick={backfillAssignments}>
                补偿未分班订单
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-4">
        {STATS_META.map((item) => (
          <Card key={item.key} size="small" loading={statsLoading}>
            <div className="text-sm text-slate-500">{item.label}</div>
            <div className="mt-2 text-2xl font-semibold text-slate-900">{stats[item.key]}</div>
          </Card>
        ))}
      </div>

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(() => refreshAll(1, pageSize))}>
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
            <Select allowClear options={STATUS_OPTIONS} placeholder="全部状态" />
          </Form.Item>
          <div className="flex items-end justify-end gap-3">
            <Button type="primary" icon={<SearchOutlined />} onClick={() => refreshAll(1, pageSize)}>
              查询
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                filterForm.resetFields();
                void refreshAll(1, pageSize);
              }}
            >
              重置
            </Button>
          </div>
        </div>
      </Form>

      <div className="prototype-table-card">
        <DataTable<EducationClassAssignmentRecord>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          rowSelection={{
            selectedRowKeys,
            preserveSelectedRowKeys: true,
            onChange: setSelectedRowKeys,
            getCheckboxProps: (record) => ({ disabled: record.status !== "FAILED" }),
          }}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => refreshAll(pagination.current || 1, pagination.pageSize || 10)}
        />
      </div>

      <Modal
        title="批量分班"
        open={batchAssignOpen}
        confirmLoading={batchAssigning}
        onOk={() => void submitBatchAssign()}
        onCancel={() => setBatchAssignOpen(false)}
        destroyOnHidden
      >
        <Form form={batchAssignForm} layout="vertical" onKeyDown={submitOnEnter(submitBatchAssign)}>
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
