import { Tag } from "antd";
import { LINE_LABELS, RISK_LABELS } from "../../constants";

/** 展示内部编码列表。 */
export function CodeChips({ values, emptyText = "无绑定动作" }: { values: string[]; emptyText?: string }) {
  if (values.length === 0) return <span className="text-xs text-slate-400">{emptyText}</span>;
  return (
    <div className="flex max-w-[340px] flex-wrap gap-1">
      {values.map((value) => (
        <code key={value} className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] text-slate-600">
          {value}
        </code>
      ))}
    </div>
  );
}

/** 展示适用线路。 */
export function LineTag({ value }: { value: string }) {
  const color = value === "TOC" ? "purple" : value === "TOB" ? "blue" : "default";
  return <Tag color={color}>{LINE_LABELS[value] ?? value}</Tag>;
}

/** 展示风险等级。 */
export function RiskTag({ value }: { value: string }) {
  const color = value === "LOW" ? "green" : value === "MEDIUM" ? "gold" : "red";
  return <Tag color={color}>{RISK_LABELS[value] ?? value}</Tag>;
}

/** 展示启用状态。 */
export function EnabledTag({ value }: { value: boolean }) {
  return <Tag color={value ? "green" : "default"}>{value ? "已启用" : "已停用"}</Tag>;
}
