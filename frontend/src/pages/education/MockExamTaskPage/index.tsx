import { useMemo, useState } from "react";
import { Button, Form, Input, message, Modal, Space, type TableColumnsType } from "antd";
import {
  BarChart3,
  ClipboardCheck,
  ExternalLink,
  Eye,
  FileText,
  Plus,
  RotateCcw,
  Search,
  Tablet,
} from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import { useNavigate } from "react-router-dom";
import {
  mockExamModeTabs,
  mockExamStats,
  mockExamTasks,
  reviewVariantMap,
  statusVariantMap,
  type MockExamMode,
  type MockExamTask,
  type MockExamTaskStatus,
} from "@/pages/education/mockExam/data";
import MockExamStatsGrid from "@/pages/education/mockExam/components/MockExamStatsGrid";
import ScenePreviewCanvas from "@/pages/education/mockExam/components/ScenePreviewCanvas";
import CreateMockExamModal, { type CreateMockExamFormValues } from "./components/CreateMockExamModal";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  examType?: "ALL" | "TEACHER_PAD" | "STUDENT_PAPER";
  status?: "ALL" | MockExamTaskStatus;
  className?: string;
};

type ReviewFormValues = {
  remark?: string;
};

const DEFAULT_PAGE_SIZE = 10;

const examTypeOptions = [
  { label: "全部类型", value: "ALL" },
  { label: "老师/PAD", value: "TEACHER_PAD" },
  { label: "学员端", value: "STUDENT_PAPER" },
];

const statusOptions = [
  { label: "全部状态", value: "ALL" },
  { label: "进行中", value: "RUNNING" },
  { label: "待复核", value: "PENDING_REVIEW" },
  { label: "已结束", value: "FINISHED" },
  { label: "草稿", value: "DRAFT" },
];

const classOptions = [
  { label: "全部班级", value: "全部班级" },
  { label: "7月周末班", value: "7月周末班" },
  { label: "8月考前班", value: "8月考前班" },
  { label: "基础班/冲刺班", value: "基础班/冲刺班" },
  { label: "老师端题卡库", value: "老师端题卡库" },
];

function normalizeText(value?: string) {
  return (value ?? "").trim().toLowerCase();
}

function createMockExamCode() {
  const now = new Date();
  const dateText = [now.getFullYear(), now.getMonth() + 1, now.getDate()]
    .map((value, index) => (index === 0 ? String(value) : String(value).padStart(2, "0")))
    .join("");
  return `ME${dateText}${String(Date.now() % 1000).padStart(3, "0")}`;
}

function taskMatchesTab(task: MockExamTask, activeTab: MockExamMode) {
  if (activeTab === "PAD") return task.mode === "TEACHER_PAD";
  if (activeTab === "PAPER") return task.mode === "STUDENT_PAPER";
  if (activeTab === "REVIEW") return task.reviewState === "WAIT" || task.reviewState === "LOW_CONFIDENCE";
  if (activeTab === "FINISHED") return task.status === "FINISHED";
  return true;
}

function statusTag(status: MockExamTaskStatus, label: string) {
  return <StatusTag variant={statusVariantMap[status]} label={label} />;
}

function reviewTag(task: MockExamTask) {
  return <StatusTag variant={reviewVariantMap[task.reviewState]} label={task.reviewText} />;
}

function modeBadge(task: MockExamTask) {
  const className =
    task.mode === "TEACHER_PAD"
      ? "bg-rose-100 text-red-600"
      : "bg-blue-100 text-blue-600";
  return (
    <span className={`inline-flex min-w-[70px] items-center justify-center rounded-lg px-3 py-2 text-sm font-semibold ${className}`}>
      {task.modeLabel}
    </span>
  );
}

/**
 * Render the mock exam task list for teacher PAD and learner theory exam workflows.
 */
function MockExamTaskPage() {
  const navigate = useNavigate();
  const [form] = Form.useForm<FilterValues>();
  const [reviewForm] = Form.useForm<ReviewFormValues>();
  const [tasks, setTasks] = useState<MockExamTask[]>(mockExamTasks);
  const [activeTab, setActiveTab] = useState<MockExamMode>("PAD");
  const [filters, setFilters] = useState<FilterValues>({
    examType: "ALL",
    status: "ALL",
    className: "全部班级",
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [detailTask, setDetailTask] = useState<MockExamTask | null>(null);
  const [scoreTask, setScoreTask] = useState<MockExamTask | null>(null);
  const [reviewTask, setReviewTask] = useState<MockExamTask | null>(null);
  const [padTask, setPadTask] = useState<MockExamTask | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [reviewSubmitting, setReviewSubmitting] = useState(false);

  const filteredTasks = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    return tasks.filter((task) => {
      if (!taskMatchesTab(task, activeTab)) return false;
      if (filters.examType && filters.examType !== "ALL" && task.mode !== filters.examType) return false;
      if (filters.status && filters.status !== "ALL" && task.status !== filters.status) return false;
      if (filters.className && filters.className !== "全部班级" && !task.scope.includes(filters.className)) return false;
      if (!keyword) return true;
      return [task.name, task.code, task.scope, task.teacher, task.materialTags.join(" ")]
        .some((text) => normalizeText(text).includes(keyword));
    });
  }, [activeTab, filters, tasks]);

  const pagedTasks = useMemo(() => {
    const start = (page - 1) * pageSize;
    return filteredTasks.slice(start, start + pageSize);
  }, [filteredTasks, page, pageSize]);

  const handleSearch = () => {
    setFilters(form.getFieldsValue());
    setPage(1);
  };

  const handleReset = () => {
    const nextFilters: FilterValues = {
      examType: "ALL",
      status: "ALL",
      className: "全部班级",
    };
    form.setFieldsValue(nextFilters);
    setFilters(nextFilters);
    setPage(1);
  };

  const openCreateModal = () => {
    setCreateOpen(true);
  };

  const closeCreateModal = () => {
    setCreateOpen(false);
  };

  const handleCreateConfirm = (values: CreateMockExamFormValues) => {
    const isTeacherPad = values.mode === "TEACHER_PAD";
    const newTask: MockExamTask = {
      id: Math.max(0, ...tasks.map((task) => task.id)) + 1,
      name: values.name.trim(),
      code: createMockExamCode(),
      durationText: `${values.durationMinutes} 分钟`,
      mode: values.mode,
      modeLabel: isTeacherPad ? "老师/PAD" : "学员端",
      materialTags: [isTeacherPad ? "待配置场景" : "待配置试卷"],
      scope: values.className,
      progressText: "0/0 已测",
      reviewState: "UNEXECUTED",
      reviewText: "未执行",
      status: "DRAFT",
      statusText: "草稿",
      nextStep: "配置题目与范围",
      teacher: values.teacher?.trim() || undefined,
    };
    setTasks((currentTasks) => [newTask, ...currentTasks]);
    setActiveTab(isTeacherPad ? "PAD" : "PAPER");
    setPage(1);
    closeCreateModal();
    message.success("模考任务已创建为草稿");
  };

  const openReviewModal = (record: MockExamTask) => {
    reviewForm.resetFields();
    setReviewTask(record);
  };

  const closeReviewModal = () => {
    setReviewTask(null);
    reviewForm.resetFields();
  };

  const handleReviewConfirm = async () => {
    if (!reviewTask) return;

    await reviewForm.validateFields();
    setReviewSubmitting(true);
    try {
      setTasks((prevTasks) =>
        prevTasks.map((task) =>
          task.id === reviewTask.id
            ? {
                ...task,
                reviewState: "NONE",
                reviewText: "已复核",
                status: task.status === "PENDING_REVIEW" ? "FINISHED" : task.status,
                statusText: task.status === "PENDING_REVIEW" ? "已结束" : task.statusText,
                nextStep: task.status === "PENDING_REVIEW" ? "复核完成" : task.nextStep,
                confidenceText: undefined,
              }
            : task,
        ),
      );
      message.success("复核结果已确认");
      closeReviewModal();
    } finally {
      setReviewSubmitting(false);
    }
  };

  const columns: TableColumnsType<MockExamTask> = [
    {
      title: "模考任务",
      dataIndex: "name",
      width: 260,
      render: (_, record) => (
        <div className="min-w-[230px]">
          <div className="whitespace-normal text-sm font-semibold leading-6 text-slate-950">{record.name}</div>
          <div className="mt-1 text-sm leading-6 text-slate-500">
            任务号 {record.code} · {record.durationText}
          </div>
        </div>
      ),
    },
    {
      title: "端侧",
      dataIndex: "modeLabel",
      width: 120,
      render: (_, record) => modeBadge(record),
    },
    {
      title: "题型/素材",
      dataIndex: "materialTags",
      width: 220,
      render: (_, record) => (
        <Space size={[6, 6]} wrap>
          {record.materialTags.map((tag) => (
            <span key={tag} className="rounded-lg bg-slate-100 px-3 py-1 text-xs text-slate-500">
              {tag}
            </span>
          ))}
        </Space>
      ),
    },
    {
      title: "范围",
      dataIndex: "scope",
      width: 180,
      render: (value: string) => <span className="text-slate-900">{value}</span>,
    },
    {
      title: "执行进度",
      dataIndex: "progressText",
      width: 140,
    },
    {
      title: "复核",
      dataIndex: "reviewText",
      width: 130,
      render: (_, record) => reviewTag(record),
    },
    {
      title: "状态",
      dataIndex: "statusText",
      width: 120,
      render: (_, record) => statusTag(record.status, record.statusText),
    },
    {
      title: "下一步",
      dataIndex: "nextStep",
      width: 150,
      render: (value: string) => <span className="whitespace-normal text-slate-900">{value}</span>,
    },
    {
      title: "操作",
      key: "actions",
      width: 185,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:mock-exam-task:detail">
            <Button size="small" color="default" variant="filled" icon={<Eye size={14} />} onClick={() => setDetailTask(record)}>
              详情
            </Button>
          </PermissionControl>
          {record.status !== "DRAFT" ? (
            <PermissionControl permission="education:mock-exam-task:score">
              <Button size="small" color="default" variant="filled" icon={<FileText size={14} />} onClick={() => setScoreTask(record)}>
                成绩
              </Button>
            </PermissionControl>
          ) : null}
          {record.reviewState === "LOW_CONFIDENCE" || record.reviewState === "WAIT" ? (
            <PermissionControl permission="education:mock-exam-task:review">
              <Button size="small" type="primary" icon={<ClipboardCheck size={14} />} onClick={() => openReviewModal(record)}>
                复核
              </Button>
            </PermissionControl>
          ) : null}
          {record.mode === "TEACHER_PAD" ? (
            <PermissionControl permission="education:mock-exam-task:open-pad">
              <Button
                size="small"
                type={record.status === "DRAFT" ? "default" : "link"}
                icon={record.status === "DRAFT" ? undefined : <ExternalLink size={14} />}
                onClick={() => setPadTask(record)}
              >
                {record.status === "DRAFT" ? "场景" : "打开 PAD"}
              </Button>
            </PermissionControl>
          ) : null}
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="模拟考试管理"
        actions={
          <Space wrap>
            <PermissionControl permission="education:mock-exam-task:open-pad">
              <Button icon={<Tablet size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>
                打开老师/PAD
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-score:view">
              <Button icon={<BarChart3 size={16} />} onClick={() => navigate("/education/mock-exams/scores")}>
                成绩
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:mock-exam-task:create">
              <Button type="primary" icon={<Plus size={16} />} onClick={openCreateModal}>
                新建模考
              </Button>
            </PermissionControl>
          </Space>
        }
      />
      <MockExamStatsGrid stats={mockExamStats} />

      <div className="mb-5 flex flex-wrap gap-2">
        {mockExamModeTabs.map((item) => {
          const active = item.key === activeTab;
          return (
            <button
              key={item.key}
              type="button"
              className={`inline-flex h-[52px] items-center gap-2 rounded-lg border px-5 text-sm font-semibold transition ${
                active
                  ? "border-blue-500 bg-blue-50 text-blue-600"
                  : "border-slate-200 bg-white text-slate-700 hover:border-blue-300 hover:text-blue-600"
              }`}
              onClick={() => {
                setActiveTab(item.key);
                setPage(1);
              }}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" initialValues={filters}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-[1.2fr_1fr_1fr_1.3fr_auto]">
            <Form.Item name="keyword" label="关键词">
              <Input allowClear placeholder="模考名称/班级/老师" />
            </Form.Item>
            <Form.Item name="examType" label="模考类型">
              <Select options={examTypeOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="status" label="执行状态">
              <Select options={statusOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="className" label="班级">
              <Select options={classOptions} searchMode="local" />
            </Form.Item>
            <div className="flex items-end gap-2 pb-6 xl:pb-0">
              <Button type="primary" icon={<Search size={16} />} onClick={handleSearch}>
                搜索
              </Button>
              <Button icon={<RotateCcw size={16} />} onClick={handleReset}>
                重置
              </Button>
            </div>
          </div>
        </Form>
      </div>

      <div className="prototype-table-card">
        <DataTable<MockExamTask>
          rowKey="id"
          columns={columns}
          dataSource={pagedTasks}
          pagination={{
            current: page,
            pageSize,
            total: filteredTasks.length,
            showSizeChanger: false,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </div>

      <Modal open={Boolean(detailTask)} title="模考任务详情" width={720} footer={null} onCancel={() => setDetailTask(null)}>
        {detailTask ? (
          <div className="space-y-4 text-sm text-slate-700">
            <div className="rounded-lg bg-slate-50 p-4">
              <div className="text-base font-semibold text-slate-950">{detailTask.name}</div>
              <div className="mt-2 text-slate-500">任务号 {detailTask.code}</div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>端侧：{detailTask.modeLabel}</div>
              <div>范围：{detailTask.scope}</div>
              <div>进度：{detailTask.progressText}</div>
              <div>状态：{detailTask.statusText}</div>
              <div>复核：{detailTask.reviewText}</div>
              <div>下一步：{detailTask.nextStep}</div>
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal open={Boolean(scoreTask)} title="成绩概览" width={640} footer={null} onCancel={() => setScoreTask(null)}>
        {scoreTask ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {[
              ["已测/交卷", scoreTask.progressText],
              ["通过率", scoreTask.mode === "TEACHER_PAD" ? "62%" : "78%"],
              ["待处理", scoreTask.reviewText],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-slate-100 bg-slate-50 p-4">
                <div className="text-sm text-slate-500">{label}</div>
                <div className="mt-2 text-xl font-semibold text-slate-950">{value}</div>
              </div>
            ))}
          </div>
        ) : null}
      </Modal>

      <Modal
        open={Boolean(reviewTask)}
        title="AI 评分复核"
        width={680}
        onCancel={closeReviewModal}
        onOk={() => void handleReviewConfirm()}
        confirmLoading={reviewSubmitting}
        okText="确认复核"
        cancelText="取消"
      >
        <Form form={reviewForm} layout="vertical">
          <div className="space-y-3 text-sm text-slate-700">
            <div className="rounded-lg bg-red-50 p-4 text-red-600">
              {reviewTask?.confidenceText ?? "存在待复核评分项，请确认最终分。"}
            </div>
            <div>任务：{reviewTask?.name}</div>
            <Form.Item name="remark" className="mb-0">
              <Input.TextArea rows={4} placeholder="填写复核意见" />
            </Form.Item>
          </div>
        </Form>
      </Modal>

      <Modal open={Boolean(padTask)} title="PAD 现场评分预览" width={1080} footer={null} onCancel={() => setPadTask(null)}>
        <div className="mb-4 flex items-center gap-2 text-sm text-slate-600">
          <Tablet size={16} />
          <span>{padTask?.name}</span>
        </div>
        <ScenePreviewCanvas />
      </Modal>

      <CreateMockExamModal
        open={createOpen}
        classOptions={classOptions.slice(1)}
        onCancel={closeCreateModal}
        onSubmit={handleCreateConfirm}
      />
    </div>
  );
}

export default MockExamTaskPage;
