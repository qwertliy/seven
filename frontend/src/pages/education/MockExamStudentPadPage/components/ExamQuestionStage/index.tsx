import {
  Bell,
  Bot,
  Cpu,
  Eye,
  Info,
  MapPin,
  Mic2,
  Volume2,
} from "lucide-react";
import type { ExamAnswerPhase, PadExamQuestion } from "../../types";
import "./index.css";

type ExamQuestionStageProps = {
  question: PadExamQuestion;
  phase: ExamAnswerPhase;
};

const ANSWER_STEPS = [
  { label: "AI 读题", icon: Volume2 },
  { label: "理解题意", icon: Eye },
  { label: "提示音", icon: Bell },
  { label: "语音作答", icon: Mic2 },
  { label: "系统判定", icon: Cpu },
];

const PHASE_INDEX: Record<ExamAnswerPhase, number> = {
  idle: 0,
  reading: 0,
  understood: 1,
  prompt: 2,
  answering: 3,
  judging: 4,
  done: 4,
};

/** Render the current question instructions and interactive equipment scene. */
function ExamQuestionStage({ question, phase }: ExamQuestionStageProps) {
  const activeStep = PHASE_INDEX[phase];

  return (
    <section className="student-pad-exam-panel student-pad-question-stage">
      <div className="student-pad-question-titlebar">
        <div>
          <span>Q{question.id} · {question.kind === "required" ? "必答题" : "随机抽题"} · {question.category}</span>
          <h2>{question.title}</h2>
        </div>
        <div>
          <span className={question.kind === "required" ? "is-required" : "is-random"}>
            {question.kind === "required" ? "必答题 · 必须通过" : "随机抽题"}
          </span>
          <span className="is-target">目标 {question.targetSeconds} 秒</span>
        </div>
      </div>

      <div className="student-pad-answer-steps">
        {ANSWER_STEPS.map(({ label, icon: Icon }, index) => (
          <div className={`${index === activeStep ? "is-active" : ""} ${index < activeStep ? "is-done" : ""}`} key={label}>
            <Icon size={17} />
            <span>{label}</span>
          </div>
        ))}
      </div>

      <div className="student-pad-question-stage-body">
        <section className="student-pad-question-prompt">
          <span><Bot size={14} /> AI 将朗读以下题目和选项</span>
          <h3>{question.description}</h3>
          <div className="student-pad-question-options">
            {question.options.map((option, index) => (
              <div key={option}><b>{String.fromCharCode(65 + index)}</b><span>{option}</span></div>
            ))}
          </div>
        </section>

        <div className="student-pad-scene" aria-label="报警控制器与联动设备示意场景">
          <div className="student-pad-scene-grid" />
          <div className="student-pad-control-panel">
            <div className="student-pad-control-screen">FIRE CONTROL<br />现场设备状态<br />等待学员操作</div>
            <div className="student-pad-control-keys">
              {Array.from({ length: 6 }, (_, index) => <span key={index} />)}
            </div>
          </div>
          <div className="student-pad-pipe-horizontal" />
          <div className="student-pad-pipe-vertical" />
          <div className="student-pad-valve" />
          <div className="student-pad-scene-caption">
            <MapPin size={13} /> 当前考点：{question.title}。面向现场设备完成操作，并在提示音后口述。
          </div>
        </div>
        <p className="student-pad-stage-note"><Info size={13} /> 读题阶段可重复播放；只有确认理解并听到“滴”声后，系统才开始记录本题回答和用时。</p>
      </div>
    </section>
  );
}

export default ExamQuestionStage;
