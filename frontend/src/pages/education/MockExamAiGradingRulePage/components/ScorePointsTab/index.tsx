import { InputNumber, Switch, Tag, type TableColumnsType } from "antd";
import type { AiGradingRules } from "@/api/aiGradingRules";
import DataTable from "@/components/DataTable";
import RuleSection from "../RuleSection";

type ScorePointsTabProps = {
  value: AiGradingRules;
  disabled: boolean;
  onChange: (value: AiGradingRules) => void;
};

type WeightKey = keyof AiGradingRules["scorePointWeights"];
type WeightRow = { key: WeightKey; type: string; description: string; rule: string };
type EffectKey = keyof AiGradingRules["forbiddenEffects"];
type EffectRow = { key: EffectKey; label: string; color: string; description: string; scene: string; danger?: boolean };

const WEIGHT_ROWS: WeightRow[] = [
  { key: "identify", type: "identify（指认）", description: "指认器材 / 部件 / 图标", rule: "关键词 keyword" },
  { key: "oral", type: "oral（口述）", description: "口述流程 / 判断依据", rule: "关键词 keyword" },
  { key: "operate", type: "operate（操作）", description: "动作步骤（站位 / 握持等）", rule: "步骤 step" },
  { key: "timing", type: "timing（时限）", description: "扫射时长 / 灭火用时等", rule: "时长 duration（阈值）" },
];

const EFFECT_ROWS: EffectRow[] = [
  { key: "zeroQuestion", label: "zero_question 清本题", color: "red", description: "本题 0 分，不影响同考试其他大项", scene: "选错灭火器、超时未灭火、灭火器横放倒立" },
  { key: "blockUntilCorrected", label: "block_until_corrected 阻断至纠正", color: "orange", description: "阻断后续依赖步骤直至纠正，不直接清分", scene: "未侧身站位、手握金属管位置错误" },
  { key: "zeroExam", label: "zero_exam 清整场", color: "default", description: "整场考试作废，影响范围大，需谨慎启用", scene: "仅在业务明确确认后使用", danger: true },
];

/** Render score-point weights and forbidden-error effects. */
function ScorePointsTab({ value, disabled, onChange }: ScorePointsTabProps) {
  const weightColumns: TableColumnsType<WeightRow> = [
    { title: "评分点类型", dataIndex: "type", width: 200 },
    { title: "说明", dataIndex: "description", width: 260 },
    {
      title: "默认权重（分）",
      width: 160,
      render: (_, row) => <InputNumber min={0} max={100} value={value.scorePointWeights[row.key]} disabled={disabled} onChange={(next) => onChange({ ...value, scorePointWeights: { ...value.scorePointWeights, [row.key]: Number(next ?? 0) } })} />,
    },
    { title: "命中规则", dataIndex: "rule", width: 220 },
  ];
  const effectColumns: TableColumnsType<EffectRow> = [
    { title: "效果", width: 260, render: (_, row) => <Tag color={row.color}>{row.label}</Tag> },
    { title: "含义", dataIndex: "description", width: 330 },
    { title: "典型场景", dataIndex: "scene", width: 360 },
    {
      title: "默认启用",
      width: 130,
      render: (_, row) => <Switch checked={value.forbiddenEffects[row.key]} disabled={disabled} className={row.danger ? "[&.ant-switch-checked]:!bg-red-500" : ""} onChange={(checked) => onChange({ ...value, forbiddenEffects: { ...value.forbiddenEffects, [row.key]: checked } })} />,
    },
  ];

  return (
    <RuleSection
      number={4}
      title="评分点默认权重与禁止性错误效果"
      description="评分点供老师 PAD 与 AI 初评共同使用。配置各类评分点默认权重，以及禁止性或阻断性错误命中后的默认效果。"
    >
      <h3 className="mb-3 font-medium text-slate-700">评分点类型默认权重</h3>
      <div className="overflow-hidden rounded-xl border border-slate-100"><DataTable<WeightRow> rowKey="key" columns={weightColumns} dataSource={WEIGHT_ROWS} pagination={false} /></div>
      <h3 className="mb-3 mt-6 font-medium text-slate-700">禁止性 / 阻断性错误默认效果</h3>
      <div className="overflow-hidden rounded-xl border border-slate-100"><DataTable<EffectRow> rowKey="key" columns={effectColumns} dataSource={EFFECT_ROWS} pagination={false} rowClassName={(row) => row.danger ? "bg-amber-50/40" : ""} /></div>
      <p className="mt-3 text-sm leading-6 text-slate-400">“清整场”默认关闭；如业务确需选错即整场作废，应经过明确审批后再开启。</p>
    </RuleSection>
  );
}

export default ScorePointsTab;
