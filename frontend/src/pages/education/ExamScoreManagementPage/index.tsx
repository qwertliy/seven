import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Statistic,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { ReloadOutlined, SearchOutlined, SyncOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  createExamScoreSyncTask,
  fetchExamScoreDetail,
  fetchExamScores,
  type ExamScoreDetail,
  type ExamScoreRow,
  type ExamScoreStatus,
} from "@/api/educationLifecycle";
import { formatDateTime } from "@/utils/date";

const EXAM_STATUS_OPTIONS: Array<{ label: string; value: ExamScoreStatus }> = [
  { label: "待考试", value: "WAIT_EXAM" },
  { label: "单科未通过(待补考)", value: "SINGLE_PENDING_MAKEUP" },
  { label: "全科未通过(待补考)", value: "ALL_PENDING_MAKEUP" },
  { label: "单科未通过", value: "SINGLE_FAILED" },
  { label: "全科未通过", value: "ALL_FAILED" },
  { label: "已通过", value: "PASSED" },
];

const STATUS_VARIANT: Record<ExamScoreStatus, "info" | "success" | "warning" | "danger"> = {
  WAIT_EXAM: "info",
  SINGLE_PENDING_MAKEUP: "warning",
  ALL_PENDING_MAKEUP: "warning",
  SINGLE_FAILED: "danger",
  ALL_FAILED: "danger",
  PASSED: "success",
};

/** Render the education exam score management page. */
function ExamScoreManagementPage() {
  const [form] = Form.useForm();
  const [rows, setRows] = useState<ExamScoreRow[]>([]);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detail, setDetail] = useState<ExamScoreDetail | null>(null);

  const loadData = async (nextPage = page, nextPageSize = pageSize) => {
    setLoading(true);
    try {
      const values = form.getFieldsValue();
      const data = await fetchExamScores({
        keyword: values.keyword,
        examStatus: values.examStatus,
        roundNo: values.roundNo === null ? undefined : values.roundNo,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setRows(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
      setStatusCounts(data.statusCounts || {});
    } catch (error) {
      message.error(error instanceof Error ? error.message : "成绩列表加载失败");
    } finally {
      setLoading(false);
    }
  };

  const applyStatusFilter = (examStatus: ExamScoreStatus) => {
    form.setFieldsValue({ examStatus });
    setLoading(true);
    void fetchExamScores({ ...form.getFieldsValue(), examStatus, page: 1, pageSize })
      .then((data) => {
        setRows(data.items);
        setTotal(data.total);
        setPage(data.page);
        setPageSize(data.pageSize);
        setStatusCounts(data.statusCounts || {});
      })
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "成绩列表加载失败");
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    void loadData(1, pageSize);
  }, []);

  const openDetail = async (record: ExamScoreRow) => {
    setDetailOpen(true);
    setDetail(null);
    setDetailLoading(true);
    try {
      setDetail(await fetchExamScoreDetail(record.orderId));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "考试详情加载失败");
    } finally {
      setDetailLoading(false);
    }
  };

  const handleSync = () => {
    Modal.confirm({
      title: "同步老系统考试时间和成绩",
      content: "将创建同步任务，实际同步由 sync-service 执行 sync-legacy-exams 完成。",
      okText: "创建任务",
      cancelText: "取消",
      onOk: async () => {
        setSyncing(true);
        try {
          const task = await createExamScoreSyncTask();
          message.success(task.remark || "同步任务已创建");
        } catch (error) {
          message.error(error instanceof Error ? error.message : "同步任务创建失败");
        } finally {
          setSyncing(false);
        }
      },
    });
  };

  const columns = useMemo<TableColumnsType<ExamScoreRow>>(
    () => [
      {
        title: "学员",
        dataIndex: "studentName",
        width: 150,
        render: (_, record) => (
          <div className="leading-6">
            <div className="font-medium text-slate-900">{record.studentName}</div>
            <div className="text-xs text-slate-500">{record.phone || "-"}</div>
          </div>
        ),
      },
      { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value) => value || "-" },
      {
        title: "证书信息",
        dataIndex: "certificateName",
        width: 240,
        render: (_, record) => (
          <div className="leading-6">
            <div>{record.certificateName || "-"}</div>
            <div className="text-xs text-slate-500">{record.workTypeName || "-"}</div>
          </div>
        ),
      },
      { title: "考试批次", dataIndex: "roundNo", width: 100, render: (value) => `第 ${value || 1} 批次` },
      { title: "第几次缴费", dataIndex: "paymentNo", width: 110, render: (value) => `第 ${value || 1} 次` },
      {
        title: "考试状态",
        dataIndex: "examStatusName",
        width: 170,
        render: (_, record) => (
          <StatusTag variant={STATUS_VARIANT[record.examStatus] || "info"} label={record.examStatusName} />
        ),
      },
      {
        title: "科目结果",
        dataIndex: "summary",
        width: 260,
        render: (_, record) => (
          <Space wrap size={[4, 4]}>
            {record.summary.subjects.length ? (
              record.summary.subjects.map((subject) => (
                <Tag key={subject.subjectType} color={subject.passStatus === "PASSED" ? "green" : subject.passStatus === "FAILED" ? "red" : "default"}>
                  {subject.subjectName}: {subject.score ?? "待考"}
                </Tag>
              ))
            ) : (
              <span className="text-slate-400">暂无成绩</span>
            )}
          </Space>
        ),
      },
      {
        title: "最近考试时间",
        dataIndex: ["summary", "latestExamTime"],
        width: 170,
        render: (_, record) => formatDateTime(record.summary.latestExamTime),
      },
      {
        title: "教务老师",
        dataIndex: "teacherName",
        width: 140,
        render: (_, record) => (
          <UserProfilePopover userId={record.teacherId} name={record.teacherName || "-"} />
        ),
      },
      { title: "最近同步", dataIndex: "lastSyncedAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 110,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <PageHeader
        title="成绩管理"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void loadData()} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:exam-score:sync">
              <Button type="primary" icon={<SyncOutlined />} loading={syncing} onClick={handleSync}>
                同步老系统
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {EXAM_STATUS_OPTIONS.map((item) => (
          <button
            key={item.value}
            type="button"
            className="rounded border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-slate-300 hover:shadow"
            onClick={() => applyStatusFilter(item.value)}
          >
            <div className="text-sm text-slate-500">{item.label}</div>
            <Statistic value={statusCounts[item.value] || 0} valueStyle={{ fontSize: 24, fontWeight: 700 }} />
          </button>
        ))}
      </div>

      <div className="mt-4 rounded border border-slate-200 bg-white p-4 shadow-sm">
        <Form form={form} layout="inline" className="gap-y-3" onFinish={() => void loadData(1, pageSize)}>
          <Form.Item name="keyword" label="关键词">
            <Input allowClear prefix={<SearchOutlined />} placeholder="姓名/电话/身份证/订单号" className="w-64" />
          </Form.Item>
          <Form.Item name="examStatus" label="考试状态">
            <Select allowClear showSearch optionFilterProp="label" options={EXAM_STATUS_OPTIONS} placeholder="全部状态" className="w-56" />
          </Form.Item>
          <Form.Item name="roundNo" label="考试批次">
            <InputNumber min={1} precision={0} placeholder="全部" className="w-32" />
          </Form.Item>
          <Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" icon={<SearchOutlined />}>
                查询
              </Button>
              <Button
                onClick={() => {
                  form.resetFields();
                  void loadData(1, pageSize);
                }}
              >
                重置
              </Button>
            </Space>
          </Form.Item>
        </Form>
      </div>

      <div className="mt-4 rounded border border-slate-200 bg-white p-3 shadow-sm">
        <DataTable<ExamScoreRow>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={rows}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (value) => `共 ${value} 条`,
            onChange: (nextPage, nextPageSize) => void loadData(nextPage, nextPageSize),
          }}
        />
      </div>

      <Drawer
        title="考试详情"
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        width={920}
        destroyOnClose
      >
        {detailLoading ? (
          <div className="py-10 text-center text-slate-500">加载中...</div>
        ) : detail ? (
          <div className="space-y-5">
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="姓名">{detail.student.name}</Descriptions.Item>
              <Descriptions.Item label="电话">{detail.student.phone || "-"}</Descriptions.Item>
              <Descriptions.Item label="身份证">{detail.student.idCardNo || "-"}</Descriptions.Item>
              <Descriptions.Item label="证书">{detail.certificate.certificateName || "-"}</Descriptions.Item>
              <Descriptions.Item label="考试批次">第 {detail.roundNo} 批次</Descriptions.Item>
              <Descriptions.Item label="第几次缴费">第 {detail.paymentNo} 次</Descriptions.Item>
              <Descriptions.Item label="当前状态">
                <StatusTag variant={STATUS_VARIANT[detail.examStatus] || "info"} label={detail.examStatusName} />
              </Descriptions.Item>
              <Descriptions.Item label="最近同步">{formatDateTime(detail.lastSyncedAt)}</Descriptions.Item>
            </Descriptions>

            <div>
              <div className="mb-3 text-base font-semibold text-slate-900">考试记录</div>
              {detail.records.length ? (
                <div className="space-y-3">
                  {detail.records.map((record) => (
                    <div key={`${record.roundNo}-${record.attemptNo}`} className="rounded border border-slate-200 p-4">
                      <div className="mb-3 flex flex-wrap items-center gap-2">
                        <span className="font-medium text-slate-900">第 {record.attemptNo} 次考试</span>
                        <Tag>{record.makeupType === "MAKEUP" ? "补考" : "正常考试"}</Tag>
                        <Tag>第 {record.roundNo} 批次</Tag>
                        <Tag>第 {record.paymentNo} 次缴费</Tag>
                      </div>
                      <DataTable
                        rowKey="id"
                        size="small"
                        pagination={false}
                        columns={[
                          { title: "科目", dataIndex: "subjectName", width: 120 },
                          { title: "考试时间", dataIndex: "examTime", width: 170, render: (value) => formatDateTime(value) },
                          { title: "时间段", dataIndex: "examTimePeriod", width: 100, render: (value) => value || "-" },
                          { title: "成绩", dataIndex: "score", width: 100, render: (value) => value ?? "待考" },
                          { title: "结果", dataIndex: "passStatusName", width: 120 },
                          { title: "同步时间", dataIndex: "syncedAt", width: 170, render: (value) => formatDateTime(value) },
                        ]}
                        dataSource={record.subjects}
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded border border-dashed border-slate-200 py-10 text-center text-slate-400">
                  暂无考试记录
                </div>
              )}
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

export default ExamScoreManagementPage;
