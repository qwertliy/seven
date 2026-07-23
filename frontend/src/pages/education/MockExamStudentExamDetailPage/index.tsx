import { useMemo, useState } from "react";
import { Button, Tag, message } from "antd";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Circle,
  Cloud,
  Eye,
  Headphones,
  History,
  RefreshCw,
  ShieldAlert,
  Users,
  X,
} from "lucide-react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import type { OverviewStudent, QuestionState } from "../MockExamTeacherPadPage/components/StudentExamTable";
import "./index.css";

type LocationState = { student?: OverviewStudent };

const questionTitles = [
  "报警阀组识别",
  "末端试水与压力记录",
  "控制柜手动启停消防水泵",
  "主备泵切换",
  "手动/自动状态切换",
];
const questionKinds = ["必答题", "必答题", "随机抽题", "随机抽题", "随机抽题"];
const targets = ["01:30", "01:15", "01:00", "00:50", "00:45"];

const stateLabels: Record<QuestionState, string> = {
  PASSED: "已通过",
  WORKING: "作答中",
  ERROR: "有错误",
  PENDING_REVIEW: "待复核",
  NOT_STARTED: "未开始",
};

function defaultStudent(id: string | undefined): OverviewStudent {
  const seatNo = Number(id?.match(/(\d+)$/)?.[1] ?? 7);
  return {
    id: seatNo,
    name: ["张三", "李四", "王五"][seatNo % 3],
    studentNo: `202603${String(seatNo + 5).padStart(2, "0")}`,
    seat: `B-${String(seatNo).padStart(2, "0")}`,
    group: "GROUP_1",
    progress: 0,
    status: "WAITING",
    currentQuestion: "等待设备连接",
    currentStage: "待进入",
    examPhase: "WAITING_START",
    completedQuestions: 0,
    hotspots: [],
    lastSeen: "10:36:09",
    questionStates: ["NOT_STARTED", "NOT_STARTED", "NOT_STARTED", "NOT_STARTED", "NOT_STARTED"],
    focusSignal: "OFFLINE",
    syncStatus: "PENDING",
    operation: "DETAIL",
  };
}

function getQuestionState(student: OverviewStudent, index: number): QuestionState {
  return student.questionStates?.[index] ?? (
    student.status === "WAITING"
      ? "NOT_STARTED"
      : student.status === "COMPLETED" || index < student.progress
        ? "PASSED"
        : index === student.progress
          ? "WORKING"
          : "NOT_STARTED"
  );
}

function stateClass(state: QuestionState) {
  if (state === "PASSED") return "passed";
  if (state === "WORKING") return "working";
  if (state === "ERROR") return "error";
  if (state === "PENDING_REVIEW") return "review";
  return "waiting";
}

function ExamProgress({ student }: { student: OverviewStudent }) {
  return (
    <section className="student-detail-card progress-card">
      <div className="student-detail-card-title">
        <div><strong>考试进度时间线</strong><span>已完成 {student.completedQuestions} 题 · 当前第 {Math.min(student.completedQuestions + 1, 5)} 题</span></div>
        <Tag color={student.status === "COMPLETED" ? "green" : student.status === "WAITING" ? "default" : "blue"}>{student.status === "COMPLETED" ? "已完成" : student.status === "WAITING" ? "未开始" : "作答中"}</Tag>
      </div>
      <div className="student-detail-timeline">
        {questionTitles.map((title, index) => {
          const state = getQuestionState(student, index);
          const done = state === "PASSED" || state === "ERROR" || state === "PENDING_REVIEW";
          return <div className={`student-detail-step ${stateClass(state)}`} key={title}>
            <span className="student-detail-step-dot">{state === "ERROR" ? <X size={16} /> : done ? <Check size={16} /> : state === "WORKING" ? <Headphones size={15} /> : <Circle size={13} />}</span>
            <strong>Q{index + 1} {title}</strong>
            <small>{questionKinds[index]} · {stateLabels[state]}</small>
            <small>目标 {targets[index]} / 用时 {state === "NOT_STARTED" ? "--" : index === 2 && state === "WORKING" ? "06:12" : student.currentElapsed ?? "01:18"}</small>
          </div>;
        })}
      </div>
    </section>
  );
}

function QuestionCard({ student, index }: { student: OverviewStudent; index: number }) {
  const state = getQuestionState(student, index);
  const attention = state === "ERROR" || state === "PENDING_REVIEW";
  const transcript = state === "NOT_STARTED"
    ? "尚未进入本题。"
    : index === 0
      ? "先确认报警阀组、压力开关和水力警铃，再查看阀门状态。"
      : index === 1
        ? "开启末端试水阀，观察出水并报告压力值，随后关闭阀门确认恢复。"
        : index === 2
          ? "确认控制柜处于手动状态，启动消防水泵并核对运行反馈，随后停止并确认停泵状态。"
          : index === 3
            ? "先切换主泵，再关闭备用泵，确认控制柜反馈。"
            : "确认现场条件后，将控制状态切到自动，查看联动反馈。";

  return (
    <article className={`student-detail-question-card ${stateClass(state)}`}>
      <header>
        <div className="student-detail-question-title"><span>Q{index + 1}</span><div><strong>{questionTitles[index]}</strong><small><Tag color={index < 2 ? "blue" : "purple"}>{questionKinds[index]}</Tag> 目标 {targets[index]} · 实际 {state === "NOT_STARTED" ? "--" : index === 2 && state === "WORKING" ? "06:12" : student.currentElapsed ?? "01:18"}</small></div></div>
        <div className="student-detail-question-score"><Tag color={attention ? "red" : state === "PASSED" ? "green" : state === "WORKING" ? "blue" : "default"}>{stateLabels[state]}</Tag><strong>{state === "PASSED" ? `${index === 1 ? 16 : 20}/20` : "--"}</strong></div>
      </header>
      <div className="student-detail-question-meta"><span>题型来源<br /><b>{index < 2 ? "必答题 · 必须通过" : "随机抽题 · 系统随机选中"}</b></span><span>当前阶段<br /><b>{state === "WORKING" ? "语音作答" : stateLabels[state]}</b></span><span>AI 读题时间<br /><b>{state === "NOT_STARTED" ? "--" : "10:23:01"}</b></span><span>提示音时间<br /><b>{state === "NOT_STARTED" ? "--" : "10:23:13"}</b></span><span>目标 / 实际用时<br /><b className={attention ? "warning-text" : "success-text"}>{targets[index]} / {state === "NOT_STARTED" ? "--" : student.currentElapsed ?? "01:18"}</b></span><span>返题同步<br /><b className="success-text">后台 / 老师端 / 小程序已同步</b></span></div>
      <div className="student-detail-phase-line">{["AI读题", "等待提示音", "语音作答", "AI判定", "已判定"].map((item, phaseIndex) => <span className={phaseIndex < (state === "NOT_STARTED" ? 0 : state === "WORKING" ? 3 : 5) ? "active" : phaseIndex === 2 && state === "WORKING" ? "current" : ""} key={item}><i />{item}</span>)}</div>
      <div className="student-detail-answer-grid"><div className="student-detail-transcript"><h4><Headphones size={14} /> 学员语音转写 / 原始录音 <small>{state === "NOT_STARTED" ? "-- · 尚未录音" : "01:18 · 可回放录音"}</small></h4><p>{transcript}</p></div><div className="student-detail-ai-result"><h4><Cloud size={14} /> 系统自动判定 <small>{state === "NOT_STARTED" ? "待生成" : "置信度 94%"}</small></h4><label>命中考点</label><div className="student-detail-tags"><span>{index === 0 ? "报警阀组" : index === 1 ? "末端试水阀" : "手动状态"}</span><span>{index === 1 ? "压力值报告" : "启动反馈"}</span></div><label>{attention ? "缺失 / 错误考点" : "判断依据"}</label><div className={attention ? "student-detail-error-tag" : "student-detail-evidence"}>{attention ? "切换后反馈确认" : "设备指令与语音关键词均命中"}</div><p>{state === "NOT_STARTED" ? "尚未产生系统判定。" : attention ? "系统自动判定：存在异常，进入老师复核。" : "系统自动判定正确；本题知识点已掌握。"}</p></div></div>
      {attention ? <footer><Button size="small" icon={<Users size={14} />}>查看同类错点学员</Button><Button size="small" type="primary">加入强化</Button></footer> : null}
    </article>
  );
}

function StudentExamDetailPage() {
  const navigate = useNavigate();
  const { studentId } = useParams();
  const location = useLocation();
  const student = useMemo(() => (location.state as LocationState | null)?.student ?? defaultStudent(studentId), [location.state, studentId]);
  const completed = student.status === "COMPLETED";
  const isOffline = student.status === "WAITING";
  const [showOnlyAttention, setShowOnlyAttention] = useState(false);
  const score = student.score ?? (completed ? 88 : student.currentScore?.split("/")[0].trim() ?? "--");
  const hasAttention = student.status === "ATTENTION" || student.questionStates?.some((state) => state === "ERROR" || state === "PENDING_REVIEW");

  return <div className="student-exam-detail-page">
    <section className="student-detail-hero"><div className="student-detail-hero-title"><Button icon={<ArrowLeft size={20} />} onClick={() => navigate("/education/mock-exams/teacher-pad")} aria-label="返回" /><div><h1>学员模拟考试详情</h1><p>逐题跟题、提示音、语音作答、系统判定与同步证据</p></div></div><div className="student-detail-hero-actions"><Button icon={<RefreshCw size={15} />} onClick={() => message.success("已刷新最新考试结果")}>刷新结果</Button>{hasAttention ? <PermissionControl permission="education:mock-exam-review:view"><Button className="student-detail-review-button" icon={<ShieldAlert size={15} />} onClick={() => navigate("/education/mock-exams/review", { state: { student } })}>异常复核</Button></PermissionControl> : null}<Button type="primary" icon={<Users size={15} />} onClick={() => navigate("/education/mock-exams/teacher-pad")}>返回监考总览</Button></div><div className="student-detail-meta"><span>2026-07 中级监控实操模考（第2场）</span><span>消操中级监控 · 7月周末班</span><span>巴南校区 · 实操区 B</span><span>Q1-Q2 必答题 · Q3-Q5 随机抽题</span><span>5题等权 · 每题20分</span><span>目标时长 01:30 → 01:15 → 01:00 → 00:50 → 00:45</span><span>安排编号 ASG-20260713-{student.seat.replace("-", "")}</span></div></section>
    <div className="student-detail-summary-grid"><div className="student-summary identity"><span className="student-summary-avatar">{student.name.slice(0, 1)}</span><StudentProfilePopover studentId={student.sourceId} name={student.name} trigger={(open) => <button type="button" className="student-summary-identity-trigger" onClick={open}><h2>{student.name}</h2><p>学号 {student.studentNo} · 座位 {student.seat} · 学员 Pad {student.seat.replace("B-", "Pad ")}</p></button>} /></div><Summary label="整场进度" value={`${student.completedQuestions} / 5`} /><Summary label="系统当前得分" value={String(score)} tone={completed ? "green" : "orange"} suffix={score === "--" ? "" : " / 100"} /><Summary label="已识别错误考点" value={String(student.hotspots.length || 0)} suffix="个" /><Summary label="当前状态" value={isOffline ? "未开始" : completed ? "已完成" : `${student.currentQuestion} · ${student.currentStage}`} /><Summary label="最近活动" value={formatActivity(student.lastSeen, completed)} /></div>
    {isOffline ? <div className="student-detail-alert"><AlertTriangle size={19} /><strong>学员 Pad 已离线</strong><span>设备最后在线时间 {student.lastSeen}；考试安排仍保留，可重新连接后继续。</span><Button size="small">查看设备</Button></div> : student.status === "ATTENTION" ? <div className="student-detail-alert"><AlertTriangle size={19} /><strong>{student.currentQuestion} 用时超过训练目标</strong><span>当前正在“{student.currentStage}”，节奏仅辅助评估，可到现场确认是否需要帮助。</span><Button size="small">标记关注</Button></div> : null}
    <div className="student-detail-layout"><main><ExamProgress student={student} /><section className="student-detail-card questions-card"><div className="student-detail-card-title"><div><strong>逐题过程与系统判定</strong><span>节奏仅辅助评估，不直接扣分；正常题由系统自动判定</span></div><Button size="small" icon={<Eye size={14} />} onClick={() => setShowOnlyAttention((value) => !value)}>{showOnlyAttention ? "显示全部题目" : "仅看异常/当前题"}</Button></div><div className="student-detail-question-list">{questionTitles.map((_, index) => ({ index, state: getQuestionState(student, index) })).filter(({ state }) => !showOnlyAttention || state === "WORKING" || state === "ERROR" || state === "PENDING_REVIEW").map(({ index }) => <QuestionCard key={index} student={student} index={index} />)}</div></section></main><aside><SyncPanel student={student} /><section className="student-detail-card"><div className="student-detail-card-title"><strong>老师后续动作</strong><span>仅异常复核，不介入正常自动判定</span></div><div className="student-detail-side-actions"><Button icon={<Users size={14} />} onClick={() => message.info("正在查找同类错点学员")}>查看同类学员</Button><Button type="primary" onClick={() => message.success("已加入强化练习")}>加入强化</Button></div><h3><History size={15} /> 状态记录</h3><div className="student-detail-history"><p><b>10:44:18</b><span>老师 Pad 收到 Q3 语音作答活动</span></p><p><b>10:38:19</b><span>Q3 提示音响起并开始语音作答</span></p><p><b>10:38:06</b><span>Q3 AI 读题完成</span></p><p><b>10:32:41</b><span>Q2 系统自动判定通过</span></p></div></section></aside></div>
  </div>;
}

function Summary({ label, value, tone = "default", suffix = "" }: { label: string; value: string; tone?: string; suffix?: string }) { return <div className={`student-summary metric ${tone}`}><span>{label}</span><strong>{value}<small>{suffix}</small></strong></div>; }
function formatActivity(value: string, completed: boolean) { return completed ? `${value} 完成` : value === "--" ? "--" : `${value}前`; }
function SyncPanel({ student }: { student: OverviewStudent }) { const offline = student.status === "WAITING"; return <section className="student-detail-card sync-panel"><div className="student-detail-card-title"><div><strong>三端同步状态</strong><span>{offline ? "2 / 3" : student.status === "COMPLETED" ? "3 / 3" : "2 / 3"} 已完成</span></div></div>{[["后台", offline ? "考试安排已下发" : "已同步", "10:30:02"], ["老师 Pad", offline ? "已显示离线信号" : "已同步", student.lastSeen], ["学员小程序", offline ? "待同步" : "已同步", offline ? "等待设备重新连接" : "成绩与知识点已写入"]].map(([title, status, detail], index) => <div className={`sync-panel-item ${index === 2 && offline ? "pending" : ""}`} key={title}><span>{index === 2 && offline ? <Circle size={16} /> : <Cloud size={16} />}</span><div><strong>{title} · {status}</strong><small>{detail}</small></div></div>)}<h3>异常补传</h3><p className="sync-panel-empty">当前没有待补传记录</p></section>; }

export default StudentExamDetailPage;
