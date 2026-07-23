import { useMemo, useState, type ReactNode } from "react";
import { Button, Form, Input, Modal, Space, type TableColumnsType } from "antd";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  CircleX,
  ClipboardCheck,
  Clock3,
  Cloud,
  Download,
  FileText,
  ListChecks,
  Mic,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Settings2,
  SlidersHorizontal,
  Tablet,
  Users,
} from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { mockExamTasks, type MockExamTask } from "@/pages/education/mockExam/data";
import { formatPrintDateTimeMinute } from "@/utils/date";
import "./index.css";

type LocationState = { task?: MockExamTask };

type SubmissionStatus = "SUBMITTED" | "ANSWERING" | "NOT_STARTED";
type ResultStatus = "PASS" | "FAIL";
type SyncStatus = "SYNCED" | "FAILED" | "PENDING";

type TheorySubmission = {
  id: string;
  studentId: number;
  name: string;
  studentNo: string;
  phone: string;
  className: string;
  status: SubmissionStatus;
  startAt: string;
  submittedAt?: string;
  progress: number;
  score: number;
  wrongCount: number;
  result: ResultStatus;
  backendSync: SyncStatus;
  teacherPadSync: SyncStatus;
  miniProgramSync: SyncStatus;
  syncNote: string;
};

type AnswerQuestionRow = {
  no: number;
  title: string;
  questionType: string;
  questionCode: string;
  module: string;
  correct: boolean;
  studentAnswer: string;
  standardAnswer: string;
  basis: string;
  followTitle: string;
  followText: string;
};

type FilterValues = {
  keyword?: string;
  className?: string;
  status?: "ALL" | SubmissionStatus;
  result?: "ALL" | ResultStatus;
  syncStatus?: "ALL" | SyncStatus;
};

const PAGE_SIZE = 10;
const ALL_FILTER = "ALL";
const taskWindowStart = "2026-07-14T08:00:00";
const taskWindowEnd = "2026-07-20T22:00:00";

const classOptions = [
  { label: "全部班级", value: ALL_FILTER },
  { label: "7月周末班", value: "7月周末班" },
  { label: "8月考前班", value: "8月考前班" },
  { label: "自主学习学员", value: "自主学习学员" },
];

const statusOptions = [
  { label: "全部状态", value: ALL_FILTER },
  { label: "已交卷", value: "SUBMITTED" },
  { label: "作答中", value: "ANSWERING" },
  { label: "未开始", value: "NOT_STARTED" },
];

const resultOptions = [
  { label: "全部结果", value: ALL_FILTER },
  { label: "通过", value: "PASS" },
  { label: "未通过", value: "FAIL" },
];

const syncOptions = [
  { label: "全部状态", value: ALL_FILTER },
  { label: "已同步", value: "SYNCED" },
  { label: "同步失败", value: "FAILED" },
  { label: "待同步", value: "PENDING" },
];

const questionRuleRows = [
  { module: "消防设施监控", single: 28, judge: 7, total: 35, difficulty: "基础 50% · 中等 40% · 困难 10%" },
  { module: "自动喷水灭火系统", single: 24, judge: 6, total: 30, difficulty: "基础 45% · 中等 45% · 困难 10%" },
  { module: "火灾自动报警系统", single: 20, judge: 5, total: 25, difficulty: "基础 50% · 中等 40% · 困难 10%" },
  { module: "消防安全基础", single: 8, judge: 2, total: 10, difficulty: "基础 60% · 中等 40%" },
];

const answerQuestionTemplates = [
  {
    title: "压力开关动作后应直接联锁启动哪项设备？",
    questionType: "单选题",
    module: "自动喷水灭火系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "压力开关联锁",
  },
  {
    title: "末端试水装置通常不包含以下哪项部件？",
    questionType: "单选题",
    module: "自动喷水灭火系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "末端试水装置组成",
  },
  {
    title: "湿式报警阀组中延迟器的主要作用是什么？",
    questionType: "单选题",
    module: "自动喷水灭火系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "延迟器作用",
  },
  {
    title: "手动火灾报警按钮底边距地面的高度宜为多少？",
    questionType: "单选题",
    module: "火灾自动报警系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "手动报警按钮设置",
  },
  {
    title: "控制器收到火警信号后首先应执行哪项核查？",
    questionType: "判断题",
    module: "消防设施监控",
    answer: "正确",
    wrongAnswer: "错误",
    followTitle: "火警处置流程",
  },
  {
    title: "水流指示器动作后的正确核查步骤是什么？",
    questionType: "单选题",
    module: "自动喷水灭火系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "水流指示器反馈",
  },
  {
    title: "末端试水结束后应如何恢复系统？",
    questionType: "单选题",
    module: "自动喷水灭火系统",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "末端试水恢复",
  },
  {
    title: "信号蝶阀处于关闭状态时系统应显示什么信号？",
    questionType: "单选题",
    module: "消防设施监控",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "阀门状态监控",
  },
  {
    title: "消防泵启动反馈应在哪一环节确认？",
    questionType: "单选题",
    module: "消防设施监控",
    answer: "A · 标准处置步骤",
    wrongAnswer: "B · 非标准处置步骤",
    followTitle: "消防泵反馈",
  },
  {
    title: "设备恢复后主机仍报警应优先执行什么操作？",
    questionType: "判断题",
    module: "火灾自动报警系统",
    answer: "正确",
    wrongAnswer: "错误",
    followTitle: "主机复位闭环",
  },
];

const practicalQuestionCards = [
  {
    no: "第1题",
    type: "必答题",
    title: "识别末端试水装置并说明组件作用",
    code: "MPAD-MON-Q001",
    points: "末端试水装置组成、水流指示器反馈",
    target: "90 秒",
  },
  {
    no: "第2题",
    type: "必答题",
    title: "口述压力开关动作后的联锁启动流程",
    code: "MPAD-MON-Q002",
    points: "压力开关联锁、消防泵启动反馈",
    target: "75 秒",
  },
  {
    no: "第3题",
    type: "随机题",
    title: "在 2D 场景图上指认信号蝶阀和报警阀组",
    code: "MPAD-MON-Q003",
    points: "热点指认、设备状态判断",
    target: "60 秒",
  },
  {
    no: "第4题",
    type: "随机题",
    title: "根据报警主机反馈判断当前处置步骤",
    code: "MPAD-MON-Q004",
    points: "火警处置流程、主机复位闭环",
    target: "50 秒",
  },
  {
    no: "第5题",
    type: "随机题",
    title: "完成试水恢复并口述后续巡查要点",
    code: "MPAD-MON-Q005",
    points: "末端试水恢复、阀门状态监控",
    target: "45 秒",
  },
];

const practicalSpeechSteps = [
  ["老师 Pad 发起", "老师核对学员、设备、场景图和题目快照后发起考试。"],
  ["学生 Pad 接题", "学生端只展示当前题、场景图、热点区域和语音作答入口。"],
  ["AI 读题提示", "系统播报题干与作答要求，提示音结束后开始记录作答。"],
  ["学生语音作答", "保存原始录音、ASR 转写、热点点击和每题实际用时。"],
  ["系统初评同步", "正常题直接生成判定，低置信度或禁止项进入老师复核。"],
];

const practicalStudentRows = [
  { name: "张三", seat: "B-07", progress: "3 / 5", phase: "语音作答", result: "进行中", focus: "节奏偏慢", sync: "后台已接收" },
  { name: "李四", seat: "B-08", progress: "5 / 5", phase: "已判定", result: "86 分 · 通过", focus: "无异常", sync: "三端一致" },
  { name: "王五", seat: "B-09", progress: "0 / 5", phase: "待开考", result: "未开始", focus: "设备待连接", sync: "等待同步" },
  { name: "赵六", seat: "B-10", progress: "2 / 5", phase: "AI判定", result: "Q2 待复核", focus: "低置信度", sync: "初评已同步" },
  { name: "孙八", seat: "B-11", progress: "5 / 5", phase: "已判定", result: "74 分 · 通过", focus: "录音缺失 1", sync: "待复核后更新" },
];

function createAnswerQuestionRows(item: TheorySubmission): AnswerQuestionRow[] {
  return Array.from({ length: 100 }, (_, index) => {
    const no = index + 1;
    const template = answerQuestionTemplates[index % answerQuestionTemplates.length];
    const correct = ((no * 37 + item.studentId) % 100) >= item.wrongCount;

    return {
      no,
      title: `${template.title}（随机卷第 ${String(no).padStart(3, "0")} 题）`,
      questionType: template.questionType,
      questionCode: `QB-MON@v18-Q${String(no).padStart(5, "0")}`,
      module: template.module,
      correct,
      studentAnswer: correct ? template.answer : template.wrongAnswer,
      standardAnswer: template.answer,
      basis: correct
        ? "学员答案与规则发布快照中的标准答案一致"
        : "学员答案与规则发布快照中的标准答案不一致",
      followTitle: template.followTitle,
      followText: correct ? "已掌握，本次不加入错题" : "已加入错题，建议回到考点补学后重练",
    };
  });
}

function normalizeText(value?: string) {
  return (value ?? "").trim().toLowerCase();
}

function addMinutes(base: string, minutes: number) {
  const date = new Date(base);
  date.setMinutes(date.getMinutes() + minutes);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:00`;
}

function statusText(status: SubmissionStatus) {
  if (status === "SUBMITTED") return "已交卷";
  if (status === "ANSWERING") return "作答中";
  return "未开始";
}

function statusVariant(status: SubmissionStatus) {
  if (status === "SUBMITTED") return "success";
  if (status === "ANSWERING") return "info";
  return "warning";
}

function syncText(status: SyncStatus) {
  if (status === "SYNCED") return "已同步";
  if (status === "FAILED") return "失败";
  return "待同步";
}

function scoreTone(score: number) {
  if (score >= 80) return "text-emerald-600";
  if (score >= 60) return "text-lime-700";
  return "text-red-500";
}

function createTheorySubmissions() {
  const names = ["张三", "李四", "王五", "赵六", "孙八", "周九", "钱七", "吴十", "郑十一", "陈十二", "冯十三", "蒋十四"];
  const scoreSeed = [79, 96, 64, 81, 49, 66, 83, 51, 68, 85, 72, 58, 91, 74, 62, 88, 55, 70];

  return Array.from({ length: 182 }, (_, index): TheorySubmission => {
    const score = scoreSeed[index % scoreSeed.length];
    const submitted = index < 124;
    const answering = index >= 124 && index < 142;
    const syncFailed = index === 7 || index === 39 || index === 83;
    const className = index % 3 === 1 ? "8月考前班" : index % 3 === 2 ? "自主学习学员" : "7月周末班";

    return {
      id: `SUB20260714${String(index + 1).padStart(4, "0")}`,
      studentId: 15000 + index,
      name: names[index % names.length],
      studentNo: `STU202603${String(15001 + index).padStart(5, "0")}`,
      phone: `1380****${String(5600 + index).slice(-4)}`,
      className,
      status: submitted ? "SUBMITTED" : answering ? "ANSWERING" : "NOT_STARTED",
      startAt: addMinutes(taskWindowStart, index * 67),
      submittedAt: submitted ? addMinutes(taskWindowStart, index * 67 + 96) : undefined,
      progress: submitted ? 100 : answering ? 58 : 0,
      score,
      wrongCount: 100 - score,
      result: score >= 60 ? "PASS" : "FAIL",
      backendSync: submitted || answering ? "SYNCED" : "PENDING",
      teacherPadSync: submitted || answering ? "SYNCED" : "PENDING",
      miniProgramSync: syncFailed ? "FAILED" : submitted ? "SYNCED" : "PENDING",
      syncNote: syncFailed ? "学员端同步失败" : submitted ? "三端口径一致" : "等待交卷后同步",
    };
  });
}

const theorySubmissions = createTheorySubmissions();

function exportCsv(rows: TheorySubmission[]) {
  const headers = ["学员", "学号", "手机号", "班级", "作答状态", "开始时间", "交卷时间", "成绩", "错题", "三端同步"];
  const lines = rows.map((item) => [
    item.name,
    item.studentNo,
    item.phone,
    item.className,
    statusText(item.status),
    formatPrintDateTimeMinute(item.startAt),
    formatPrintDateTimeMinute(item.submittedAt),
    `${item.score}分`,
    `${item.wrongCount}题`,
    item.syncNote,
  ]);
  const csv = [headers, ...lines].map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8;" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `随机理论模考作答清单-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

function StudentCell({ item }: { item: TheorySubmission }) {
  return (
    <div className="mock-theory-student">
      <span className="mock-theory-avatar">{item.name.slice(0, 1)}</span>
      <StudentProfilePopover
        studentId={item.studentId}
        name={item.name}
        phone={item.phone}
        trigger={(open) => (
          <button type="button" className="mock-theory-student-trigger" onClick={open}>
            <strong>{item.name}</strong>
            <span>{item.studentNo} · {item.phone}</span>
          </button>
        )}
      />
    </div>
  );
}

function SyncColumn({ item }: { item: TheorySubmission }) {
  const rows = [
    ["系统后台", item.backendSync],
    ["老师端 Pad", item.teacherPadSync],
    ["学员端小程序", item.miniProgramSync],
  ] as const;

  return (
    <div className="mock-theory-sync">
      {rows.map(([label, status]) => (
        <span className={status === "FAILED" ? "danger" : status === "PENDING" ? "warning" : "success"} key={label}>
          {label} {syncText(status)}
        </span>
      ))}
      <small className={item.miniProgramSync === "FAILED" ? "danger" : "success"}>{item.syncNote}</small>
    </div>
  );
}

function createAnswerQuestionColumns(): TableColumnsType<AnswerQuestionRow> {
  return [
    {
      title: "题号",
      dataIndex: "no",
      width: 70,
      render: (value: number) => <strong className="mock-answer-no">{value}</strong>,
    },
    {
      title: "题目 / 题型",
      dataIndex: "title",
      width: 430,
      render: (_, row) => (
        <div className="mock-answer-question">
          <strong>{row.title}</strong>
          <span>{row.questionType} · {row.module} · {row.questionCode}</span>
        </div>
      ),
    },
    {
      title: "现场判定",
      dataIndex: "correct",
      width: 120,
      render: (value: boolean) => (
        <span className={`mock-answer-judge ${value ? "success" : "danger"}`}>
          {value ? <CheckCircle2 size={13} /> : <CircleX size={13} />}
          {value ? "正确" : "错误"}
        </span>
      ),
    },
    {
      title: "学员答案",
      dataIndex: "studentAnswer",
      width: 230,
      render: (value: string, row) => (
        <span className={`mock-answer-pill ${row.correct ? "success" : "danger"}`}>{value}</span>
      ),
    },
    {
      title: "标准答案",
      dataIndex: "standardAnswer",
      width: 230,
      render: (value: string) => <span className="mock-answer-pill success">{value}</span>,
    },
    {
      title: "判定依据",
      dataIndex: "basis",
      width: 340,
      render: (value: string, row) => (
        <span className={row.correct ? "mock-answer-basis" : "mock-answer-basis danger"}>{value}</span>
      ),
    },
    {
      title: "考点与后续",
      dataIndex: "followTitle",
      width: 280,
      render: (_, row) => (
        <div className="mock-answer-follow">
          <strong>{row.followTitle}</strong>
          <span>{row.followText}</span>
        </div>
      ),
    },
  ];
}

function AnswerQuestionTable({ item, scrollY }: { item: TheorySubmission; scrollY?: string }) {
  const rows = useMemo(() => createAnswerQuestionRows(item), [item]);
  const columns = useMemo(() => createAnswerQuestionColumns(), []);

  return (
    <DataTable<AnswerQuestionRow>
      className="mock-answer-question-table"
      rowKey="no"
      columns={columns}
      dataSource={rows}
      pagination={false}
      rowClassName={(row) => (row.correct ? "" : "mock-answer-row-danger")}
      size="middle"
      scroll={scrollY ? { x: 1700, y: scrollY } : { x: 1700 }}
    />
  );
}

function exportAnswerQuestionCsv(item: TheorySubmission) {
  const headers = ["题号", "题目", "题型", "现场判定", "学员答案", "标准答案", "判定依据", "考点", "后续"];
  const rows = createAnswerQuestionRows(item).map((row) => [
    row.no,
    row.title,
    `${row.questionType} · ${row.module} · ${row.questionCode}`,
    row.correct ? "正确" : "错误",
    row.studentAnswer,
    row.standardAnswer,
    row.basis,
    row.followTitle,
    row.followText,
  ]);
  const csv = [headers, ...rows].map((row) => row.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(",")).join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" }));
  link.download = `${item.name}-${item.id}-作答详情.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

function MockExamAnswerDetailPage({ task, submissionId }: { task: MockExamTask; submissionId: string }) {
  const navigate = useNavigate();
  const item = useMemo(
    () => theorySubmissions.find((submission) => submission.id === submissionId) ?? theorySubmissions[0],
    [submissionId],
  );

  return (
    <div className="prototype-page-shell mock-answer-page">
      <PageHeader
        title={
          <div>
            <div className="mock-answer-page-breadcrumb">模拟考试 / 模考任务 / 作答详情</div>
            <div className="mock-answer-page-title-row">
              <Button icon={<ArrowLeft size={16} />} onClick={() => navigate(`/education/mock-exams/tasks/${task.id}`)}>
                返回任务详情
              </Button>
              <div>
                <div>作答详情</div>
                <p>{task.name} · {item.name} · {item.score} 分 · {item.result === "PASS" ? "通过" : "未通过"}</p>
              </div>
            </div>
          </div>
        }
        actions={
          <Space wrap>
            <Button icon={<Download size={16} />} onClick={() => exportAnswerQuestionCsv(item)}>导出作答详情</Button>
          </Space>
        }
      />

      <div className="mock-answer-page-meta">
        <StudentCell item={item} />
        <span>开始时间：{formatPrintDateTimeMinute(item.startAt)}</span>
        <span>交卷时间：{formatPrintDateTimeMinute(item.submittedAt)}</span>
        <span>作答进度：{item.progress} / 100</span>
        <span>同步状态：{item.syncNote}</span>
      </div>

      <section className="mock-answer-page-table">
        <AnswerQuestionTable item={item} />
      </section>
    </div>
  );
}

function RuleSection() {
  const columns: TableColumnsType<(typeof questionRuleRows)[number]> = [
    { title: "知识模块", dataIndex: "module", width: 220 },
    { title: "单选题", dataIndex: "single", width: 120, render: (value: number) => `${value} 题` },
    { title: "判断题", dataIndex: "judge", width: 120, render: (value: number) => `${value} 题` },
    { title: "合计", dataIndex: "total", width: 120, render: (value: number) => `${value} 题` },
    { title: "难度范围", dataIndex: "difficulty", width: 360 },
  ];

  return (
    <section className="mock-theory-panel">
      <div className="mock-theory-panel-head">
        <div>
          <h2>随机组卷规则</h2>
          <p>任务发布后锁定规则版本与学员试卷快照</p>
        </div>
        <span className="mock-theory-lock"><CheckCircle2 size={14} /> 发布快照已锁定</span>
      </div>
      <div className="mock-theory-rule-grid">
        <div><span>组卷规则</span><strong>R-MON-07</strong></div>
        <div><span>规则版本</span><strong>v7.4</strong></div>
        <div><span>发布快照</span><strong>R-MON-07@v7.4#20260714-0800</strong></div>
        <div><span>题量 / 时长 / 及格线</span><strong>100 题 · 45 分钟 · 60 分</strong></div>
      </div>
      <div className="mock-theory-source-grid">
        <div className="success"><strong>纳入来源</strong><p>仅从「中级监控基础练习题库 QB-MON@v18，共 2,846 道可用练习题」的已发布练习题抽取。</p></div>
        <div className="danger"><strong>排除来源</strong><p>固定真题库及全部真题版本不参与随机抽取；已在学员本任务中使用的固定真题目同样排除。</p></div>
      </div>
      <DataTable rowKey="module" columns={columns} dataSource={questionRuleRows} pagination={false} />
    </section>
  );
}

function DetailCard({ title, icon, action, children }: { title: string; icon: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="mock-practical-card">
      <div className="mock-practical-card-head">
        <div className="mock-practical-card-title">{icon}{title}</div>
        {action}
      </div>
      <div className="mock-practical-card-body">{children}</div>
    </section>
  );
}

function PracticalTaskDetailPage({ task }: { task: MockExamTask }) {
  const navigate = useNavigate();
  const questionColumns: TableColumnsType<(typeof practicalQuestionCards)[number]> = [
    { title: "题号", dataIndex: "no", width: 90 },
    { title: "题目 / 类型", dataIndex: "title", width: 320, render: (_, item) => <div><strong>{item.title}</strong><div className="mt-1 text-xs text-slate-500">{item.type} · {item.code}</div></div> },
    { title: "考点", dataIndex: "points", width: 260 },
    { title: "目标用时", dataIndex: "target", width: 120 },
    { title: "端侧要求", key: "terminal", width: 240, render: (_, item) => item.type === "必答题" ? "老师端锁定题目，学生 Pad 逐题语音作答" : "从场景题池抽取，绑定学员后锁定快照" },
  ];
  const studentColumns: TableColumnsType<(typeof practicalStudentRows)[number]> = [
    { title: "学员", dataIndex: "name", width: 120 },
    { title: "座位", dataIndex: "seat", width: 90 },
    { title: "进度", dataIndex: "progress", width: 110 },
    { title: "当前阶段", dataIndex: "phase", width: 130, render: (value: string) => <span className="mock-practical-phase">{value}</span> },
    { title: "结果", dataIndex: "result", width: 160 },
    { title: "关注信号", dataIndex: "focus", width: 150 },
    { title: "同步状态", dataIndex: "sync", width: 170 },
  ];

  return (
    <div className="prototype-page-shell mock-practical-page">
      <PageHeader
        title={<div><div className="mock-theory-breadcrumb">模拟考试 / 老师+Pad 模考详情</div><div>现场实操模考详情</div><div className="mt-1 text-sm font-normal text-slate-500">老师 + 学员 Pad 协同任务、题目快照、端侧流程与同步结果</div></div>}
        actions={<Button icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/mock-exams/tasks")}>返回模考任务</Button>}
      />
      <section className="mock-theory-hero practical">
        <div>
          <span><Tablet size={14} /> 现场实操模考</span>
          <h1>{task.name}</h1>
          <p>任务号 {task.code} · {task.scope} · <StatusTag variant="info" label={task.statusText} /></p>
        </div>
        <div className="mock-theory-hero-info"><span>考试方式</span><strong>{task.modeLabel}</strong></div>
        <div className="mock-theory-hero-info"><span>考试时长</span><strong>{task.durationText}</strong></div>
        <div className="mock-theory-hero-info"><span>复核状态</span><strong>{task.reviewText}</strong></div>
        <div className="mock-theory-hero-info"><span>同步状态</span><strong>{task.syncText ?? "待同步"}</strong></div>
        <div className="mock-theory-hero-actions">
          <Button onClick={() => navigate("/education/mock-exams/teacher-pad")}>打开老师 Pad</Button>
          <Button type="primary" onClick={() => navigate("/education/mock-exams/scenes")}>查看实操场景</Button>
        </div>
      </section>

      <div className="mock-practical-stats">
        {[
          ["本场学员", "28 人"],
          ["已完成", "16 人"],
          ["作答中", "7 人"],
          ["待开考", "5 人"],
          ["异常待复核", task.reviewText.replace("异常待复核 ", "")],
          ["Pad 在线", "27 / 28 台"],
        ].map(([label, value], index) => (
          <div key={label}>
            <span>{label}</span>
            <strong className={index === 4 ? "danger" : index === 1 || index === 5 ? "success" : index === 2 ? "info" : ""}>{value}</strong>
          </div>
        ))}
      </div>

      <div className="mock-practical-columns">
        <div className="mock-practical-main">
          <DetailCard title="本场考试端侧协作" icon={<Users size={18} color="#2563eb" />} action={<span className="mock-practical-pill success">老师端发起 · 学员 Pad 作答</span>}>
            <div className="mock-practical-flow-grid">
              {["老师组织开考", "学生 Pad 接题", "逐题语音作答", "系统初评同步"].map((title, index) => (
                <div className="mock-practical-flow-item" key={title}>
                  <strong>{index + 1}. {title}</strong>
                  <p>{["核对学员、设备、场景素材和 2 道必答题、3 道随机题快照。", "学生端只展示当前题、场景图、热点区域和作答空间。", "AI 读题提示后开始录音，保存热点点击、转写和实际用时。", "正常题直接同步成绩，低置信度、禁止项或录音异常进入复核。"][index]}</p>
                  {index < 3 ? <ArrowRight className="mock-practical-flow-arrow" size={16} /> : null}
                </div>
              ))}
            </div>
          </DetailCard>

          <DetailCard title="本场组题规则" icon={<ClipboardCheck size={18} color="#2563eb" />} action={<span className="mock-practical-pill success">发布并绑定后锁定题目快照</span>}>
            <div className="mock-practical-rule-stats">
              <div><b>2题</b><span>必答题 · 核心门禁</span></div>
              <div><b>3题</b><span>从场景题池随机抽取</span></div>
              <div><b>5题</b><span>逐题语音/热点作答</span></div>
            </div>
            <DataTable rowKey="code" columns={questionColumns} dataSource={practicalQuestionCards} pagination={false} />
          </DetailCard>

          <DetailCard title="学生 Pad 逐题语音作答流程" icon={<Mic size={18} color="#2563eb" />} action={<span className="mock-practical-pill warning">系统正常判定 · 老师仅复核异常</span>}>
            <div className="mock-practical-flow-grid speech">
              {practicalSpeechSteps.map(([title, text], index) => (
                <div className="mock-practical-flow-item" key={title}>
                  <strong>{title}</strong>
                  <p>{text}</p>
                  {index < practicalSpeechSteps.length - 1 ? <ArrowRight className="mock-practical-flow-arrow" size={16} /> : null}
                </div>
              ))}
            </div>
            <div className="mock-practical-alert"><Clock3 size={17} />逾时仅用于训练节奏评估。系统记录目标时长和实际用时，不直接改变题目对错。</div>
          </DetailCard>

          <DetailCard title="学员现场进度" icon={<ListChecks size={18} color="#2563eb" />} action={<Button size="small" onClick={() => navigate("/education/mock-exams/teacher-pad")}>查看老师 Pad 总览</Button>}>
            <DataTable rowKey="seat" columns={studentColumns} dataSource={practicalStudentRows} pagination={false} />
          </DetailCard>
        </div>

        <div className="mock-practical-side">
          <DetailCard title="评分配置" icon={<Settings2 size={18} color="#2563eb" />}>
            <div className="mock-practical-score-grid">
              <div><b>100</b><span>本场满分</span></div>
              <div><b>60</b><span>通过线</span></div>
              <div><b>2/2</b><span>必答通过门槛</span></div>
              <div><b>3</b><span>随机抽题数</span></div>
            </div>
            <h4>整场通过规则</h4>
            <div className="mock-practical-field">总分 ≥ 60，且 2 道必答题全部通过；出现禁止项时进入复核。</div>
            <h4>端侧数据</h4>
            <div className="mock-practical-field">录音、ASR 转写、热点点击、原始判定、复核修正和同步状态全量保留。</div>
          </DetailCard>

          <DetailCard title="薄弱知识点与推荐练习" icon={<BookOpen size={18} color="#2563eb" />}>
            {[
              ["自动喷水灭火系统 · 报警阀组识别", 52, "专项练习 12 题"],
              ["火灾自动报警系统 · 控制器复位", 64, "章节测验 8 题"],
              ["末端试水装置 · 恢复闭环", 78, "真题模拟 6 题"],
            ].map(([label, value, link]) => (
              <div className="mock-practical-weak" key={String(label)}>
                <div><span>{label}</span><b>掌握 {value}%</b></div>
                <div className="mock-practical-progress"><span style={{ width: `${value}%` }} /></div>
                <a>{link}</a>
              </div>
            ))}
          </DetailCard>

          <DetailCard title="讲评与结果同步" icon={<Cloud size={18} color="#2563eb" />}>
            {[
              ["逐题作答旁", "学生只看当前题和场景图，不提前展示答案或考点规则。"],
              ["每题自动判定后", "保存原始语音、转写、热点点击、目标/实际用时和判定依据。"],
              ["整场结束后", "汇总必答通过数、随机题表现、答题节奏、总成绩和薄弱知识点。"],
              ["异常进入老师复核", "复核修正后更新后台、老师端和学员端，并保留操作痕迹。"],
            ].map(([title, text], index) => (
              <div className="mock-practical-sync-item" key={title}>
                <CheckCircle2 size={18} color={index === 3 ? "#f59e0b" : "#16a34a"} />
                <div><strong>{title}</strong><p>{text}</p></div>
              </div>
            ))}
          </DetailCard>

          <DetailCard title="发布设置" icon={<Send size={18} color="#2563eb" />}>
            <div className="mock-practical-chips">
              <span><Users size={14} />{task.scope}</span>
              <span><FileText size={14} />{task.materialTags.join(" · ")}</span>
            </div>
            <div className="mock-practical-form-item"><label>考试方式</label><div>{task.modeLabel}</div></div>
            <div className="mock-practical-form-item"><label>考试时长</label><div>{task.durationText}</div></div>
            <div className="mock-practical-form-item"><label>当前动作</label><div>{task.nextStep}</div></div>
            <Button type="primary" block icon={<Tablet size={16} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>进入老师 Pad</Button>
          </DetailCard>
        </div>
      </div>
    </div>
  );
}

function MockExamDetailPage() {
  const navigate = useNavigate();
  const { id, submissionId } = useParams();
  const location = useLocation();
  const state = location.state as LocationState | null;
  const task = useMemo(
    () => state?.task ?? mockExamTasks.find((item) => String(item.id) === id) ?? mockExamTasks[0],
    [id, state?.task],
  );
  const [form] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({ className: ALL_FILTER, status: ALL_FILTER, result: ALL_FILTER, syncStatus: ALL_FILTER });
  const [page, setPage] = useState(1);

  const filteredItems = useMemo(() => {
    const keyword = normalizeText(filters.keyword);
    return theorySubmissions.filter((item) => {
      if (filters.className && filters.className !== ALL_FILTER && item.className !== filters.className) return false;
      if (filters.status && filters.status !== ALL_FILTER && item.status !== filters.status) return false;
      if (filters.result && filters.result !== ALL_FILTER && item.result !== filters.result) return false;
      if (filters.syncStatus && filters.syncStatus !== ALL_FILTER && ![item.backendSync, item.teacherPadSync, item.miniProgramSync].includes(filters.syncStatus)) return false;
      if (!keyword) return true;
      return [item.name, item.studentNo, item.phone, item.className].some((text) => normalizeText(text).includes(keyword));
    });
  }, [filters]);

  const pagedItems = useMemo(() => {
    const start = (page - 1) * PAGE_SIZE;
    return filteredItems.slice(start, start + PAGE_SIZE);
  }, [filteredItems, page]);

  const columns: TableColumnsType<TheorySubmission> = [
    { title: "学员", dataIndex: "name", width: 250, render: (_, item) => <StudentCell item={item} /> },
    { title: "班级", dataIndex: "className", width: 150 },
    { title: "作答状态", dataIndex: "status", width: 120, render: (_, item) => <StatusTag variant={statusVariant(item.status)} label={statusText(item.status)} /> },
    {
      title: "开始 / 交卷时间",
      dataIndex: "startAt",
      width: 190,
      render: (_, item) => <div><div>{formatPrintDateTimeMinute(item.startAt)}</div><div className="mt-1 text-xs text-slate-500">交卷 {formatPrintDateTimeMinute(item.submittedAt)}</div></div>,
    },
    { title: "作答进度", dataIndex: "progress", width: 130, render: (value: number) => <div><strong>{value} / 100</strong><div className="text-xs text-slate-500">{value === 100 ? "整卷已提交" : "继续作答中"}</div></div> },
    { title: "成绩", dataIndex: "score", width: 100, render: (value: number, item) => <div><strong className={scoreTone(value)}>{value} 分</strong><div className="text-xs text-slate-500">{item.result === "PASS" ? "通过" : "未通过"}</div></div> },
    { title: "错题", dataIndex: "wrongCount", width: 130, render: (value: number) => <div><strong className="text-red-500">{value} 题</strong><div className="text-xs text-slate-500">按 questionId 合并</div></div> },
    { title: "三端同步", key: "sync", width: 250, render: (_, item) => <SyncColumn item={item} /> },
    {
      title: "操作",
      key: "actions",
      width: 210,
      render: (_, item) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="education:mock-exam-task:detail">
            <Button
              size="small"
              type="primary"
              icon={<ListChecks size={14} />}
              onClick={() => navigate(`/education/mock-exams/tasks/${task.id}/submissions/${item.id}`, { state: { task } })}
            >
              作答详情
            </Button>
          </PermissionControl>
          {item.miniProgramSync === "FAILED" ? (
            <PermissionControl permission="education:mock-exam-task:detail">
              <Button size="small" color="default" variant="filled" icon={<RefreshCw size={14} />}>重试同步</Button>
            </PermissionControl>
          ) : null}
        </div>
      ),
    },
  ];

  const handleReset = () => {
    const nextFilters: FilterValues = {
      className: ALL_FILTER,
      status: ALL_FILTER,
      result: ALL_FILTER,
      syncStatus: ALL_FILTER,
    };
    form.setFieldsValue(nextFilters);
    setFilters(nextFilters);
    setPage(1);
  };

  if (task.mode === "TEACHER_PAD") {
    return <PracticalTaskDetailPage task={task} />;
  }

  if (submissionId) {
    return <MockExamAnswerDetailPage task={task} submissionId={submissionId} />;
  }

  return (
    <div className="prototype-page-shell mock-theory-page">
      <PageHeader
        title={<div><div className="mock-theory-breadcrumb">模拟考试 / 随机理论模考详情</div><div className="mock-theory-title-row"><Button icon={<ArrowLeft size={16} />} onClick={() => navigate("/education/mock-exams/tasks")}>返回模考任务</Button><div><div>随机理论模考详情</div><p>组卷规则、任务状态与全体学员作答结果</p></div></div></div>}
        actions={<Space wrap><Button icon={<Download size={16} />} onClick={() => exportCsv(filteredItems)}>导出作答清单</Button><Button type="primary" icon={<Settings2 size={16} />} onClick={() => Modal.info({ title: "任务设置", content: "当前为截图原型数据，后续接入接口后可在这里配置开放范围、发布时间和重考策略。", okText: "知道了" })}>任务设置</Button></Space>}
      />

      <section className="mock-theory-hero">
        <div>
          <span><SlidersHorizontal size={14} /> 随机理论模考</span>
          <h1>{task.name}</h1>
          <p>任务号 {task.code} · <StatusTag variant="info" label={task.statusText} /></p>
        </div>
        <div className="mock-theory-hero-info"><span>开放范围</span><strong>监控方向全部学员 · 182 人</strong></div>
        <div className="mock-theory-hero-info"><span>开放时间</span><strong>{formatPrintDateTimeMinute(taskWindowStart)} 至 {formatPrintDateTimeMinute(taskWindowEnd)}</strong></div>
        <div className="mock-theory-hero-info"><span>负责教研</span><strong>李教研 · 总部</strong></div>
      </section>

      <div className="mock-theory-stats">
        {[["应考学员", "182 人"], ["已交卷", "124 人"], ["作答中", "18 人"], ["平均分", "72.2 分"], ["通过率", "75.8%"], ["同步异常", "3 人"]].map(([label, value], index) => (
          <div key={label}><span>{label}</span><strong className={index === 4 ? "success" : index === 5 ? "danger" : index === 2 ? "info" : ""}>{value}</strong></div>
        ))}
      </div>

      <div className="mock-theory-warning"><AlertTriangle size={16} /><span>3 名学员存在三端同步异常，成绩仍以统一做题记录为准。</span><Button size="small">只看异常</Button></div>

      <RuleSection />

      <section className="mock-theory-panel">
        <div className="mock-theory-panel-head">
          <div><h2>学员作答筛选</h2><p>筛选条件仅影响当前作答清单展示与导出结果</p></div>
        </div>
        <Form form={form} layout="vertical" initialValues={filters}>
          <div className="mock-theory-filter-grid">
            <Form.Item name="keyword" label="学员">
              <Input allowClear placeholder="姓名 / 学号 / 手机" />
            </Form.Item>
            <Form.Item name="className" label="班级">
              <Select options={classOptions} searchMode="local" />
            </Form.Item>
            <Form.Item name="status" label="作答状态">
              <Select options={statusOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="result" label="考试结果">
              <Select options={resultOptions} searchMode="off" />
            </Form.Item>
            <Form.Item name="syncStatus" label="同步状态">
              <Select options={syncOptions} searchMode="off" />
            </Form.Item>
            <div className="mock-theory-filter-actions">
              <Button type="primary" icon={<Search size={16} />} onClick={() => { setFilters(form.getFieldsValue()); setPage(1); }}>查询</Button>
              <Button icon={<RotateCcw size={16} />} onClick={handleReset}>重置</Button>
            </div>
          </div>
        </Form>
      </section>

      <div className="prototype-table-card">
        <DataTable<TheorySubmission>
          rowKey="id"
          columns={columns}
          dataSource={pagedItems}
          pagination={{ current: page, pageSize: PAGE_SIZE, total: filteredItems.length, showSizeChanger: false, onChange: setPage }}
        />
      </div>
    </div>
  );
}

export default MockExamDetailPage;
