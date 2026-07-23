type MockExamStat = {
  value: string;
  label: string;
  description: string;
  descriptionClassName?: string;
};

type MockExamStatsGridProps = {
  stats: MockExamStat[];
};

/** Render the compact metric cards used by mock exam pages. */
function MockExamStatsGrid({ stats }: MockExamStatsGridProps) {
  return (
    <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
      {stats.map((item) => (
        <div
          key={item.label}
          className="rounded-lg border border-slate-100 bg-white px-6 py-5 shadow-[0_1px_8px_rgba(15,23,42,0.06)]"
        >
          <div className="text-3xl font-semibold leading-none text-slate-950">
            {item.value}
          </div>
          <div className="mt-4 text-base text-slate-700">{item.label}</div>
          <div className={`mt-2 text-sm ${item.descriptionClassName ?? "text-slate-700"}`}>
            {item.description}
          </div>
        </div>
      ))}
    </div>
  );
}

export default MockExamStatsGrid;
