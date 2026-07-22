import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Form, Input, InputNumber, Modal, Space, message, type TableColumnsType } from "antd";
import { Download, Plus, RotateCcw, Search, UsersRound } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";

import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import { fetchExamPapers, type ExamPaperItem } from "@/api/questionBank";
import {
  createTrueExamTask,
  deleteTrueExamTask,
  fetchTrueExamStats,
  fetchTrueExamTasks,
  exportTrueExamTasks,
  fetchTrueExamTaskDetail,
  updateTrueExamTask,
  type TrueExamStats,
  type TrueExamTask,
  type TrueExamTaskPayload,
  type TrueExamTaskStatus,
} from "@/api/trueExams";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  paperId?: number;
  direction?: string;
  paperYear?: string;
  status?: TrueExamTaskStatus | typeof ALL_FILTER;
  scopeName?: string;
};

type TaskFormValues = {
  taskName?: string;
  paperId?: number;
  scopeName?: string;
  startAt?: Dayjs;
  endAt?: Dayjs;
  assignedCount?: number;
  submittedCount?: number;
  averageScore?: number;
  passRate?: number;
  status?: TrueExamTaskStatus;
  remark?: string;
};

const PAGE_SIZE = 10;
const ALL_FILTER = "__ALL__" as const;
const statusOptions = [
  { label: "全部状态", value: ALL_FILTER },
  { label: "待开始", value: "PENDING" },
  { label: "进行中", value: "RUNNING" },
  { label: "已结束", value: "FINISHED" },
  { label: "草稿", value: "DRAFT" },
];
const taskStatusOptions = statusOptions.filter((item) => item.value !== ALL_FILTER);
const statusVariants: Record<TrueExamTaskStatus, "danger" | "info" | "success" | "warning"> = {
  DRAFT: "danger",
  PENDING: "warning",
  RUNNING: "info",
  FINISHED: "success",
};

function emptyStats(): TrueExamStats {
  return { taskCount: 0, runningCount: 0, submittedCount: 0, averagePassRate: 0, assignedCount: 0 };
}

function normalizeFilters(values: FilterValues) {
  return {
    ...values,
    direction: values.direction === ALL_FILTER ? undefined : values.direction,
    paperYear: values.paperYear === ALL_FILTER ? undefined : values.paperYear,
    status: values.status === ALL_FILTER ? undefined : values.status,
    scopeName: values.scopeName === ALL_FILTER ? undefined : values.scopeName,
  };
}

function exportCsv(items: TrueExamTask[]) {
  const headers = ["真题考试任务", "任务号", "固定真题卷/版本", "工种方向", "开放范围", "开放时间", "交卷进度", "平均分", "通过率", "状态"];
  const rows = items.map((item) => [
    item.taskName,
    item.taskNo,
    `${item.paperName} ${item.paperVersion}`,
    item.bankName,
    item.scopeName,
    item.startAt ? formatDateTime(item.startAt) : "",
    `${item.submittedCount}/${item.assignedCount}`,
    item.averageScore ?? "",
    item.passRate === undefined ? "" : `${item.passRate}%`,
    item.statusText,
  ]);
  const escape = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [headers, ...rows].map((row) => row.map(escape).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" }));
  link.download = `真题考试-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

function TaskFormModal({
  open,
  papers,
  initialValue,
  defaultPaperId,
  onCancel,
  onSubmit,
}: {
  open: boolean;
  papers: ExamPaperItem[];
  initialValue?: TrueExamTask | null;
  defaultPaperId?: number;
  onCancel: () => void;
  onSubmit: (values: TaskFormValues) => Promise<void>;
}) {
  const [form] = Form.useForm<TaskFormValues>();
  const [saving, setSaving] = useState(false);
  const paperOptions = useMemo(() => papers.map((paper) => ({ label: `${paper.paperName} · ${paper.paperVersion || "v1.0"}`, value: paper.id })), [papers]);

  useEffect(() => {
    if (!open) return;
    if (initialValue) {
      form.setFieldsValue({
        taskName: initialValue.taskName,
        paperId: initialValue.paperId,
        scopeName: initialValue.scopeName,
        startAt: initialValue.startAt ? dayjs(initialValue.startAt) : undefined,
        endAt: initialValue.endAt ? dayjs(initialValue.endAt) : undefined,
        assignedCount: initialValue.assignedCount,
        submittedCount: initialValue.submittedCount,
        averageScore: initialValue.averageScore,
        passRate: initialValue.passRate,
        status: initialValue.status,
        remark: initialValue.remark,
      });
      return;
    }
    form.resetFields();
    form.setFieldsValue({ paperId: defaultPaperId, status: "DRAFT", assignedCount: 0, submittedCount: 0 });
  }, [defaultPaperId, form, initialValue, open]);

  const submit = async () => {
    const values = await form.validateFields();
    setSaving(true);
    try {
      await onSubmit(values);
      form.resetFields();
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      title={initialValue ? "编辑真题考试" : "新建真题考试"}
      width={860}
      okText={initialValue ? "保存" : "创建"}
      cancelText="取消"
      confirmLoading={saving}
      onCancel={onCancel}
      onOk={() => void submit()}
    >
      <Form form={form} layout="vertical">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="taskName" label="考试名称" rules={[{ required: true, message: "请输入考试名称" }, { max: 200, message: "考试名称不能超过 200 个字符" }]}>
            <Input placeholder="例如：2025 年消防设施操作员理论真题 A 卷考试" />
          </Form.Item>
          <Form.Item name="paperId" label="固定真题卷" rules={[{ required: true, message: "请选择固定真题卷" }]}>
            <Select options={paperOptions} searchMode="local" placeholder="请选择已入库真题卷" />
          </Form.Item>
          <Form.Item name="scopeName" label="开放范围" rules={[{ required: true, message: "请输入开放范围" }, { max: 200, message: "开放范围不能超过 200 个字符" }]}>
            <Input placeholder="例如：7月周末班 · 28人" />
          </Form.Item>
          <Form.Item name="status" label="任务状态" rules={[{ required: true, message: "请选择任务状态" }]}>
            <Select options={taskStatusOptions} searchMode="off" />
          </Form.Item>
          <Form.Item name="startAt" label="开放时间">
            <DatePicker showTime className="w-full" />
          </Form.Item>
          <Form.Item name="endAt" label="截止时间">
            <DatePicker showTime className="w-full" />
          </Form.Item>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Form.Item name="assignedCount" label="开放人数" rules={[{ type: "number", min: 0, message: "开放人数不能小于 0" }]}>
            <InputNumber min={0} precision={0} className="w-full" />
          </Form.Item>
          <Form.Item name="submittedCount" label="已交卷人数" rules={[{ type: "number", min: 0, message: "已交卷人数不能小于 0" }]}>
            <InputNumber min={0} precision={0} className="w-full" />
          </Form.Item>
          <Form.Item name="averageScore" label="平均分" rules={[{ type: "number", min: 0, max: 100, message: "平均分需在 0-100 之间" }]}>
            <InputNumber min={0} max={100} precision={1} className="w-full" />
          </Form.Item>
          <Form.Item name="passRate" label="通过率" rules={[{ type: "number", min: 0, max: 100, message: "通过率需在 0-100 之间" }]}>
            <InputNumber min={0} max={100} precision={1} className="w-full" />
          </Form.Item>
        </div>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={3} maxLength={500} />
        </Form.Item>
      </Form>
    </Modal>
  );
}

/** Render the independent true-exam task page. */
function TrueExamTaskPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [form] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<TrueExamTask[]>([]);
  const [papers, setPapers] = useState<ExamPaperItem[]>([]);
  const [stats, setStats] = useState<TrueExamStats>(emptyStats);
  const [filters, setFilters] = useState<FilterValues>({});
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<TrueExamTask | null>(null);
  const [defaultPaperId, setDefaultPaperId] = useState<number | undefined>();
  const [scopeOptions, setScopeOptions] = useState<Array<{ label: string; value: string }>>([]);

  const directionOptions = useMemo(
    () => Array.from(new Set(papers.map((paper) => paper.bankName).filter(Boolean)))
      .map((value) => ({ label: value, value })),
    [papers],
  );

  const load = async (nextPage = page, nextFilters = filters) => {
    setLoading(true);
    try {
      const queryFilters = normalizeFilters(nextFilters);
      const [list, summary] = await Promise.all([
        fetchTrueExamTasks({ ...queryFilters, page: nextPage, pageSize: PAGE_SIZE }),
        fetchTrueExamStats(queryFilters),
      ]);
      setItems(list.items);
      setTotal(list.total);
      setPage(list.page);
      setStats(summary);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "真题考试加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const paperIdValue = Number(searchParams.get("paperId"));
    const paperId = Number.isFinite(paperIdValue) && paperIdValue > 0 ? paperIdValue : undefined;
    const initialFilters: FilterValues = paperId ? { paperId } : {};
    form.setFieldsValue(initialFilters);
    setFilters(initialFilters);
    void Promise.all([
      fetchExamPapers({ page: 1, pageSize: 100, paperType: "FIXED" }).then((data) => setPapers(data.items)),
      fetchTrueExamTasks({ page: 1, pageSize: 100 }).then((data) => {
        setScopeOptions(Array.from(new Set(data.items.map((item) => item.scopeName).filter(Boolean))).map((value) => ({ label: value, value })));
      }),
      load(1, initialFilters),
    ]).catch((error) => message.error(error instanceof Error ? error.message : "真题考试初始化失败"));
    const editTaskId = Number(searchParams.get("editTaskId"));
    if (Number.isFinite(editTaskId) && editTaskId > 0) {
      fetchTrueExamTaskDetail(editTaskId)
        .then((task) => {
          setEditingItem(task);
          setDefaultPaperId(task.paperId);
          setEditorOpen(true);
        })
        .catch((error) => message.error(error instanceof Error ? error.message : "真题考试加载失败"));
    } else if (searchParams.get("create") === "1" && paperId) {
      setDefaultPaperId(paperId);
      setEditingItem(null);
      setEditorOpen(true);
    }
  }, [searchParams]);

  const handleSearch = () => {
    const linkedPaperId = Number(searchParams.get("paperId"));
    const next = {
      ...form.getFieldsValue(),
      ...(Number.isFinite(linkedPaperId) && linkedPaperId > 0 ? { paperId: linkedPaperId } : {}),
    };
    setFilters(next);
    void load(1, next);
  };

  const handleReset = () => {
    form.resetFields();
    form.setFieldsValue({ direction: ALL_FILTER, paperYear: ALL_FILTER, status: ALL_FILTER, scopeName: ALL_FILTER });
    setFilters({});
    navigate("/education/true-exams", { replace: true });
    void load(1, {});
  };

  const saveTask = async (values: TaskFormValues) => {
    const payload: TrueExamTaskPayload = {
      taskName: values.taskName?.trim() || "",
      paperId: values.paperId || 0,
      scopeName: values.scopeName?.trim() || "",
      startAt: values.startAt?.toISOString(),
      endAt: values.endAt?.toISOString(),
      assignedCount: values.assignedCount || 0,
      submittedCount: values.submittedCount || 0,
      averageScore: values.averageScore,
      passRate: values.passRate,
      status: values.status || "DRAFT",
      remark: values.remark?.trim(),
    };
    try {
      if (editingItem) {
        await updateTrueExamTask(editingItem.id, payload);
        message.success("真题考试已更新");
      } else {
        await createTrueExamTask(payload);
        message.success("真题考试已创建");
      }
      setEditorOpen(false);
      setEditingItem(null);
      setDefaultPaperId(undefined);
      await load(editingItem ? page : 1, filters);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存真题考试失败");
      throw error;
    }
  };

  const columns = useMemo<TableColumnsType<TrueExamTask>>(() => [
    {
      title: "真题考试任务",
      dataIndex: "taskName",
      width: 280,
      render: (_, record) => <div><div className="font-semibold text-blue-600">{record.taskName}</div><div className="mt-1 text-xs text-slate-500">任务号 {record.taskNo}</div></div>,
    },
    {
      title: "固定真题卷 / 版本",
      width: 310,
      render: (_, record) => <div><button type="button" className="text-left font-semibold text-slate-900" onClick={() => navigate(`/education/exam-papers?paperId=${record.paperId}`)}>{record.paperName}</button><div className="mt-1 inline-flex rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-700">{record.paperVersion}</div></div>,
    },
    {
      title: "工种方向",
      width: 160,
      render: (_, record) => <div><div>{record.bankName || "-"}</div><div className="mt-1 text-xs text-slate-500">固定真题</div></div>,
    },
    { title: "开放范围", dataIndex: "scopeName", width: 190 },
    {
      title: "开放时间",
      width: 230,
      render: (_, record) => <div className="leading-6"><div>{record.startAt ? formatDateTime(record.startAt) : "-"}</div><div>{record.endAt ? `至 ${formatDateTime(record.endAt)}` : "-"}</div></div>,
    },
    {
      title: "交卷进度",
      width: 125,
      render: (_, record) => <div><div className="font-semibold">{record.submittedCount} / {record.assignedCount}</div><div className="text-xs text-slate-500">已交卷 {record.assignedCount ? `${Math.round(record.submittedCount / record.assignedCount * 100)}%` : "0%"}</div></div>,
    },
    { title: "平均分", width: 90, render: (_, record) => record.averageScore == null ? "—" : `${record.averageScore} 分` },
    { title: "通过率", width: 90, render: (_, record) => record.passRate == null ? "—" : `${record.passRate}%` },
    { title: "状态", width: 100, render: (_, record) => <StatusTag variant={statusVariants[record.status]} label={record.statusText} /> },
    {
      title: "操作",
      key: "actions",
      width: 240,
      render: (_, record) => <div className="prototype-table-actions"><PermissionControl permission="education:true-exam-task:detail"><Button size="small" type="primary" icon={<UsersRound size={14} />} onClick={() => navigate(`/education/true-exams/${record.id}`)}>作答详情</Button></PermissionControl><PermissionControl permission="education:true-exam-task:update"><Button size="small" color="default" variant="filled" onClick={() => { setEditingItem(record); setDefaultPaperId(record.paperId); setEditorOpen(true); }}>编辑</Button></PermissionControl><PermissionControl permission="education:true-exam-task:delete"><Button size="small" color="danger" variant="filled" onClick={() => Modal.confirm({ title: "删除真题考试", content: `确认删除「${record.taskName}」吗？`, okText: "删除", cancelText: "取消", okButtonProps: { danger: true }, onOk: async () => { await deleteTrueExamTask(record.id); message.success("真题考试已删除"); await load(page, filters); } })}>删除</Button></PermissionControl></div>,
    },
  ], [filters, navigate, page]);

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title={<div><div>真题考试</div><div className="mt-1 text-sm font-normal text-slate-500">基于已入库并锁定版本的固定真题卷发布考试，保留原题序、原分值和来源依据</div></div>}
        actions={<Space wrap><PermissionControl permission="education:true-exam-task:export"><Button icon={<Download size={16} />} onClick={async () => { const exported = await exportTrueExamTasks(normalizeFilters(filters)); exportCsv(exported.items); message.success(`已导出 ${exported.total} 条真题考试`); }}>导出当前结果</Button></PermissionControl><PermissionControl permission="education:true-exam-task:create"><Button type="primary" icon={<Plus size={16} />} onClick={() => { setEditingItem(null); setDefaultPaperId(undefined); setEditorOpen(true); }}>新建真题考试</Button></PermissionControl></Space>}
      />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          { value: stats.taskCount, label: "考试任务", description: "固定真题卷独立管理" },
          { value: stats.runningCount, label: "进行中", description: "按开放范围统计", color: "text-blue-600" },
          { value: stats.submittedCount, label: "累计交卷人次", description: "整卷提交后计入" },
          { value: `${stats.averagePassRate}%`, label: "平均通过率", description: "已交卷任务口径" },
        ].map((card) => <div key={card.label} className="rounded-lg border border-slate-200 bg-white px-7 py-5 shadow-sm"><div className={`text-3xl font-semibold ${card.color || "text-slate-950"}`}>{card.value}</div><div className="mt-2 text-sm text-slate-600">{card.label}</div><div className="mt-1 text-xs text-slate-500">{card.description}</div></div>)}
      </div>
      <div className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">真题考试只允许引用固定的 paperId + paperVersion；发布后不随真题库后续修订变化，也不执行随机抽题。</div>
      <div className="prototype-filter-card">
        <div className="mb-4 flex items-center gap-2 text-base font-semibold text-slate-900"><Search size={17} />筛选查询</div>
        <Form
          form={form}
          layout="vertical"
          initialValues={{ direction: ALL_FILTER, paperYear: ALL_FILTER, status: ALL_FILTER, scopeName: ALL_FILTER }}
          onFinish={handleSearch}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-[1.3fr_1fr_1fr_1fr_1.2fr_auto]">
            <Form.Item name="keyword" label="关键词"><Input allowClear placeholder="考试名称 / 任务号 / 试卷名" /></Form.Item>
            <Form.Item name="direction" label="工种方向"><Select options={[{ label: "全部方向", value: ALL_FILTER }, ...directionOptions]} searchMode="local" /></Form.Item>
            <Form.Item name="paperYear" label="真题年份"><Select options={[{ label: "全部年份", value: ALL_FILTER }, ...["2025", "2024", "2023"].map((value) => ({ label: `${value} 年`, value }))]} searchMode="off" /></Form.Item>
            <Form.Item name="status" label="任务状态"><Select options={statusOptions} searchMode="off" /></Form.Item>
            <Form.Item name="scopeName" label="开放范围"><Select options={[{ label: "全部范围", value: ALL_FILTER }, ...scopeOptions]} searchMode="local" /></Form.Item>
            <div className="flex items-end gap-2 pb-6"><Button type="primary" htmlType="submit" icon={<Search size={16} />}>查询</Button><Button icon={<RotateCcw size={16} />} onClick={handleReset}>重置</Button></div>
          </div>
        </Form>
      </div>
      <DataTable<TrueExamTask> rowKey="id" loading={loading} columns={columns} dataSource={items} pagination={{ current: page, pageSize: PAGE_SIZE, total, showSizeChanger: false, onChange: (nextPage) => void load(nextPage, filters) }} />
      <TaskFormModal open={editorOpen} papers={papers} initialValue={editingItem} defaultPaperId={defaultPaperId} onCancel={() => { setEditorOpen(false); setEditingItem(null); setDefaultPaperId(undefined); }} onSubmit={saveTask} />
    </div>
  );
}

export default TrueExamTaskPage;
