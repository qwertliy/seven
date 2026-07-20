import { InputNumber, Slider } from "antd";
import type { AiGradingRules } from "@/api/aiGradingRules";
import RuleSection from "../RuleSection";
import RuleToggleRow from "../RuleToggleRow";

type ConfidenceTabProps = {
  value: AiGradingRules;
  disabled: boolean;
  onChange: (value: AiGradingRules) => void;
};

/** Render confidence bands and mandatory review trigger settings. */
function ConfidenceTab({ value, disabled, onChange }: ConfidenceTabProps) {
  const low = value.lowConfidenceThreshold;
  const high = value.autoAdoptThreshold;
  const updateTriggers = (changes: Partial<AiGradingRules["reviewTriggers"]>) => {
    onChange({ ...value, reviewTriggers: { ...value.reviewTriggers, ...changes } });
  };

  return (
    <div className="space-y-4">
      <RuleSection
        number={2}
        title="置信度阈值配置"
        description="按 AI 输出置信度分三档处理：高档可默认采纳，中档进入教师复核，低档自动强制转人工。"
      >
        <div className="max-w-3xl">
          <div className="flex h-10 overflow-hidden rounded-lg text-center text-xs font-semibold text-white sm:text-sm">
            <div className="flex items-center justify-center bg-red-500 px-2" style={{ width: `${low}%` }}>低 &lt; {low} · 自动转复核</div>
            <div className="flex items-center justify-center bg-amber-500 px-2" style={{ width: `${high - low}%` }}>中 {low}-{high}</div>
            <div className="flex items-center justify-center bg-green-600 px-2" style={{ width: `${100 - high}%` }}>高 ≥ {high}</div>
          </div>
          <div className="mt-6 grid gap-5">
            <div className="grid items-center gap-3 sm:grid-cols-[150px_1fr_110px]">
              <label className="font-medium text-slate-700">低置信度下限</label>
              <Slider min={40} max={70} value={low} disabled={disabled} onChange={(next) => onChange({ ...value, lowConfidenceThreshold: next })} />
              <div className="flex items-center gap-2">
                <InputNumber min={40} max={70} value={low} disabled={disabled} onChange={(next) => onChange({ ...value, lowConfidenceThreshold: Number(next ?? 60) })} />
                <span className="text-sm text-slate-500">%</span>
              </div>
            </div>
            <div className="grid items-center gap-3 sm:grid-cols-[150px_1fr_110px]">
              <label className="font-medium text-slate-700">默认采纳阈值</label>
              <Slider min={75} max={95} value={high} disabled={disabled} onChange={(next) => onChange({ ...value, autoAdoptThreshold: next })} />
              <div className="flex items-center gap-2">
                <InputNumber min={75} max={95} value={high} disabled={disabled} onChange={(next) => onChange({ ...value, autoAdoptThreshold: Number(next ?? 85) })} />
                <span className="text-sm text-slate-500">%</span>
              </div>
            </div>
          </div>
          <div className="mt-6 grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-red-100 bg-red-50 p-4"><strong className="text-red-600">低（&lt; {low}）</strong><p className="mt-2 text-sm leading-6 text-slate-500">自动转复核队列，AI 分仅作参考，教师重新评分。</p></div>
            <div className="rounded-lg border border-amber-100 bg-amber-50 p-4"><strong className="text-amber-700">中（{low} - {high}）</strong><p className="mt-2 text-sm leading-6 text-slate-500">标记中置信度，进入复核队列供教师核对。</p></div>
            <div className="rounded-lg border border-green-100 bg-green-50 p-4"><strong className="text-green-600">高（≥ {high}）</strong><p className="mt-2 text-sm leading-6 text-slate-500">标记可默认采纳，教师一键确认后计入。</p></div>
          </div>
        </div>
      </RuleSection>

      <RuleSection
        number={3}
        title="复核触发规则"
        description="满足任一条件即强制进入教师复核队列，无论 AI 置信度处于哪一档。"
      >
        <div className="grid gap-3">
          <RuleToggleRow checked title="低置信度触发" description={`AI 置信度低于 ${low}% 时强制转人工，与阈值配置联动且不可关闭。`} disabled />
          <RuleToggleRow checked={value.reviewTriggers.criticalScoreEnabled} title="临界通过分 ±X 触发" description="得分落在及格线上下临界带时强制复核。" disabled={disabled} value={value.reviewTriggers.criticalScoreBandwidth} valueSuffix="%" valueMin={0} valueMax={20} onCheckedChange={(checked) => updateTriggers({ criticalScoreEnabled: checked })} onValueChange={(next) => updateTriggers({ criticalScoreBandwidth: next })} />
          <RuleToggleRow checked={value.reviewTriggers.scoreDifferenceEnabled} title="AI 与规则分差 > X 触发" description="AI 初评分与规则基线分差超过阈值时强制复核。" disabled={disabled} value={value.reviewTriggers.scoreDifferenceThreshold} valueSuffix="分" valueMin={1} valueMax={100} onCheckedChange={(checked) => updateTriggers({ scoreDifferenceEnabled: checked })} onValueChange={(next) => updateTriggers({ scoreDifferenceThreshold: next })} />
          <RuleToggleRow checked={value.reviewTriggers.keyQuestionTypeEnabled} title="关键题型触发" description="口述、实操步骤、2D 面板等关键题型全部进入教师复核。" disabled={disabled} onCheckedChange={(checked) => updateTriggers({ keyQuestionTypeEnabled: checked })} />
          <RuleToggleRow checked={value.reviewTriggers.forbiddenPointEnabled} title="命中禁止性 / 阻断性评分点触发" description="命中选错灭火器、站位错误等风险评分点后强制复核。" disabled={disabled} onCheckedChange={(checked) => updateTriggers({ forbiddenPointEnabled: checked })} />
          <RuleToggleRow checked title="无知识库依据触发" description="知识库过滤后无依据时不虚构结论，标记 no_kb_ref 并强制转人工。" disabled />
        </div>
      </RuleSection>
    </div>
  );
}

export default ConfidenceTab;
