import { ShieldCheck } from "lucide-react";
import type { AiGradingRules } from "@/api/aiGradingRules";
import RuleSection from "../RuleSection";
import RuleToggleRow from "../RuleToggleRow";

type BackflowTabProps = {
  value: AiGradingRules;
  disabled: boolean;
  onChange: (value: AiGradingRules) => void;
};

/** Render reviewed-sample collection and training controls. */
function BackflowTab({ value, disabled, onChange }: BackflowTabProps) {
  const update = (changes: Partial<AiGradingRules["sampleBackflow"]>) => {
    onChange({ ...value, sampleBackflow: { ...value.sampleBackflow, ...changes } });
  };

  return (
    <RuleSection
      number={5}
      title="样本回流"
      description="教师复核确认后可将优质作答标记为样本回流。模型训练涉及数据使用授权，默认关闭。"
    >
      <div className="grid max-w-4xl gap-3">
        <RuleToggleRow checked={value.sampleBackflow.enabled} title="开启样本回流标记" description="复核工作台展示“标记优质样本”，教师确认后可将样本入库。" disabled={disabled} onCheckedChange={(checked) => update({ enabled: checked, trainingEnabled: checked ? value.sampleBackflow.trainingEnabled : false })} />
        <RuleToggleRow checked={value.sampleBackflow.trainingEnabled} title="样本用于模型训练 / 微调" description="涉及数据使用授权与合规，默认关闭，启用前必须先开启样本回流。" disabled={disabled || !value.sampleBackflow.enabled} danger onCheckedChange={(checked) => update({ trainingEnabled: checked })} />
        <RuleToggleRow checked={value.sampleBackflow.highConfidenceAdoptedOnly} title="仅回流高置信且教师采纳样本" description={`仅当置信度达到 ${value.autoAdoptThreshold}% 且教师采纳 AI 评分时允许标记，保证样本质量。`} disabled={disabled} onCheckedChange={(checked) => update({ highConfidenceAdoptedOnly: checked })} />
        <div className="mt-2 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-700">
          <ShieldCheck size={18} className="mt-1 shrink-0" />
          样本回流仅在教师复核确认后触发；学员端成绩接口不暴露 AI 置信度、风险标记等中间态。
        </div>
      </div>
    </RuleSection>
  );
}

export default BackflowTab;
