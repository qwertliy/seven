import type { ReactNode } from "react";

type RuleSectionProps = {
  number: number;
  title: string;
  description: string;
  children: ReactNode;
};

/** Render a numbered configuration block shared by the AI grading rule tabs. */
function RuleSection({ number, title, description, children }: RuleSectionProps) {
  return (
    <section className="rounded-xl border border-slate-100 bg-white p-4 shadow-sm sm:p-6">
      <div className="flex items-center gap-3">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-500 text-sm font-semibold text-white">
          {number}
        </span>
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
      </div>
      <p className="mt-2 text-sm leading-6 text-slate-400 sm:ml-10">{description}</p>
      <div className="mt-4 sm:ml-10">{children}</div>
    </section>
  );
}

export default RuleSection;
