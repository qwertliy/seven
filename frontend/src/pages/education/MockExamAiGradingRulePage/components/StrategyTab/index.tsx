import { CheckCircle2, Info } from "lucide-react";
import { Switch, Tag, type TableColumnsType } from "antd";
import type { AiGradingRules, AiQuestionStrategy, AiQuestionType } from "@/api/aiGradingRules";
import DataTable from "@/components/DataTable";
import RuleSection from "../RuleSection";

type StrategyTabProps = {
  value: AiGradingRules;
  disabled: boolean;
  onChange: (strategies: AiQuestionStrategy[]) => void;
};

type StrategyRow = AiQuestionStrategy & {
  label: string;
  locked: boolean;
};

const QUESTION_LABELS: Record<AiQuestionType, string> = {
  ANSWER: "解答题（开放文本）",
  ORAL: "口述题（语音转写）",
  VIDEO: "视频题（操作录像）",
  HOTSPOT: "图片热点题（点选定位）",
  PANEL_2D: "2D 面板题（监控 / 维保场景）",
  PRACTICAL_STEP: "实操步骤题（虚拟灭火等）",
};

const LOCKED_TYPES = new Set<AiQuestionType>(["ANSWER", "ORAL", "PRACTICAL_STEP"]);

/** Render the question-type grading strategy table. */
function StrategyTab({ value, disabled, onChange }: StrategyTabProps) {
  const updateStrategy = (questionType: AiQuestionType, changes: Partial<AiQuestionStrategy>) => {
    onChange(
      value.questionStrategies.map((item) =>
        item.questionType === questionType ? { ...item, ...changes } : item,
      ),
    );
  };

  const rows: StrategyRow[] = value.questionStrategies.map((item) => ({
    ...item,
    label: QUESTION_LABELS[item.questionType],
    locked: LOCKED_TYPES.has(item.questionType),
  }));

  const columns: TableColumnsType<StrategyRow> = [
    { title: "题型", dataIndex: "label", width: 300 },
    {
      title: "评分方式",
      width: 210,
      render: () => <Tag color="gold">AI 初评 + 教师复核</Tag>,
    },
    {
      title: "置信度输出",
      width: 150,
      render: () => <span className="inline-flex items-center gap-1 text-slate-700"><CheckCircle2 size={16} className="text-green-600" />输出</span>,
    },
    {
      title: "必须复核",
      width: 130,
      render: (_, row) => (
        <Switch
          checked={row.mustReview}
          disabled={disabled || row.locked}
          onChange={(checked) => updateStrategy(row.questionType, { mustReview: checked })}
        />
      ),
    },
    {
      title: "高置信默认采纳",
      width: 170,
      render: (_, row) => (
        <Switch
          checked={row.autoAdoptHighConfidence}
          disabled={disabled}
          onChange={(checked) => updateStrategy(row.questionType, { autoAdoptHighConfidence: checked })}
        />
      ),
    },
  ];

  return (
    <RuleSection
      number={1}
      title="题型评分策略"
      description="客观题由系统自动判分并直接计入；解答 / 口述 / 视频 / 图片热点 / 2D 面板 / 实操步骤题由 AI 初评，输出分数、置信度和命中/缺失信息，并由教师复核后计入。"
    >
      <div className="overflow-hidden rounded-xl border border-slate-100">
        <DataTable<StrategyRow>
          rowKey="questionType"
          columns={columns}
          dataSource={rows}
          pagination={false}
          size="middle"
        />
      </div>
      <div className="mt-3 flex items-start gap-2 text-sm leading-6 text-slate-400">
        <Info size={16} className="mt-1 shrink-0" />
        灰色不可关闭的“必须复核”代表主观、口述、实操类合规硬约束；高置信默认采纳仍需教师一键确认。
      </div>
    </RuleSection>
  );
}

export default StrategyTab;
