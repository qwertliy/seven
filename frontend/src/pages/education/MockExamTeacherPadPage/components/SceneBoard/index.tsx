import { MousePointer2 } from "lucide-react";
import type { MockExamQuestion } from "@/api/mockExam";

type SceneBoardProps = {
  question: MockExamQuestion;
  selectedHotspots: number[];
  onToggleHotspot: (hotspot: number) => void;
};

const CONTROL_BUTTONS = ["消音", "复位", "查询", "手动", "自动", "确认"];

/** Render the interactive 2D fire-control scene used for teacher confirmation. */
function SceneBoard({ question, selectedHotspots, onToggleHotspot }: SceneBoardProps) {
  return (
    <section className="mock-pad-card mock-pad-scene-card">
      <div className="mock-pad-scene-heading">
        <div>
          <h2>{question.sceneTitle}</h2>
          <p>{question.description}</p>
        </div>
        <div className="mock-pad-scene-tags"><span>图片热点</span><span>口述</span><span>共 8 分</span></div>
      </div>

      <div className="mock-pad-scene">
        <div className="mock-pad-grid-lines" />
        <div className="mock-pad-controller">
          <div className="mock-pad-screen">
            <span>FIRE ALARM</span>
            <span>2区03号 探测器报警</span>
            <span>主机：自动 · 联动待确认</span>
          </div>
          <div className="mock-pad-lamps"><i /><i /><i /></div>
          <div className="mock-pad-control-buttons">
            {CONTROL_BUTTONS.map((label) => <span key={label}>{label}</span>)}
          </div>
          <div className="mock-pad-bottom-controls"><span>3</span><span>2</span></div>
        </div>
        <div className="mock-pad-pipe pipe-left" />
        <div className="mock-pad-pipe pipe-right" />
        <div className="mock-pad-pipe pipe-cross" />
        <div className="mock-pad-valve">＊</div>
        {[1, 4, 5].map((hotspot) => (
          <button
            key={hotspot}
            type="button"
            className={`mock-pad-hotspot hotspot-${hotspot} ${selectedHotspots.includes(hotspot) ? "selected" : ""}`}
            onClick={() => onToggleHotspot(hotspot)}
            aria-label={`切换热点 ${hotspot}`}
          >{hotspot}</button>
        ))}
      </div>

      <div className="mock-pad-source">
        <strong>题卡来源：</strong>消操中级监控 › 系统大类 自动喷水灭火系统 › 大项 1. 判断自动喷水灭火系统工作状态 › 设问 ①末端试水与报警阀组识别及复位
      </div>
      <div className="mock-pad-scene-footer">
        <span><i className="hit" />命中</span><span><i className="miss" />遗漏</span><span><i className="idle" />未测</span>
        <em><MousePointer2 size={14} />点击热点可切换命中状态</em>
      </div>
      <div className="mock-pad-metrics">
        <div><span>热点命中</span><strong>{selectedHotspots.length}/5</strong></div>
        <div><span>步骤命中</span><strong>4/6</strong></div>
        <div><span>口述时长</span><strong>01:12</strong></div>
        <div><span>AI 置信度</span><strong className="warning">64%</strong></div>
        <div><span>建议得分</span><strong>6/8</strong></div>
      </div>
    </section>
  );
}

export default SceneBoard;
