type StageItem = {
  code: string;
  label: string;
};

type StageProgressProps = {
  items: StageItem[];
  currentCode: string;
  selectedCode?: string;
  onSelect?: (code: string) => void;
};

function StageProgress({
  items,
  currentCode,
  selectedCode,
  onSelect,
}: StageProgressProps) {
  const currentIndex = items.findIndex((item) => item.code === currentCode);

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-slate-50 p-4">
      {items.map((item, index) => {
        const isDone = currentIndex > index;
        const isCurrent = item.code === currentCode;
        const isSelected = selectedCode === item.code;
        const baseClassName = isCurrent
          ? "border-blue-500 bg-blue-600 text-white"
          : isDone
            ? "border-emerald-200 bg-emerald-50 text-emerald-700"
            : "border-slate-200 bg-white text-slate-500";

        return (
          <div key={item.code} className="flex items-center gap-3">
            <button
              type="button"
              className={`flex min-w-[108px] flex-col rounded-2xl border px-4 py-3 text-left transition hover:border-blue-300 hover:text-blue-600 ${baseClassName} ${isSelected ? "ring-2 ring-blue-200" : ""}`}
              onClick={() => onSelect?.(item.code)}
            >
              <span className="text-xs opacity-80">
                {isDone ? "已完成" : isCurrent ? "当前阶段" : "待推进"}
              </span>
              <span className="mt-1 text-sm font-semibold">{item.label}</span>
            </button>
            {index < items.length - 1 ? (
              <span className={`h-px w-6 ${currentIndex > index ? "bg-emerald-300" : "bg-slate-200"}`} />
            ) : null}
          </div>
        );
      })}
    </div>
  );
}

export default StageProgress;
