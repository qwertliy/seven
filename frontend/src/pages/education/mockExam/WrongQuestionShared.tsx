import type { ReactNode } from "react";
import { Tag } from "antd";
import StatusTag from "@/components/StatusTag";
import {
  type WrongQuestionMasteryStatus,
  type WrongQuestionSource,
  type WrongQuestionSourceStat,
  wrongQuestionSourceMeta,
} from "./wrongQuestionData";

type SourceTagProps = {
  source: WrongQuestionSource;
  count?: number;
};

type MetricCardProps = {
  value: ReactNode;
  label: string;
  description?: string;
  tone?: "default" | "danger" | "success";
};

/** Render one colored source tag with an optional count. */
export function SourceTag({ source, count }: SourceTagProps) {
  const meta = wrongQuestionSourceMeta[source];
  return (
    <span className={`wrong-source-tag ${meta.className}`}>
      {meta.shortLabel}
      {typeof count === "number" ? <b>{count}</b> : null}
    </span>
  );
}

/** Render a compact group of wrong-question source counts. */
export function SourceStatTags({ stats }: { stats: WrongQuestionSourceStat[] }) {
  return (
    <div className="wrong-source-tags">
      {stats.map((item) => (
        <SourceTag key={item.source} source={item.source} count={item.count} />
      ))}
    </div>
  );
}

/** Render the mastery status used in summary and detail tables. */
export function MasteryTag({ status }: { status: Exclude<WrongQuestionMasteryStatus, "ALL"> }) {
  if (status === "MASTERED") {
    return <StatusTag variant="success" label="已掌握" />;
  }
  return <StatusTag variant="danger" label="反复答错" />;
}

/** Render one screenshot-style metric card. */
export function MetricCard({ value, label, description, tone = "default" }: MetricCardProps) {
  return (
    <div className="wrong-metric-card">
      <strong className={tone}>{value}</strong>
      <span>{label}</span>
      {description ? <p>{description}</p> : null}
    </div>
  );
}

/** Render a small pill for repeated wrong-answer warnings. */
export function RepeatedWrongTag() {
  return <Tag color="red" className="wrong-status-pill">多人复错</Tag>;
}
