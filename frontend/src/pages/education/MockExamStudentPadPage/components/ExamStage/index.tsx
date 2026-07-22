import { useCallback, useEffect, useMemo, useState } from "react";
import { message } from "antd";
import { PAD_EXAM_QUESTIONS, PAD_TASK_CONFIGS } from "../../data";
import type { ExamAnswerPhase, PadAssignment } from "../../types";
import ExamAnswerPanel from "../ExamAnswerPanel";
import ExamQuestionSidebar from "../ExamQuestionSidebar";
import ExamQuestionStage from "../ExamQuestionStage";
import PadHeader from "../PadHeader";
import "./index.css";

type ExamStageProps = {
  assignment: PadAssignment;
  onExamComplete: () => void;
};

/** Render and coordinate the complete question-by-question PAD examination. */
function ExamStage({ assignment, onExamComplete }: ExamStageProps) {
  const [messageApi, messageContextHolder] = message.useMessage();
  const task = PAD_TASK_CONFIGS[assignment.taskType];
  const questions = useMemo(
    () => PAD_EXAM_QUESTIONS.slice(0, task.questionCount).map((question, index) => ({
      ...question,
      kind: index < task.requiredCount ? "required" as const : "random" as const,
    })),
    [task.questionCount, task.requiredCount],
  );
  const [currentIndex, setCurrentIndex] = useState(0);
  const [phase, setPhase] = useState<ExamAnswerPhase>("idle");
  const [questionElapsed, setQuestionElapsed] = useState(0);
  const [totalElapsed, setTotalElapsed] = useState(0);
  const [completedQuestionIds, setCompletedQuestionIds] = useState<Set<number>>(() => new Set());
  const currentQuestion = questions[currentIndex];

  useEffect(() => {
    const timer = window.setInterval(() => setTotalElapsed((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (phase !== "answering") return undefined;
    const timer = window.setInterval(() => setQuestionElapsed((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [phase]);

  const handlePhaseChange = useCallback((nextPhase: ExamAnswerPhase) => {
    setPhase(nextPhase);
  }, []);

  const selectQuestion = (index: number) => {
    const selectedQuestion = questions[index];
    if (index !== currentIndex && !completedQuestionIds.has(selectedQuestion.id)) {
      messageApi.info("请先完成当前题目，再进入下一题");
      return;
    }
    setCurrentIndex(index);
    setQuestionElapsed(0);
    setPhase(completedQuestionIds.has(selectedQuestion.id) ? "done" : "idle");
    window.speechSynthesis?.cancel();
  };

  const completeQuestion = () => {
    const nextCompletedIds = new Set(completedQuestionIds).add(currentQuestion.id);
    setCompletedQuestionIds(nextCompletedIds);

    if (currentIndex >= questions.length - 1) {
      messageApi.success("本场题目已全部完成，考试结果正在同步");
      onExamComplete();
      return;
    }

    setCurrentIndex((value) => value + 1);
    setQuestionElapsed(0);
    setPhase("idle");
  };

  return (
    <div className="student-pad-page student-pad-exam-page">
      {messageContextHolder}
      <PadHeader
        assignment={assignment}
        exam={{
          questionIndex: currentIndex,
          questionCount: questions.length,
          targetSeconds: currentQuestion.targetSeconds,
          totalSeconds: totalElapsed,
        }}
      />
      <main className="student-pad-exam-layout">
        <ExamQuestionSidebar
          assignment={assignment}
          questions={questions}
          currentIndex={currentIndex}
          completedQuestionIds={completedQuestionIds}
          onSelectQuestion={selectQuestion}
        />
        <ExamQuestionStage question={currentQuestion} phase={phase} />
        <ExamAnswerPanel
          question={currentQuestion}
          phase={phase}
          elapsedSeconds={questionElapsed}
          isLastQuestion={currentIndex === questions.length - 1}
          onPhaseChange={handlePhaseChange}
          onComplete={completeQuestion}
        />
      </main>
    </div>
  );
}

export default ExamStage;
