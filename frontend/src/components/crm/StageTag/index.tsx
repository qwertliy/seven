type StageTagProps = {
  label: string;
  tone?: "neutral" | "info" | "warning" | "success" | "danger";
};

const toneClassMap: Record<NonNullable<StageTagProps["tone"]>, string> = {
  neutral: "bg-slate-100 text-slate-600",
  info: "bg-blue-100 text-blue-600",
  warning: "bg-amber-100 text-amber-600",
  success: "bg-emerald-100 text-emerald-600",
  danger: "bg-rose-100 text-rose-600",
};

function StageTag({ label, tone = "info" }: StageTagProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ${toneClassMap[tone]}`}
    >
      {label}
    </span>
  );
}

export default StageTag;
