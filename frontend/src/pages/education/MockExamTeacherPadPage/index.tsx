import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Skeleton, message } from "antd";
import { ArrowLeft, CheckCircle2, Clock3, Save, Wifi } from "lucide-react";
import { fetchMockExamPadWorkbench, saveMockExamPadScore, type MockExamPadWorkbench } from "@/api/mockExam";
import { formatTime } from "@/utils/date";
import CandidateQueue from "./components/CandidateQueue";
import SceneBoard from "./components/SceneBoard";
import ScoringPanel from "./components/ScoringPanel";
import "./index.css";

type ChecklistResult = "HIT" | "MISS" | "ERROR";
type RiskResult = "SAFE" | "ERROR";

const DEFAULT_CHECKLIST_RESULTS: Record<string, ChecklistResult> = {
  alarm: "HIT",
  verify: "HIT",
  silence: "HIT",
  valve: "HIT",
  pressure: "MISS",
  reset: "MISS",
};

/** Format a countdown duration as mm:ss. */
function formatCountdown(totalSeconds: number) {
  const minutes = Math.floor(totalSeconds / 60).toString().padStart(2, "0");
  const seconds = (totalSeconds % 60).toString().padStart(2, "0");
  return `${minutes}:${seconds}`;
}

/** Render the teacher PAD mock-exam scoring workbench. */
function MockExamTeacherPadPage() {
  const [workbench, setWorkbench] = useState<MockExamPadWorkbench>();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activeStudentId, setActiveStudentId] = useState(1);
  const [questionIndex, setQuestionIndex] = useState(2);
  const [remainingSeconds, setRemainingSeconds] = useState(0);
  const [selectedHotspots, setSelectedHotspots] = useState([1, 4]);
  const [checklistResults, setChecklistResults] = useState<Record<string, ChecklistResult>>(DEFAULT_CHECKLIST_RESULTS);
  const [riskResults, setRiskResults] = useState<Record<string, RiskResult>>({});
  const [teacherScore, setTeacherScore] = useState(6);
  const [teacherComment, setTeacherComment] = useState("");

  useEffect(() => {
    fetchMockExamPadWorkbench()
      .then((data) => {
        setWorkbench(data);
        setRemainingSeconds(data.task.remainingSeconds);
        setTeacherComment(data.defaultTeacherComment);
        setRiskResults(Object.fromEntries(data.risks.map((item) => [item.id, "SAFE"])));
      })
      .catch((error) => message.error(error instanceof Error ? error.message : "模考工作台加载失败"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!workbench) return undefined;
    const timer = window.setInterval(() => setRemainingSeconds((value) => Math.max(0, value - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [workbench]);

  const activeStudent = useMemo(
    () => workbench?.students.find((student) => student.id === activeStudentId),
    [activeStudentId, workbench],
  );

  const resetScoring = () => {
    setSelectedHotspots([1, 4]);
    setChecklistResults(DEFAULT_CHECKLIST_RESULTS);
    setRiskResults(Object.fromEntries((workbench?.risks ?? []).map((item) => [item.id, "SAFE"])));
    setTeacherScore(6);
    setTeacherComment(workbench?.defaultTeacherComment ?? "");
  };

  const handleSave = async () => {
    if (!workbench || !teacherComment.trim()) {
      message.warning("请填写教师评语");
      return;
    }
    setSaving(true);
    try {
      await saveMockExamPadScore({ studentId: activeStudentId, questionIndex, teacherScore, teacherComment: teacherComment.trim(), checklistResults, riskResults });
      message.success(`已保存 ${activeStudent?.name ?? "考生"} 的评分，进入下一题`);
      setQuestionIndex((value) => Math.min(workbench.questions.length - 1, value + 1));
    } catch (error) {
      message.error(error instanceof Error ? error.message : "评分保存失败");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="mock-pad-loading"><Skeleton active paragraph={{ rows: 12 }} /></div>;
  if (!workbench) return <Empty description="模考工作台暂不可用" />;

  return (
    <div className="mock-pad-page">
      <header className="mock-pad-header">
        <div className="mock-pad-brand"><span><Save size={21} /></span><div><h1>老师 / PAD 智能模考</h1><p>消防设施操作员（中级-监控方向）· 现场实操评分工作台</p></div></div>
        <div className="mock-pad-header-actions"><strong><Clock3 size={22} />{formatCountdown(remainingSeconds)}</strong><span><Wifi size={16} />已同步</span><Button icon={<ArrowLeft size={16} />}>返回任务</Button><Button type="primary" icon={<CheckCircle2 size={16} />} onClick={handleSave}>保存本题</Button></div>
        <div className="mock-pad-meta">
          <span>模考任务：<b>{workbench.task.taskName}</b></span><span>班级：<b>{workbench.task.className}</b></span><span>题卡编号：<b>{workbench.task.questionCode}</b></span><span>主考老师：<b>{workbench.task.teacherName}</b></span><span className="synced"><Wifi size={13} />已同步 · {formatTime(workbench.task.syncedAt)} · 本地 0 待传</span>
        </div>
      </header>

      <div className="mock-pad-workspace">
        <CandidateQueue students={workbench.students} questions={workbench.questions} activeStudentId={activeStudentId} questionIndex={questionIndex} onStudentChange={setActiveStudentId} onQuestionChange={setQuestionIndex} />
        <SceneBoard question={workbench.questions[questionIndex]} selectedHotspots={selectedHotspots} onToggleHotspot={(hotspot) => setSelectedHotspots((items) => items.includes(hotspot) ? items.filter((item) => item !== hotspot) : [...items, hotspot])} />
        <ScoringPanel requirement={workbench.requirement} checklist={workbench.checklist} risks={workbench.risks} transcript={workbench.transcript} aiReview={workbench.aiReview} checklistResults={checklistResults} riskResults={riskResults} teacherScore={teacherScore} teacherComment={teacherComment} saving={saving} onChecklistChange={(id, result) => setChecklistResults((items) => ({ ...items, [id]: result }))} onRiskChange={(id, result) => setRiskResults((items) => ({ ...items, [id]: result }))} onTeacherScoreChange={setTeacherScore} onTeacherCommentChange={setTeacherComment} onRetranscribe={() => message.success("转写结果已刷新")} onReset={() => { resetScoring(); message.success("已重置本题评分"); }} onDiscard={() => { setTeacherScore(0); message.warning("本题已标记作废，保存后生效"); }} onSave={handleSave} />
      </div>
    </div>
  );
}

export default MockExamTeacherPadPage;
