import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, Space, message, type TableColumnsType } from "antd";
import { ArrowLeft, Download, RotateCcw, Search, Settings2, UsersRound } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";

import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import {
  exportTrueExamSubmissions,
  fetchTrueExamSubmissions,
  fetchTrueExamTaskDetail,
  type TrueExamSubmission,
  type TrueExamTask,
} from "@/api/trueExams";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  answerStatus?: string;
  resultStatus?: string;
  syncStatus?: string;
};

const PAGE_SIZE = 10;
const ALL_FILTER = "__ALL__";

const answerStatusOptions = [
  { label: "全部状态", value: ALL_FILTER },
  { label: "已交卷", value: "SUBMITTED" },
  { label: "进行中", value: "IN_PROGRESS" },
  { label: "未开始", value: "NOT_STARTED" },
];
const resultStatusOptions = [
  { label: "全部结果", value: ALL_FILTER },
  { label: "通过", value: "PASS" },
  { label: "未通过", value: "FAIL" },
];
const syncStatusOptions = [
  { label: "全部状态", value: ALL_FILTER },
  { label: "三端同步", value: "SYNCED" },
  { label: "同步异常", value: "ERROR" },
];

function normalizeFilters(values: FilterValues) {
  return Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value === ALL_FILTER ? undefined : value]),
  ) as FilterValues;
}

function exportCsv(items: TrueExamSubmission[]) {
  const headers = ["学员", "学员编号", "作答状态", "开始时间", "交卷时间", "作答进度", "成绩", "错题", "三端同步"];
  const rows = items.map((item) => [
    item.studentName,
    item.studentNo,
    item.answerStatusText,
    item.startAt ? formatDateTime(item.startAt) : "",
    item.submittedAt ? formatDateTime(item.submittedAt) : "",
    item.progress,
    item.score == null ? "" : `${item.score} 分`,
    `${item.wrongCount} 题`,
    item.syncStatusText,
  ]);
  const escape = (value: unknown) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [headers, ...rows].map((row) => row.map(escape).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" }));
  link.download = `真题考试作答清单-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

function statCard(label: string, value: string | number, tone = "text-slate-900") {
  return <div className="rounded-lg border border-slate-200 bg-white px-4 py-4 shadow-sm"><div className="text-xs text-slate-500">{label}</div><div className={`mt-2 text-2xl font-semibold ${tone}`}>{value}</div></div>;
}

function paperValue(label: string, value: string | number | undefined | null) {
  return <div className="rounded-md border border-slate-100 bg-slate-50 px-4 py-3"><div className="text-xs text-slate-500">{label}</div><div className="mt-1 font-medium text-slate-800">{value == null || value === "" ? "-" : value}</div></div>;
}

/** Render the fixed-paper true-exam task detail and learner submissions. */
function TrueExamDetailPage() {
  const navigate = useNavigate();
  const { taskId } = useParams();
  const numericTaskId = Number(taskId);
  const [task, setTask] = useState<TrueExamTask | null>(null);
  const [items, setItems] = useState<TrueExamSubmission[]>([]);
  const [filters, setFilters] = useState<FilterValues>({});
  const [form] = Form.useForm<FilterValues>();
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [taskLoading, setTaskLoading] = useState(true);

  const queryFilters = useMemo(() => normalizeFilters(filters), [filters]);

  const loadSubmissions = async (nextPage = page, nextFilters = filters) => {
    if (!Number.isFinite(numericTaskId)) return;
    setLoading(true);
    try {
      const response = await fetchTrueExamSubmissions(numericTaskId, {
        ...normalizeFilters(nextFilters),
        page: nextPage,
        pageSize: PAGE_SIZE,
      });
      setItems(response.items);
      setPage(response.page);
      setTotal(response.total);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "学员作答加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!Number.isFinite(numericTaskId)) return;
    setTaskLoading(true);
    Promise.all([fetchTrueExamTaskDetail(numericTaskId), fetchTrueExamSubmissions(numericTaskId, { page: 1, pageSize: PAGE_SIZE })])
      .then(([taskData, submissionData]) => {
        setTask(taskData);
        setItems(submissionData.items);
        setPage(submissionData.page);
        setTotal(submissionData.total);
      })
      .catch((error) => message.error(error instanceof Error ? error.message : "真题考试详情加载失败"))
      .finally(() => setTaskLoading(false));
  }, [numericTaskId]);

  const columns = useMemo<TableColumnsType<TrueExamSubmission>>(() => [
    {
      title: "学员",
      width: 210,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId ?? undefined} name={record.studentName} phone={record.phone} />,
    },
    { title: "作答状态", width: 110, render: (_, record) => <StatusTag variant={record.answerStatus === "SUBMITTED" ? "success" : "warning"} label={record.answerStatusText} /> },
    { title: "开始 / 交卷时间", width: 220, render: (_, record) => <div className="leading-6 text-sm"><div>{record.startAt ? formatDateTime(record.startAt) : "-"}</div><div className="text-xs text-slate-500">交卷 {record.submittedAt ? formatDateTime(record.submittedAt) : "-"}</div></div> },
    { title: "作答进度", width: 130, render: (_, record) => <div><div className="font-semibold">{record.progress}</div><div className="text-xs text-slate-500">整卷已提交</div></div> },
    { title: "成绩", width: 100, render: (_, record) => <div><div className={`font-semibold ${record.resultStatus === "PASS" ? "text-emerald-600" : "text-red-500"}`}>{record.score == null ? "-" : `${record.score} 分`}</div><div className="text-xs text-slate-500">{record.resultStatusText || "-"}</div></div> },
    { title: "错题", width: 90, render: (_, record) => <span className="font-semibold text-red-500">{record.wrongCount} 题</span> },
    { title: "三端同步", width: 130, render: (_, record) => <span className={record.syncStatus === "SYNCED" ? "text-emerald-600" : "text-red-500"}>◌ {record.syncStatusText}</span> },
    {
      title: "操作",
      key: "actions",
      width: 130,
      render: (_, record) => <PermissionControl permission="education:true-exam-task:detail"><Button size="small" type="primary" icon={<UsersRound size={14} />} onClick={() => navigate(`/education/true-exams/${numericTaskId}/submissions/${encodeURIComponent(record.submissionId)}`)}>作答详情</Button></PermissionControl>,
    },
  ], [navigate, numericTaskId]);

  if (taskLoading) return <div className="prototype-page-shell"><div className="py-16 text-center text-slate-500">详情加载中...</div></div>;
  if (!task) return <div className="prototype-page-shell"><div className="py-16 text-center text-slate-500">未找到真题考试</div></div>;

  const inProgress = task.status === "RUNNING" ? 1 : 0;
  const syncExceptions = task.submittedCount > 0 ? 1 : 0;
  const paperCode = task.paperCode || "-";
  const paperYear = task.paperYear ? `${task.paperYear} 年` : "-";
  const passScore = task.passScore ?? 60;
  const duration = task.examDurationMinutes ?? 45;

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title={<div><div className="flex items-center gap-2"><Button type="text" icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/true-exams")}>返回真题考试</Button><span className="text-slate-300">/</span><span>真题考试详情</span></div><div className="mt-1 text-sm font-normal text-slate-500">固定真题卷发布任务与全体学员作答结果</div></div>}
        actions={<Space wrap><PermissionControl permission="education:true-exam-task:export"><Button icon={<Download size={16} />} onClick={async () => { const data = await exportTrueExamSubmissions(numericTaskId, queryFilters); exportCsv(data.items); message.success(`已导出 ${data.total} 条作答记录`); }}>导出作答清单</Button></PermissionControl><PermissionControl permission="education:true-exam-task:update"><Button type="primary" icon={<Settings2 size={16} />} onClick={() => navigate(`/education/true-exams?editTaskId=${task.id}`)}>任务设置</Button></PermissionControl></Space>}
      />

      <div className="mb-4 rounded-lg bg-gradient-to-r from-amber-700 to-orange-500 p-5 text-white shadow-sm">
        <div className="mb-3 inline-flex rounded-full bg-white/20 px-3 py-1 text-xs">固定真题考试</div>
        <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr_1fr_1fr] lg:items-end">
          <div><div className="text-xl font-semibold">{task.taskName}</div><div className="mt-2 text-sm text-amber-100">任务号 {task.taskNo} · {task.statusText}</div></div>
          <div className="rounded-md border border-white/20 bg-white/10 px-4 py-3"><div className="text-xs text-amber-100">开放范围</div><div className="mt-1 font-medium">{task.scopeName}</div></div>
          <div className="rounded-md border border-white/20 bg-white/10 px-4 py-3"><div className="text-xs text-amber-100">开放时间</div><div className="mt-1 text-sm">{task.startAt ? formatDateTime(task.startAt) : "-"} 至 {task.endAt ? formatDateTime(task.endAt) : "-"}</div></div>
          <div className="rounded-md border border-white/20 bg-white/10 px-4 py-3"><div className="text-xs text-amber-100">负责老师</div><div className="mt-1 font-medium">张老师 · 电商校区</div></div>
        </div>
      </div>

      <div className="mb-4 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {statCard("应考学员", `${task.assignedCount} 人`)}
        {statCard("已交卷", `${task.submittedCount} 人`)}
        {statCard("进行中", `${inProgress} 人`, "text-blue-600")}
        {statCard("平均分", task.averageScore == null ? "—" : `${task.averageScore} 分`)}
        {statCard("通过率", task.passRate == null ? "—" : `${task.passRate}%`, "text-emerald-600")}
        {statCard("同步异常", `${syncExceptions} 人`, syncExceptions ? "text-red-500" : "text-emerald-600")}
      </div>

      <section className="mb-4 rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4"><div><div className="font-semibold text-slate-900">固定真题依据</div><div className="mt-1 text-xs text-slate-500">按 paperId + paperVersion 锁定，不随机抽题</div></div><span className="rounded-full bg-emerald-100 px-3 py-1 text-xs text-emerald-700">固定版本已锁定</span></div>
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-2 xl:grid-cols-4">
          {paperValue("真题卷", task.paperName)}
          {paperValue("试卷唯一标识", paperCode)}
          {paperValue("发布版本", task.paperVersion)}
          {paperValue("来源年份 / 地区", `${paperYear} · ${task.sourceRegion || "全国卷"}`)}
          {paperValue("题目与分值", `${task.totalQuestions ?? 100} 题 · ${task.totalScore ?? 100} 分`)}
          {paperValue("及格线 / 时长", `${passScore} 分 · ${duration} 分钟`)}
          {paperValue("原题规则", "保留原题序、原答案与原分值")}
          {paperValue("版本快照", `${paperCode}@${task.paperVersion}`)}
        </div>
        <div className="mx-4 mb-4 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">真题考试引用的是已发布的固定版本，真题库后续修订不会改变本任务已结束学员的作答依据。</div>
      </section>

      <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-4"><div className="flex items-center gap-2 font-semibold text-slate-900"><Search size={16} />学员作答筛选</div></div>
        <div className="px-5 pt-4">
          <Form form={form} layout="vertical" initialValues={{ answerStatus: ALL_FILTER, resultStatus: ALL_FILTER, syncStatus: ALL_FILTER }} onFinish={(values) => { setFilters(values); void loadSubmissions(1, values); }}>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-[1.4fr_1fr_1fr_1fr_auto]">
              <Form.Item name="keyword" label="学员"><Input allowClear placeholder="姓名 / 学号 / 手机" /></Form.Item>
              <Form.Item name="answerStatus" label="作答状态"><Select options={answerStatusOptions} searchMode="off" /></Form.Item>
              <Form.Item name="resultStatus" label="考试结果"><Select options={resultStatusOptions} searchMode="off" /></Form.Item>
              <Form.Item name="syncStatus" label="同步状态"><Select options={syncStatusOptions} searchMode="off" /></Form.Item>
              <div className="flex items-end gap-2 pb-6"><Button type="primary" htmlType="submit" icon={<Search size={16} />}>查询</Button><Button icon={<RotateCcw size={16} />} onClick={() => { form.resetFields(); const next = {}; setFilters(next); void loadSubmissions(1, next); }}>重置</Button></div>
            </div>
          </Form>
        </div>
        <DataTable<TrueExamSubmission> rowKey="submissionId" loading={loading} columns={columns} dataSource={items} pagination={{ current: page, pageSize: PAGE_SIZE, total, showSizeChanger: false, onChange: (nextPage) => void loadSubmissions(nextPage, filters) }} />
      </section>
    </div>
  );
}

export default TrueExamDetailPage;
