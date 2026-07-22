import { useEffect } from "react";
import { Button } from "antd";
import {
  BellRing,
  Bot,
  CheckCircle2,
  LoaderCircle,
  Mic2,
  Volume2,
} from "lucide-react";
import type { ExamAnswerPhase, PadExamQuestion } from "../../types";
import "./index.css";

type ExamAnswerPanelProps = {
  question: PadExamQuestion;
  phase: ExamAnswerPhase;
  elapsedSeconds: number;
  isLastQuestion: boolean;
  onPhaseChange: (phase: ExamAnswerPhase) => void;
  onComplete: () => void;
};

function formatDuration(totalSeconds: number) {
  return `${String(Math.floor(totalSeconds / 60)).padStart(2, "0")}:${String(totalSeconds % 60).padStart(2, "0")}`;
}

/** Render the guided AI reading, prompt, voice answer, and judging controls. */
function ExamAnswerPanel({
  question,
  phase,
  elapsedSeconds,
  isLastQuestion,
  onPhaseChange,
  onComplete,
}: ExamAnswerPanelProps) {
  useEffect(() => {
    if (phase !== "reading") return undefined;

    let finished = false;
    const completeReading = () => {
      if (!finished) {
        finished = true;
        onPhaseChange("understood");
      }
    };
    const fallbackTimer = window.setTimeout(completeReading, 4500);

    if ("speechSynthesis" in window) {
      const utterance = new SpeechSynthesisUtterance(
        `${question.description}。选项：${question.options.join("；")}`,
      );
      utterance.lang = "zh-CN";
      utterance.rate = 0.92;
      utterance.onend = completeReading;
      utterance.onerror = completeReading;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
    }

    return () => {
      finished = true;
      window.clearTimeout(fallbackTimer);
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, [onPhaseChange, phase, question]);

  useEffect(() => {
    if (phase !== "prompt") return undefined;
    try {
      const AudioContextClass = window.AudioContext ?? (window as typeof window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioContextClass) {
        const audioContext = new AudioContextClass();
        const oscillator = audioContext.createOscillator();
        const gain = audioContext.createGain();
        oscillator.frequency.value = 880;
        gain.gain.value = 0.08;
        oscillator.connect(gain);
        gain.connect(audioContext.destination);
        oscillator.start();
        oscillator.stop(audioContext.currentTime + 0.16);
      }
    } catch {
      // The visual prompt remains available when a browser blocks programmatic audio.
    }
    const timer = window.setTimeout(() => onPhaseChange("answering"), 800);
    return () => window.clearTimeout(timer);
  }, [onPhaseChange, phase]);

  useEffect(() => {
    if (phase !== "judging") return undefined;
    const timer = window.setTimeout(() => onPhaseChange("done"), 1200);
    return () => window.clearTimeout(timer);
  }, [onPhaseChange, phase]);

  const remainingProgress = Math.max(0, 100 - (elapsedSeconds / question.targetSeconds) * 100);
  const statusText = phase === "idle" || phase === "reading" || phase === "understood" || phase === "prompt"
    ? "尚未开始"
    : phase === "done"
      ? "判定完成"
      : "计时中";

  const startNextStep = () => {
    if (phase === "idle") onPhaseChange("reading");
    if (phase === "understood") onPhaseChange("prompt");
    if (phase === "answering") onPhaseChange("judging");
    if (phase === "done") onComplete();
  };

  const buttonContent = {
    idle: { icon: <Volume2 size={17} />, text: "开始 AI 读题" },
    reading: { icon: <LoaderCircle className="student-pad-spin" size={17} />, text: "AI 正在读题" },
    understood: { icon: <BellRing size={17} />, text: "已理解，播放提示音" },
    prompt: { icon: <BellRing size={17} />, text: "提示音播放中" },
    answering: { icon: <Mic2 size={17} />, text: "完成语音作答" },
    judging: { icon: <LoaderCircle className="student-pad-spin" size={17} />, text: "系统判定中" },
    done: { icon: <CheckCircle2 size={17} />, text: isLastQuestion ? "完成本场考试" : "进入下一题" },
  }[phase];

  return (
    <aside className="student-pad-exam-panel student-pad-answer-panel">
      <div className="student-pad-exam-panel-head">
        <strong>本题作答</strong>
        <span>{phase === "done" ? "系统已判定" : "等待 AI 读题"}</span>
      </div>
      <div className="student-pad-answer-panel-body">
        <div className={`student-pad-answer-state is-${phase}`}>
          <span className="student-pad-answer-state-icon">
            {phase === "answering" ? <Mic2 size={34} /> : phase === "done" ? <CheckCircle2 size={34} /> : <Volume2 size={34} />}
          </span>
          <h3>
            {phase === "idle" ? "先听 AI 完整读题" :
              phase === "reading" ? "AI 正在朗读题目" :
                phase === "understood" ? "请确认已理解题意" :
                  phase === "prompt" ? "请等待提示音" :
                    phase === "answering" ? "请面向设备完成作答" :
                      phase === "judging" ? "正在生成本题判定" : "本题判定已完成"}
          </h3>
          <p>
            {phase === "answering"
              ? "系统正在记录操作、语音与本题用时，完成后提交判定。"
              : phase === "done"
                ? "操作证据和语音记录已写入本场考试，可继续下一题。"
                : "系统会朗读题目和全部选项，读完后再确认是否理解。"}
          </p>
          <div className="student-pad-question-timer">
            <div><span>本题倒计时</span><b>{formatDuration(Math.max(0, question.targetSeconds - elapsedSeconds))}</b></div>
            <div className="student-pad-question-timer-track"><span style={{ width: `${remainingProgress}%` }} /></div>
            <small>提示音且设备就绪后开始；到时记录超时，不自动截断回答。</small>
          </div>
        </div>

        <div className="student-pad-answer-metrics">
          <div><span>本题目标用时</span><b>{question.targetSeconds} 秒</b></div>
          <div><span>当前计时</span><b>{statusText}</b></div>
        </div>

        <div className={`student-pad-recognition-box ${phase === "done" ? "is-complete" : ""}`}>
          <Bot size={14} />
          <div><strong>语音识别结果</strong><span>{phase === "done" ? "已完成语音转写并保存本题证据。" : "提示音后开始回答；识别完成前不展示标准答案。"}</span></div>
        </div>

        <Button
          block
          className="student-pad-answer-action"
          disabled={phase === "reading" || phase === "prompt" || phase === "judging"}
          icon={buttonContent.icon}
          size="large"
          type="primary"
          onClick={startNextStep}
        >
          {buttonContent.text}
        </Button>

        <div className="student-pad-answer-sync">
          <CheckCircle2 size={13} /> 每题判定后实时写入后台和老师 Pad；整场结束后同步成绩、逐题证据与知识点到学员小程序。
        </div>
      </div>
    </aside>
  );
}

export default ExamAnswerPanel;
