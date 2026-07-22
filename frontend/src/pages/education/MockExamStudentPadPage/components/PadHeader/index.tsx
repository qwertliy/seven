import { RefreshCcw, MonitorSmartphone, Wifi } from "lucide-react";
import type { PadAssignment } from "../../types";
import "./index.css";

type PadHeaderProps = {
  assignment?: PadAssignment;
  onClearBinding?: () => void;
  exam?: {
    questionIndex: number;
    questionCount: number;
    targetSeconds: number;
    totalSeconds: number;
  };
};

function formatDuration(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

/** Render the fixed identity and connection header for the student Pad. */
function PadHeader({ assignment, onClearBinding, exam }: PadHeaderProps) {
  return (
    <header className={`student-pad-header ${exam ? "student-pad-header-exam" : ""}`}>
      <div className="student-pad-brand">
        <span className="student-pad-brand-icon">
          <MonitorSmartphone size={24} />
        </span>
        <div>
          <h1>{exam ? "学员 Pad · 逐题模拟考试" : "学员 Pad · 考试任务"}</h1>
          <p>{exam ? "AI 读题 · 提示音后语音作答 · 系统逐题判定" : "按老师安排进入现场考试"}</p>
        </div>
      </div>
      <div className="student-pad-header-meta">
        <span className="student-pad-pill student-pad-pill-online">
          <Wifi size={14} /> {exam ? "考试服务已连接" : "已连接考场"}
        </span>
        <span className="student-pad-pill">
          {assignment ? `${assignment.studentName} · ${assignment.seatNo}` : "待绑定学员"}
        </span>
        {assignment && !exam && onClearBinding ? (
          <button className="student-pad-switch-binding" type="button" onClick={onClearBinding}>
            <RefreshCcw size={14} /> 切换绑定
          </button>
        ) : null}
        {exam ? (
          <>
            <span className="student-pad-pill">
              第 {exam.questionIndex + 1} / {exam.questionCount} 题
            </span>
            <span className="student-pad-target-time">
              目标 {formatDuration(exam.targetSeconds)}
            </span>
            <span className="student-pad-pill">总用时 {formatDuration(exam.totalSeconds)}</span>
          </>
        ) : null}
      </div>
    </header>
  );
}

export default PadHeader;
