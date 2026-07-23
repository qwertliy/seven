import { CheckCircle2, CircleAlert, Clock3, Users } from "lucide-react";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import type { MockExamQuestion, MockExamStudent } from "@/api/mockExam";

type CandidateQueueProps = {
  students: MockExamStudent[];
  questions: MockExamQuestion[];
  activeStudentId: number;
  questionIndex: number;
  onStudentChange: (studentId: number) => void;
  onQuestionChange: (questionIndex: number) => void;
};

const STATUS_LABELS = {
  SCORING: "评分中",
  LOW_CONFIDENCE: "低置信度",
  FORBIDDEN_HIT: "禁止性命中",
  COMPLETED: "已完成",
  WAITING: "待测",
};

/** Render the candidate queue and question switcher for the PAD workbench. */
function CandidateQueue({ students, questions, activeStudentId, questionIndex, onStudentChange, onQuestionChange }: CandidateQueueProps) {
  return (
    <aside className="mock-pad-card mock-pad-queue">
      <div className="mock-pad-card-title">
        <span><Users size={17} />考生队列</span>
        <b>{students.length + 11}/28</b>
      </div>

      <div className="mock-pad-question-switcher">
        <div className="mock-pad-section-label">当前题卡切换</div>
        <div className="mock-pad-question-current">
          <button type="button" onClick={() => onQuestionChange(Math.max(0, questionIndex - 1))} aria-label="上一题">‹</button>
          <strong>第 {questionIndex + 1}/{questions.length} 题 · {questions[questionIndex]?.shortTitle}</strong>
          <button type="button" onClick={() => onQuestionChange(Math.min(questions.length - 1, questionIndex + 1))} aria-label="下一题">›</button>
        </div>
        <div className="mock-pad-question-tabs">
          {questions.map((question, index) => (
            <button key={question.title} type="button" className={index === questionIndex ? "active" : ""} onClick={() => onQuestionChange(index)}>
              {index + 1} {question.shortTitle}
            </button>
          ))}
        </div>
      </div>

      <div className="mock-pad-section-label"><Users size={14} />待评 / 已评考生</div>
      <div className="mock-pad-student-list">
        {students.map((student) => (
          <div
            key={student.id}
            className={`mock-pad-student ${student.id === activeStudentId ? "active" : ""}`}
            onClick={() => onStudentChange(student.id)}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") onStudentChange(student.id);
            }}
            role="button"
            tabIndex={0}
          >
            <div className="mock-pad-student-heading">
              <StudentProfilePopover name={student.name} trigger={() => <strong>{student.name}</strong>} />
              <span className={`status-${student.status.toLowerCase()}`}>
                {student.status === "COMPLETED" ? <CheckCircle2 size={13} /> : student.status === "WAITING" ? <Clock3 size={13} /> : <CircleAlert size={13} />}
                {STATUS_LABELS[student.status]}
              </span>
            </div>
            <div>学号 {student.studentNo} · 座位 {student.seat}</div>
            <p>{student.summary}</p>
          </div>
        ))}
      </div>
    </aside>
  );
}

export default CandidateQueue;
