import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { RefreshCw, Search, UploadCloud } from "lucide-react";
import DataTable from "@/components/DataTable";
import CertificateDimensionCascader, {
  type CertificateDimensionPath,
} from "@/components/CertificateDimensionCascader";
import MaskedCopyText from "@/components/MaskedCopyText";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  createExamScoreSyncTask,
  fetchExamScores,
  type ExamScoreRow,
  type ExamScoreStatus,
} from "@/api/educationLifecycle";
import { formatDate, formatDateTime } from "@/utils/date";
import ExamScoreDetailDrawer from "../components/ExamScoreDetailDrawer";
import "@/styles/common.css";

const EXAM_STATUS_OPTIONS: Array<{ label: string; value: ExamScoreStatus }> = [
  { label: "待考试/待出成绩", value: "WAIT_EXAM" },
  { label: "部分科目未通过", value: "PARTIAL_FAILED" },
  { label: "全科未通过", value: "FAILED" },
  { label: "已通过", value: "PASSED" },
];

const STATUS_VARIANT: Record<ExamScoreStatus, "info" | "success" | "warning" | "danger"> = {
  WAIT_EXAM: "info",
  PARTIAL_FAILED: "warning",
  FAILED: "danger",
  PASSED: "success",
};

const STATUS_ACCENTS: Record<ExamScoreStatus, string> = {
  WAIT_EXAM: "text-blue-600",
  PARTIAL_FAILED: "text-amber-600",
  FAILED: "text-red-600",
  PASSED: "text-emerald-600",
};

function certificateDimensionParams(value?: CertificateDimensionPath) {
  const params: {
    workTypeId?: number;
    workLevelId?: number;
    workDirectionId?: number;
  } = {};
  value?.forEach((item) => {
    const [type, id] = item.split(":");
    const numericId = Number(id);
    if (!Number.isFinite(numericId)) return;
    if (type === "type") params.workTypeId = numericId;
    if (type === "level") params.workLevelId = numericId;
    if (type === "direction") params.workDirectionId = numericId;
  });
  return params;
}

/** Render the education exam score management page. */
function ExamScoreManagementPage() {
  const [form] = Form.useForm();
  const [rows, setRows] = useState<ExamScoreRow[]>([]);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailOrderId, setDetailOrderId] = useState<number>();

  const examScoreQueryParams = useCallback((examStatus?: ExamScoreStatus) => {
    const values = form.getFieldsValue();
    return {
      keyword: values.keyword,
      ...certificateDimensionParams(values.certificateDimension),
      teacherId: values.teacherId,
      examStatus: examStatus ?? values.examStatus,
      roundNo: values.roundNo === null ? undefined : values.roundNo,
    };
  }, [form]);

  const loadData = useCallback(async (nextPage: number, nextPageSize: number) => {
    setLoading(true);
    try {
      const data = await fetchExamScores({
        ...examScoreQueryParams(),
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
  }, [examScoreQueryParams]);

  const applyStatusFilter = (examStatus: ExamScoreStatus) => {
    form.setFieldsValue({ examStatus });
    setLoading(true);
    void fetchExamScores({ ...examScoreQueryParams(examStatus), page: 1, pageSize })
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
  }, [loadData, pageSize]);

  const openDetail = (record: ExamScoreRow) => {
    setDetailOrderId(record.orderId);
    setDetailOpen(true);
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
          <StudentProfilePopover
            studentId={record.studentId}
            name={record.studentName}
            phone={record.phone}
            idCardNo={record.idCardNo}
            certificateName={record.certificateName}
            maskPhone
          />
        ),
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        width: 190,
        render: (value?: string) => (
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
                  {subject.subjectName}: {subject.passStatus === "ABSENT" ? "缺考" : subject.score ?? "待考"}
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
        width: 140,
        render: (_, record) => formatDate(record.summary.latestExamTime),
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
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => openDetail(record)}>
              详情
            </Button>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="成绩管理"
        actions={
          <Space>
            <Button icon={<RefreshCw size={16} />} onClick={() => void loadData(page, pageSize)} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:exam-score:sync">
              <Button type="primary" icon={<UploadCloud size={16} />} loading={syncing} onClick={handleSync}>
                同步老系统
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {EXAM_STATUS_OPTIONS.map((item) => (
          <button
            key={item.value}
            type="button"
            className="text-left transition hover:-translate-y-0.5"
            onClick={() => applyStatusFilter(item.value)}
          >
            <MetricCard
              value={`${statusCounts[item.value] || 0}`}
              label={item.label}
              accent={STATUS_ACCENTS[item.value]}
              className="h-full"
            />
          </button>
        ))}
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => void loadData(1, pageSize)}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-[minmax(220px,1fr)_minmax(220px,260px)_minmax(180px,220px)_minmax(180px,220px)_minmax(140px,180px)_auto] xl:items-end">
            <Form.Item name="keyword" label="关键词" className="mb-0">
              <Input allowClear prefix={<Search size={16} />} placeholder="姓名 / 电话 / 身份证 / 订单号" />
            </Form.Item>
            <Form.Item name="certificateDimension" label="证书" className="mb-0">
              <CertificateDimensionCascader placeholder="全部证书" />
            </Form.Item>
            <Form.Item name="teacherId" label="教务老师" className="mb-0">
              <AcademicTeacherSelect allowClear includeInactive placeholder="全部教务老师" />
            </Form.Item>
            <Form.Item name="examStatus" label="考试状态" className="mb-0">
              <Select allowClear options={EXAM_STATUS_OPTIONS} placeholder="全部状态" />
            </Form.Item>
            <Form.Item name="roundNo" label="考试批次" className="mb-0">
              <InputNumber min={1} precision={0} placeholder="全部批次" className="w-full" />
            </Form.Item>
            <div className="flex gap-3">
              <Button type="primary" htmlType="submit" icon={<Search size={16} />}>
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
            </div>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<ExamScoreRow>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          loading={loading}
          columns={columns}
          dataSource={rows}
          scroll={{ x: 1780 }}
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

      <ExamScoreDetailDrawer
        open={detailOpen}
        orderId={detailOrderId}
        onClose={() => setDetailOpen(false)}
        onSaved={() => void loadData(page, pageSize)}
      />
    </div>
  );
}

export default ExamScoreManagementPage;
