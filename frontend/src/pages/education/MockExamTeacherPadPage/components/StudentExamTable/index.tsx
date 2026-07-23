import { AlertTriangle, CheckCircle2, Eye, RefreshCw, ShieldAlert, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import "./index.css";

export type OverviewStudent = {
  id: number;
  sourceId?: number;
  name: string;
  studentNo: string;
  seat: string;
  group: string;
  progress: number;
  status: "WAITING" | "WORKING" | "COMPLETED" | "ATTENTION";
  currentQuestion: string;
  currentStage: string;
  examPhase: ExamPhase;
  score?: number;
  completedQuestions: number;
  duration?: string;
  hotspots: string[];
  lastSeen: string;
  questionStates?: QuestionState[];
  currentElapsed?: string;
  currentTarget?: string;
  currentScore?: string;
  currentResult?: string;
  focusSignal?: FocusSignal;
  syncStatus?: SyncStatus;
  syncTime?: string;
  operation?: "DETAIL" | "REVIEW" | "RESEND";
};

export type QuestionState = "PASSED" | "WORKING" | "ERROR" | "PENDING_REVIEW" | "NOT_STARTED";
export type FocusSignal = "NORMAL" | "PACE_SLOW" | "OFFLINE" | "LOW_CONFIDENCE" | "RECORDING_MISSING" | "FORBIDDEN" | "SYNC_FAILED";
export type ExamPhase = "AI_READING" | "WAITING_PROMPT" | "VOICE_ANSWERING" | "AI_JUDGING" | "JUDGED" | "WAITING_START";
export type SyncStatus = "RECEIVED" | "SYNCED" | "FAILED" | "PENDING";

export type OverviewFilter = {
  activeTab: string;
  keyword: string;
  group: string;
  examStatus: string;
  attentionSignal: string;
  stage: string;
  errorPoint: string;
};

type Props = {
  students: OverviewStudent[];
  onDetail: (student: OverviewStudent) => void;
  onReview?: (student: OverviewStudent) => void;
};

const questionTitles = ["报警阀组识别", "末端试水与压力记录", "控制柜手动启停消防水泵", "主备泵切换", "手动/自动状态切换"];
const questionKinds = ["必答题", "必答题", "随机抽题", "随机抽题", "随机抽题"];
const groupLabels: Record<string, string> = { GROUP_1: "第1组", GROUP_2: "第2组", GROUP_3: "第3组" };

/** Render the horizontally scrollable student monitoring table. */
function StudentExamTable({ students, onDetail, onReview = onDetail }: Props) {
  return (
    <div className="student-exam-table-wrap">
      <table className="student-exam-table">
        <thead><tr><th className="student-col">学员</th><th>分组</th><th>总体进度</th><th className="question-col">Q1–Q5 逐题状态 / 节奏</th><th className="current-col">当前题 / 阶段</th><th>系统结果</th><th>错误考点</th><th>关注信号</th><th>三端同步</th><th className="operation-col">操作</th></tr></thead>
        <tbody>{students.map((student) => <tr key={`${student.id}-${student.seat}`} className={student.status === "ATTENTION" ? "attention-row" : ""}>
          <td className="student-col"><div className="student-cell"><span className="student-avatar">{student.name.slice(0, 1)}</span><div><StudentProfilePopover studentId={student.sourceId} name={student.name} trigger={(open) => <button type="button" className="student-name" onClick={open}>{student.name}</button>} /><small>{student.studentNo} · {student.seat}</small></div></div></td>
          <td><span className="group-badge">{groupLabels[student.group] ?? student.group}</span></td>
          <td><div className="progress-cell"><strong>{student.completedQuestions} / 5</strong><span className="progress-track"><i style={{ width: `${student.progress * 20}%` }} className={student.status === "COMPLETED" ? "done" : ""} /></span><small>{student.status === "WAITING" ? "尚未进入考试" : student.status === "COMPLETED" ? `${student.duration ?? ""} 完成` : "进度正常"}</small></div></td>
          <td><div className="question-cells">{questionTitles.map((title, index) => <QuestionCell key={title} index={index} title={title} student={student} />)}</div></td>
          <td><div className="current-cell"><strong>{student.currentQuestion === "等待设备连接" ? "等待设备连接" : `${student.currentQuestion} ${student.currentStage}`}</strong><small>{student.status === "WAITING" ? `最后在线 ${student.lastSeen}` : `AI判定 · 目标 ${student.currentTarget ?? "01:00"} / 用时 ${student.currentElapsed ?? "00:58"}`}</small>{student.status === "ATTENTION" ? <b className="current-warning">{student.currentResult ?? "Q2 结果待复核"}</b> : null}</div></td>
          <td><div className={`result-cell ${student.status.toLowerCase()}`}>{student.status === "WAITING" ? <><b>--</b><small>尚无结果</small></> : <><b>{student.currentScore ?? student.score ?? "--"}</b><small>{student.currentResult ?? (student.status === "COMPLETED" ? "系统判定：通过" : "已判定")}</small></>}</div></td>
          <td><div className="hotspot-cell">{student.hotspots.length ? student.hotspots.map((item) => <span key={item}>{item}</span>) : <em>暂无已确认错点</em>}</div></td>
          <td><FocusSignalBadge signal={student.focusSignal ?? (student.status === "WAITING" ? "OFFLINE" : student.status === "ATTENTION" ? "PACE_SLOW" : "NORMAL")} /></td>
          <td><SyncBadge status={student.syncStatus ?? (student.status === "WAITING" ? "PENDING" : student.status === "COMPLETED" ? "SYNCED" : "RECEIVED")} time={student.syncTime ?? student.lastSeen} /></td>
          <td><div className="operation-actions"><PermissionControl permission="education:mock-exam-pad:view"><button type="button" className="detail-button secondary" onClick={() => onDetail(student)}>{student.operation === "REVIEW" ? "详情" : <><Eye size={14} />查看详情</>}</button></PermissionControl>{student.operation === "REVIEW" ? <PermissionControl permission="education:mock-exam-review:view"><button type="button" className="review-button" onClick={() => onReview(student)}>异常复核</button></PermissionControl> : student.operation === "RESEND" ? <PermissionControl permission="education:mock-exam-pad:view"><button type="button" className="resend-button" onClick={() => onDetail(student)}><RefreshCw size={13} />补传</button></PermissionControl> : null}</div></td>
        </tr>)}</tbody>
      </table>
    </div>
  );
}

function QuestionCell({ index, title, student }: { index: number; title: string; student: OverviewStudent }) {
  const state = student.questionStates?.[index] ?? (student.status === "WAITING" ? "NOT_STARTED" : student.status === "COMPLETED" || index < student.progress ? "PASSED" : student.status === "ATTENTION" && (index === student.progress || index === 1) ? "ERROR" : student.status === "WORKING" && index === student.progress ? "WORKING" : "NOT_STARTED");
  const stateLabels: Record<QuestionState, string> = { PASSED: "已通过", WORKING: "作答中", ERROR: "有错误", PENDING_REVIEW: "待复核", NOT_STARTED: "未开始" };
  const className = state === "PASSED" ? "passed" : state === "WORKING" ? "working" : state === "ERROR" ? "error" : state === "PENDING_REVIEW" ? "pending-review" : "waiting";
  const target = ["01:30", "01:15", "01:00", "00:50", "00:45"][index];
  const elapsed = state === "NOT_STARTED" ? "--" : index === 1 && state === "ERROR" ? "01:28" : index === 2 && state === "WORKING" ? "06:12" : `00:${String(42 + index).padStart(2, "0")}`;
  const pace = state === "ERROR" || state === "PENDING_REVIEW" ? "慢 12秒 · 接近目标" : state === "PASSED" ? `比目标快 ${String(3 + index).padStart(2, "0")}秒` : state === "NOT_STARTED" ? "尚未形成节奏" : "进行中";
  return <div className={`question-cell ${className}`}><div><b>Q{index + 1} · {stateLabels[state]} <i>{questionKinds[index]}</i></b><span>{title}</span></div><small>{state === "NOT_STARTED" ? `待进入 · 目标 ${target} / 用时 --` : state === "WORKING" ? `语音作答 · 目标 ${target} / 用时 ${elapsed}` : state === "PENDING_REVIEW" ? `AI判定 · 目标 ${target} / 用时 ${elapsed}` : `已判定 · 目标 ${target} / 用时 ${elapsed}`}</small><strong>{pace}</strong></div>;
}

function FocusSignalBadge({ signal }: { signal: FocusSignal }) {
  const content: Record<FocusSignal, { label: string; className: string; icon: ReactNode }> = {
    NORMAL: { label: "无异常", className: "normal", icon: <CheckCircle2 size={14} /> },
    PACE_SLOW: { label: "节奏明显偏慢", className: "timeout", icon: <AlertTriangle size={14} /> },
    OFFLINE: { label: "设备离线", className: "offline", icon: <WifiOff size={14} /> },
    LOW_CONFIDENCE: { label: "低置信度", className: "low-confidence", icon: <ShieldAlert size={14} /> },
    RECORDING_MISSING: { label: "录音缺失", className: "low-confidence", icon: <AlertTriangle size={14} /> },
    FORBIDDEN: { label: "命中禁项", className: "forbidden", icon: <ShieldAlert size={14} /> },
    SYNC_FAILED: { label: "同步失败", className: "forbidden", icon: <RefreshCw size={14} /> },
  };
  const item = content[signal];
  return <span className={`focus-badge ${item.className}`}>{item.icon}{item.label}</span>;
}

function SyncBadge({ status, time }: { status: SyncStatus; time: string }) {
  const content: Record<SyncStatus, { label: string; detail: string; className: string }> = {
    RECEIVED: { label: "老师端 / 后台已收到", detail: "小程序待整场完成", className: "received" },
    SYNCED: { label: "3 / 3 已同步", detail: time, className: "synced" },
    FAILED: { label: "小程序同步失败", detail: "小程序待补传", className: "failed" },
    PENDING: { label: "等待学员 Pad", detail: "安排编号已下发", className: "pending" },
  };
  const item = content[status];
  return <div className={`sync-badge ${item.className}`}><strong>{item.label}</strong><small>{item.detail}</small></div>;
}

export default StudentExamTable;
