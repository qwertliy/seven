import { useMemo, useState } from "react";
import { Button, Form, Input, message, Modal, Space, type TableColumnsType } from "antd";
import {
  BarChart3,
  Eye,
  Plus,
  RotateCcw,
  Search,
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
  type MockExamType,
} from "@/pages/education/mockExam/data";
import MockExamStatsGrid from "@/pages/education/mockExam/components/MockExamStatsGrid";
import CreateMockExamModal, { type CreateMockExamFormValues } from "./components/CreateMockExamModal";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  examType?: "ALL" | MockExamType;
  status?: "ALL" | MockExamTaskStatus;
  className?: string;
};

const DEFAULT_PAGE_SIZE = 5;

const examTypeOptions = [
  { label: "全部类型", value: "ALL" },
  { label: "随机理论模考", value: "RANDOM_THEORY" },
  { label: "线下单元实操", value: "OFFLINE_UNIT_PRACTICAL" },
  { label: "线下综合实操", value: "OFFLINE_COMPREHENSIVE_PRACTICAL" },
];

const statusOptions = [
  { label: "全部状态", value: "ALL" },
  { label: "草稿", value: "DRAFT" },
  { label: "待执行", value: "PENDING" },
  { label: "进行中", value: "RUNNING" },
  { label: "异常待复核", value: "PENDING_REVIEW" },
  { label: "已结束", value: "FINISHED" },
];

const classOptions = [
  { label: "全部范围", value: "全部范围" },
  { label: "7月周末班", value: "7月周末班" },
  { label: "8月考前班", value: "8月考前班" },
  { label: "监控方向全部学员", value: "监控方向全部学员" },
  { label: "维保冲刺班", value: "维保冲刺班" },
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
  if (activeTab === "ALL") return true;
  if (activeTab === "PRACTICAL") return task.mode === "TEACHER_PAD";
  if (activeTab === "THEORY") return task.mode === "STUDENT_PAPER";
  if (activeTab === "REVIEW") return task.reviewState === "WAIT" || task.reviewState === "LOW_CONFIDENCE";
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
  const [tasks, setTasks] = useState<MockExamTask[]>(mockExamTasks);
  const [activeTab, setActiveTab] = useState<MockExamMode>("ALL");
  const [filters, setFilters] = useState<FilterValues>({
    examType: "ALL",
    status: "ALL",
    className: "全部范围",
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [detailTask, setDetailTask] = useState<MockExamTask | null>(null);
  const [createOpen, setCreateOpen] = useState(false);

  const filteredTasks = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    return tasks.filter((task) => {
      if (!taskMatchesTab(task, activeTab)) return false;
      if (filters.examType && filters.examType !== "ALL" && task.examType !== filters.examType) return false;
      if (filters.status && filters.status !== "ALL" && task.status !== filters.status) return false;
      if (filters.className && filters.className !== "全部范围" && !task.scope.includes(filters.className)) return false;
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
      className: "全部范围",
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
      examType: isTeacherPad ? "OFFLINE_UNIT_PRACTICAL" : "RANDOM_THEORY",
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
    setActiveTab(isTeacherPad ? "PRACTICAL" : "THEORY");
    setPage(1);
    closeCreateModal();
    message.success("模考任务已创建为草稿");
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
      title: "执行方式",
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
      title: "判定 / 复核",
      dataIndex: "reviewText",
      width: 130,
      render: (_, record) => reviewTag(record),
    },
    {
      title: "三端同步",
      dataIndex: "syncText",
      width: 190,
      render: (value: string | undefined, record) => (
        <span className={record.syncVariant === "warning" ? "text-amber-600" : "text-emerald-600"}>
          {value ?? "等待同步"}
        </span>
      ),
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
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<Eye size={14} />}
              onClick={() => {
                if (record.mode === "TEACHER_PAD") {
                  navigate(`/education/mock-exams/tasks/${record.id}`, { state: { task: record } });
                  return;
                }
                setDetailTask(record);
              }}
            >
              详情
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="模拟考试任务"
        actions={
          <Space wrap>
            <PermissionControl permission="education:mock-exam-score:view">
              <Button icon={<BarChart3 size={16} />} onClick={() => navigate("/education/mock-exams/scores")}>
                模考成绩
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
      <div className="mb-5 -mt-4 text-sm text-slate-500">
        独立承载随机理论模考和现场实操模考；固定真题统一进入「真题考试」
      </div>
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
            showSizeChanger: true,
            pageSizeOptions: ["5", "10", "20"],
            showQuickJumper: false,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPage);
              setPageSize(nextPageSize);
            },
          }}
        />
      </div>

      <Modal
        open={Boolean(detailTask)}
        title="模考任务详情"
        width={720}
        footer={null}
        onCancel={() => setDetailTask(null)}
      >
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
