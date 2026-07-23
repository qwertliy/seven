import { LockKeyhole, Mic2, Shuffle } from "lucide-react";
import { PAD_TASK_CONFIGS } from "../../data";
import type { PadAssignment, PadExamQuestion } from "../../types";
import "./index.css";

type ExamQuestionSidebarProps = {
  assignment: PadAssignment;
  questions: PadExamQuestion[];
  currentIndex: number;
  completedQuestionIds: Set<number>;
  onSelectQuestion: (index: number) => void;
};

/** Render the locked question snapshot and per-question progress. */
function ExamQuestionSidebar({
  assignment,
  questions,
  currentIndex,
  completedQuestionIds,
  onSelectQuestion,
}: ExamQuestionSidebarProps) {
  const task = PAD_TASK_CONFIGS[assignment.taskType];
  const progress = Math.round((completedQuestionIds.size / questions.length) * 100);

  return (
    <aside className="student-pad-exam-panel student-pad-question-sidebar">
      <div className="student-pad-exam-panel-head">
        <strong>本场题目</strong>
        <span>{completedQuestionIds.size} / {questions.length} 已判定</span>
      </div>
      <div className="student-pad-question-sidebar-body">
        <div className="student-pad-exam-identity">
          <strong>{task.title}</strong>
          <span>{assignment.studentName} · {assignment.seatNo} · 安排 {assignment.assignmentId}</span>
          <small><LockKeyhole size={12} /> QSN-{assignment.assignmentId}-v1 · {task.requiredCount} 道必答 + {task.questionCount - task.requiredCount} 道随机 · 绑定后锁定</small>
        </div>
        <div className="student-pad-progress-label">
          <span>整场进度</span><b>{progress}%</b>
        </div>
        <div className="student-pad-progress-track">
          <span style={{ width: `${progress}%` }} />
        </div>
        <div className="student-pad-question-legend">
          <span className="is-required">必答题</span>
          <span className="is-random"><Shuffle size={11} /> 随机抽题</span>
          <span className="is-time">递减目标时长</span>
        </div>
        <div className="student-pad-question-list">
          {questions.map((question, index) => {
            const active = currentIndex === index;
            const completed = completedQuestionIds.has(question.id);
            return (
              <button
                className={`${active ? "is-active" : ""} ${completed ? "is-completed" : ""}`}
                key={question.id}
                type="button"
                onClick={() => onSelectQuestion(index)}
              >
                <span className="student-pad-question-no">{completed ? "✓" : `Q${question.id}`}</span>
                <span className="student-pad-question-copy">
                  <b>Q{question.id} {question.title}</b>
                  <small>{completed ? "系统判定完成" : `等待${question.id === currentIndex + 1 ? " AI 读题" : "前题完成"} · 目标 ${question.targetSeconds}秒`}</small>
                </span>
                <em className={question.kind === "required" ? "is-required" : "is-random"}>
                  {question.kind === "required" ? "必答题" : "随机抽题"}
                </em>
              </button>
            );
          })}
        </div>
        <div className="student-pad-question-sync-note">
          <Mic2 size={13} /> 每题判定后实时写入后台和老师 Pad；整场结束后同步成绩、逐题证据与知识点到学员小程序。
        </div>
      </div>
    </aside>
  );
}

export default ExamQuestionSidebar;
