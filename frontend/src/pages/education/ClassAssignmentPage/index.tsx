import { useEffect, useState, type Key } from "react";
import { Button, Form, Input, Modal, Select, Space, Tag, message, type TableColumnsType } from "antd";
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  backfillEducationClassAssignments,
  batchRetryEducationClassAssignments,
  fetchEducationClassAssignments,
  fetchEducationClassRules,
  ignoreEducationClassAssignment,
  retryEducationClassAssignment,
  type EducationClassAssignmentRecord,
  type EducationClassAssignmentStatus,
  type EducationClassRuleItem,
} from "@/api/educationClasses";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import { formatDateTimeSecond } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";

const STATUS_LABELS: Record<EducationClassAssignmentStatus, string> = {
  SUCCESS: "成功",
  FAILED: "待处理",
  IGNORED: "已忽略",
};

const STATUS_OPTIONS = [
  { label: "成功", value: "SUCCESS" },
  { label: "待处理", value: "FAILED" },
  { label: "已忽略", value: "IGNORED" },
];

function statusTag(status: EducationClassAssignmentStatus) {
  const color = status === "SUCCESS" ? "green" : status === "FAILED" ? "red" : "default";
  return <Tag color={color}>{STATUS_LABELS[status] || status}</Tag>;
}

function ClassAssignmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [filterForm] = Form.useForm();
  const [ignoreForm] = Form.useForm<{ remark?: string }>();
  const [items, setItems] = useState<EducationClassAssignmentRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [productOptions, setProductOptions] = useState<CourseProductOption[]>([]);
  const [ruleOptions, setRuleOptions] = useState<EducationClassRuleItem[]>([]);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [activeRecord, setActiveRecord] = useState<EducationClassAssignmentRecord | null>(null);
  const [ignoreOpen, setIgnoreOpen] = useState(false);
  const [batchRetrying, setBatchRetrying] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [retryingRecordId, setRetryingRecordId] = useState<number | null>(null);
  const [ignoringRecordId, setIgnoringRecordId] = useState<number | null>(null);

  async function loadProducts(keyword?: string) {
    const data = await fetchCourseProductOptions({ keyword, page: 1, pageSize: 50 });
    setProductOptions(data.items);
  }

  async function loadRules(keyword?: string) {
    const data = await fetchEducationClassRules({ keyword, page: 1, pageSize: 50 });
    setRuleOptions(data.items);
  }

  async function loadRecords(nextPage = page, nextPageSize = pageSize) {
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
  }

  async function retryRecord(record: EducationClassAssignmentRecord) {
    setRetryingRecordId(record.id);
    try {
      await retryEducationClassAssignment(record.id);
      messageApi.success("已重试自动分班记录");
      await loadRecords(page, pageSize);
    } finally {
      setRetryingRecordId(null);
    }
  }

  async function batchRetry() {
    if (!selectedRowKeys.length) {
      messageApi.warning("请选择待重试记录");
      return;
    }
    setBatchRetrying(true);
    try {
      const result = await batchRetryEducationClassAssignments(selectedRowKeys.map(Number));
      messageApi.success(`批量重试完成，成功${result.successCount}条`);
      setSelectedRowKeys([]);
      await loadRecords(page, pageSize);
    } finally {
      setBatchRetrying(false);
    }
  }

  async function backfillAssignments() {
    setBackfilling(true);
    try {
      const result = await backfillEducationClassAssignments();
      messageApi.success(`补偿完成，成功${result.successCount}条，待处理${result.failedCount}条`);
      await loadRecords(1, pageSize);
    } finally {
      setBackfilling(false);
    }
  }

  function openIgnore(record: EducationClassAssignmentRecord) {
    setActiveRecord(record);
    ignoreForm.resetFields();
    setIgnoreOpen(true);
  }

  async function submitIgnore() {
    if (!activeRecord) {
      return;
    }
    const values = await ignoreForm.validateFields();
    setIgnoringRecordId(activeRecord.id);
    try {
      await ignoreEducationClassAssignment(activeRecord.id, values.remark);
      messageApi.success("已忽略该自动分班记录");
      setIgnoreOpen(false);
      await loadRecords(page, pageSize);
    } finally {
      setIgnoringRecordId(null);
    }
  }

  useEffect(() => {
    void loadProducts();
    void loadRules();
    void loadRecords(1, 10);
  }, []);

  const columns: TableColumnsType<EducationClassAssignmentRecord> = [
    { title: "状态", dataIndex: "status", width: 100, render: (value: EducationClassAssignmentStatus) => statusTag(value) },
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
      width: 150,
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
              <PermissionControl permission="education:class-assignment:ignore">
                <Button size="small" color="danger" variant="filled" loading={ignoringRecordId === record.id} onClick={() => openIgnore(record)}>
                  忽略
                </Button>
              </PermissionControl>
            </>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="自动分班记录"
        actions={
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => loadRecords(page, pageSize)}>
              刷新
            </Button>
            <PermissionControl permission="education:class-assignment:retry">
              <Button type="primary" loading={batchRetrying} onClick={batchRetry}>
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

      <Form form={filterForm} className="prototype-filter-card" onKeyDown={submitOnEnter(() => loadRecords(1, pageSize))}>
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
            <Button type="primary" icon={<SearchOutlined />} onClick={() => loadRecords(1, pageSize)}>
              查询
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => {
                filterForm.resetFields();
                void loadRecords(1, pageSize);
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
          onChange={(pagination) => loadRecords(pagination.current || 1, pagination.pageSize || 10)}
        />
      </div>

      <Modal
        title="忽略自动分班记录"
        open={ignoreOpen}
        confirmLoading={activeRecord ? ignoringRecordId === activeRecord.id : false}
        onOk={() => void submitIgnore()}
        onCancel={() => setIgnoreOpen(false)}
        destroyOnHidden
      >
        <Form form={ignoreForm} layout="vertical" onKeyDown={submitOnEnter(submitIgnore)}>
          <Form.Item name="remark" label="处理备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={4} placeholder="请输入忽略原因，便于后续追踪" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default ClassAssignmentPage;
