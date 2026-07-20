import { Button, Input, InputNumber } from "antd";
import { Bot, Check, ClipboardCheck, RefreshCw, RotateCcw, Save, Trash2, TriangleAlert, Volume2 } from "lucide-react";
import PermissionControl from "@/components/auth/PermissionControl";
import type { MockExamChecklistItem, MockExamRiskItem } from "@/api/mockExam";

type ChecklistResult = "HIT" | "MISS" | "ERROR";
type RiskResult = "SAFE" | "ERROR";

type ScoringPanelProps = {
  requirement: string;
  checklist: MockExamChecklistItem[];
  risks: MockExamRiskItem[];
  transcript: string;
  aiReview: string;
  checklistResults: Record<string, ChecklistResult>;
  riskResults: Record<string, RiskResult>;
  teacherScore: number;
  teacherComment: string;
  saving: boolean;
  onChecklistChange: (id: string, result: ChecklistResult) => void;
  onRiskChange: (id: string, result: RiskResult) => void;
  onTeacherScoreChange: (score: number) => void;
  onTeacherCommentChange: (comment: string) => void;
  onRetranscribe: () => void;
  onReset: () => void;
  onDiscard: () => void;
  onSave: () => void;
};

/** Render the scoring checklist, AI review and teacher confirmation controls. */
function ScoringPanel(props: ScoringPanelProps) {
  const { TextArea } = Input;
  return (
    <aside className="mock-pad-card mock-pad-scoring">
      <div className="mock-pad-card-title"><span><ClipboardCheck size={17} />现场评分</span><b className="waiting">待教师确认</b></div>
      <div className="mock-pad-scoring-scroll">
        <section className="mock-pad-requirement"><strong>本题要求（设问 ①）</strong><p>{props.requirement}</p></section>
        <div className="mock-pad-section-label">评分点清单（8 分 · 逐点判定）</div>
        {props.checklist.map((item) => (
          <section className="mock-pad-score-item" key={item.id}>
            <div className="mock-pad-score-title"><strong>{item.title}</strong><b>{item.score} 分</b></div>
            <div className="mock-pad-score-meta">{item.tags.map((tag) => <span key={tag}>{tag}</span>)}<em>{item.hint}</em></div>
            <p>依据：{item.evidence}</p>
            <div className="mock-pad-triple-actions">
              {(["HIT", "MISS", "ERROR"] as const).map((value) => (
                <button key={value} type="button" className={props.checklistResults[item.id] === value ? `active ${value.toLowerCase()}` : ""} onClick={() => props.onChecklistChange(item.id, value)}>
                  {value === "HIT" ? <Check size={15} /> : value === "MISS" ? "×" : <TriangleAlert size={14} />}{value === "HIT" ? "命中" : value === "MISS" ? "遗漏" : "错误"}
                </button>
              ))}
            </div>
          </section>
        ))}

        {props.risks.map((item) => (
          <section className="mock-pad-risk-item" key={item.id}>
            <div className="mock-pad-score-title"><strong>{item.title}</strong><b>{item.level}</b></div>
            <div className="mock-pad-risk-effect">效果：{item.effect}</div><p>判定：{item.judgement}</p>
            <div className="mock-pad-double-actions">
              <button type="button" className={props.riskResults[item.id] === "SAFE" ? "active safe" : ""} onClick={() => props.onRiskChange(item.id, "SAFE")}><Check size={15} />无此错误</button>
              <button type="button" className={props.riskResults[item.id] === "ERROR" ? "active error" : ""} onClick={() => props.onRiskChange(item.id, "ERROR")}><TriangleAlert size={14} />命中错误</button>
            </div>
          </section>
        ))}

        <div className="mock-pad-section-label"><Volume2 size={14} />AI 语音转写</div>
        <section className="mock-pad-ai-box">
          <div><strong><Bot size={14} />转写（命中绿 / 缺失红）</strong><Button size="small" icon={<RefreshCw size={13} />} onClick={props.onRetranscribe}>重新转写</Button></div>
          <p>{props.transcript}</p>
        </section>
        <div className="mock-pad-section-label"><Bot size={14} />AI 初评</div>
        <section className="mock-pad-ai-review">{props.aiReview}</section>
        <div className="mock-pad-section-label">教师评语</div>
        <TextArea value={props.teacherComment} maxLength={500} autoSize={{ minRows: 3, maxRows: 5 }} onChange={(event) => props.onTeacherCommentChange(event.target.value)} />
      </div>

      <div className="mock-pad-score-summary"><div><strong>6</strong><span>AI 建议分 / 8</span></div><div><InputNumber min={0} max={8} value={props.teacherScore} onChange={(value) => props.onTeacherScoreChange(value ?? 0)} /><span>教师确认分</span></div></div>
      <div className="mock-pad-bottom-actions"><Button icon={<RotateCcw size={14} />} onClick={props.onReset}>重录</Button><Button danger icon={<Trash2 size={14} />} onClick={props.onDiscard}>整题作废</Button></div>
      <PermissionControl permission="education:mock-exam-pad:score">
        <Button type="primary" block size="large" loading={props.saving} icon={<Save size={16} />} onClick={props.onSave}>保存并下一题</Button>
      </PermissionControl>
    </aside>
  );
}

export default ScoringPanel;

