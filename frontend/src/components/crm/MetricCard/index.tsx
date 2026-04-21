type MetricCardProps = {
  value: string;
  label: string;
  accent?: string;
  className?: string;
  valueClassName?: string;
  labelClassName?: string;
};

function MetricCard({
  value,
  label,
  accent = "text-slate-900",
  className = "",
  valueClassName = "",
  labelClassName = "",
}: MetricCardProps) {
  return (
    <div className={`rounded-xl bg-white px-5 py-4 shadow-[0_1px_3px_rgba(0,0,0,0.05)] ${className}`}>
      <div className={`text-2xl font-semibold ${accent} ${valueClassName}`}>{value}</div>
      <div className={`mt-2 text-sm text-slate-500 ${labelClassName}`}>{label}</div>
    </div>
  );
}

export default MetricCard;
