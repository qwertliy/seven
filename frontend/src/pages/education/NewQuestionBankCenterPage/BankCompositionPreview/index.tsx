import { Empty, Tag } from "antd";
import { Boxes, ChevronDown, FileText, ListTree } from "lucide-react";
import { useEffect, useState } from "react";

type PreviewEntity = Record<string, unknown> & { id: number };

type BankCompositionPreviewProps = {
  subjects: PreviewEntity[];
  chapters: PreviewEntity[];
  questions: PreviewEntity[];
  selectedSubjectIds: number[];
  selectedChapterIds: number[];
  trialEnabled: boolean;
  trialMode: "MANUAL" | "COUNT";
  questionLimit?: number;
  trialChapterIds: number[];
  trialQuestionIds: number[];
  sprintEnabled: boolean;
  sprintQuestionIds: number[];
};

/** Show the unsaved question bank range as a compact final-result preview. */
function BankCompositionPreview({
  subjects,
  chapters,
  questions,
  selectedSubjectIds,
  selectedChapterIds,
  trialEnabled,
  trialMode,
  questionLimit,
  trialChapterIds,
  trialQuestionIds,
  sprintEnabled,
  sprintQuestionIds,
}: BankCompositionPreviewProps) {
  const [expandedSubjectIds, setExpandedSubjectIds] = useState<number[]>([]);
  const [expandedChapterIds, setExpandedChapterIds] = useState<number[]>([]);
  const selectedSubjects = subjects.filter((subject) => selectedSubjectIds.includes(subject.id));
  const selectedChapters = chapters.filter((chapter) => selectedChapterIds.includes(chapter.id));
  const configuredQuestionCount = selectedChapters.reduce((total, chapter) => total + Number(chapter.questionCount || 0), 0);
  const manualTrialQuestionCount = trialEnabled ? selectedChapters.reduce((total, chapter) => {
    if (trialChapterIds.includes(chapter.id)) return total + Number(chapter.questionCount || 0);
    return total + questions.filter((question) => Number(question.chapterId) === chapter.id && trialQuestionIds.includes(question.id)).length;
  }, 0) : 0;
  const trialDescription = !trialEnabled ? "未配置试用" : trialMode === "COUNT" ? `按题量每次可试用 ${questionLimit || 10} 题` : `手动指定可试用 ${manualTrialQuestionCount} 题`;

  useEffect(() => {
    setExpandedSubjectIds((current) => current.length ? current.filter((id) => selectedSubjectIds.includes(id)) : [...selectedSubjectIds]);
  }, [selectedSubjectIds]);

  function toggleExpanded(ids: number[], id: number, setter: (nextIds: number[]) => void) {
    setter(ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]);
  }

  return (
    <aside className="sticky top-0 flex h-[540px] min-h-0 flex-col overflow-hidden rounded-xl border border-sky-200 bg-sky-50/70 shadow-sm shadow-sky-100">
      <div className="border-b border-sky-200 bg-white/80 px-4 py-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2 font-semibold text-slate-900">
            <span className="inline-flex size-7 shrink-0 items-center justify-center rounded-lg bg-sky-100 text-sky-700"><Boxes size={16} /></span>
            <span className="truncate">题库最终预览</span>
          </div>
          <Tag className="m-0 shrink-0 rounded-full border-sky-200 bg-sky-50 px-2 py-0.5 text-xs text-sky-700">未提交</Tag>
        </div>
        <p className="mt-1.5 text-xs leading-5 text-slate-500">这里展示确认配置后题库的实际结构，左侧区域用于编辑范围。</p>
      </div>

      <div className="min-h-0 flex-1 overflow-hidden p-3">
        <div className="mb-3 flex items-center justify-between text-sm font-medium text-slate-700">
          <div className="flex items-center gap-2"><ListTree size={15} className="text-sky-600" />已配置范围</div>
          <span className="text-xs text-slate-500">{selectedSubjects.length} 个科目</span>
        </div>
        <div className="mb-3 grid grid-cols-3 gap-2">
          <div className="rounded-lg border border-sky-100 bg-white px-2.5 py-2"><div className="text-base font-semibold text-sky-700">{selectedSubjects.length}</div><div className="text-[11px] text-slate-500">科目</div></div>
          <div className="rounded-lg border border-sky-100 bg-white px-2.5 py-2"><div className="text-base font-semibold text-sky-700">{selectedChapters.length}</div><div className="text-[11px] text-slate-500">章节</div></div>
          <div className="rounded-lg border border-sky-100 bg-white px-2.5 py-2"><div className="text-base font-semibold text-sky-700">{configuredQuestionCount}</div><div className="text-[11px] text-slate-500">题目</div><div className="mt-1 truncate text-[10px] text-emerald-600" title={trialDescription}>{trialDescription}</div></div>
        </div>

        {selectedSubjects.length ? (
          <div className="h-full space-y-1.5 overflow-y-auto pr-1">
            {selectedSubjects.map((subject) => {
              const subjectChapters = selectedChapters.filter((chapter) => Number(chapter.subjectId) === subject.id);
              const subjectQuestionCount = subjectChapters.reduce((total, chapter) => total + Number(chapter.questionCount || 0), 0);
              const subjectExpanded = expandedSubjectIds.includes(subject.id);
              return (
                <section key={subject.id} className="overflow-hidden rounded-lg border border-sky-200 bg-white">
                  <button type="button" className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition hover:bg-sky-50" onClick={() => toggleExpanded(expandedSubjectIds, subject.id, setExpandedSubjectIds)}>
                    <span className="min-w-0 truncate text-sm font-medium text-slate-800">{String(subject.subjectName)}</span>
                    <span className="flex shrink-0 items-center gap-2 text-[11px] text-slate-500"><span>{subjectChapters.length} 章节</span><span className="font-semibold text-sky-700">{subjectQuestionCount} 题</span><ChevronDown size={14} className={`text-slate-400 transition-transform ${subjectExpanded ? "rotate-180" : ""}`} /></span>
                  </button>
                  {subjectExpanded ? <div className="space-y-1 border-t border-sky-100 bg-sky-50/40 p-1.5">{subjectChapters.length ? subjectChapters.map((chapter) => {
                    const chapterQuestions = questions.filter((question) => Number(question.chapterId) === chapter.id);
                    const selectedTrialQuestionCount = chapterQuestions.filter((question) => trialQuestionIds.includes(question.id)).length;
                    const selectedSprintQuestionCount = chapterQuestions.filter((question) => sprintQuestionIds.includes(question.id)).length;
                    const chapterExpanded = expandedChapterIds.includes(chapter.id);
                    const wholeChapterTrial = trialEnabled && trialChapterIds.includes(chapter.id);
                    return <div key={chapter.id} className="overflow-hidden rounded-md border border-slate-200 bg-white"><button type="button" className="flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left transition hover:bg-slate-50" onClick={() => toggleExpanded(expandedChapterIds, chapter.id, setExpandedChapterIds)}><span className="min-w-0 truncate text-xs font-medium text-slate-700">{String(chapter.chapterName)}</span><span className="flex shrink-0 items-center gap-1.5"><Tag className="m-0 rounded border-slate-200 bg-slate-50 px-1.5 py-0 text-[11px] text-slate-500">{Number(chapter.questionCount || 0)} 题</Tag>{wholeChapterTrial ? <Tag className="m-0 rounded border-emerald-200 bg-emerald-50 px-1.5 py-0 text-[11px] text-emerald-700">整章试用</Tag> : null}{trialEnabled && !wholeChapterTrial && selectedTrialQuestionCount ? <Tag className="m-0 rounded border-sky-200 bg-sky-50 px-1.5 py-0 text-[11px] text-sky-700">{selectedTrialQuestionCount} 可试用</Tag> : null}{sprintEnabled && selectedSprintQuestionCount ? <Tag className="m-0 rounded border-orange-200 bg-orange-50 px-1.5 py-0 text-[11px] text-orange-700">{selectedSprintQuestionCount} 冲刺题</Tag> : null}<ChevronDown size={13} className={`text-slate-400 transition-transform ${chapterExpanded ? "rotate-180" : ""}`} /></span></button>{chapterExpanded ? <div className="border-t border-slate-100 bg-slate-50 px-2.5 py-1.5">{chapterQuestions.length ? chapterQuestions.map((question) => { const questionTrial = wholeChapterTrial || (trialEnabled && trialQuestionIds.includes(question.id)); const questionSprint = sprintEnabled && sprintQuestionIds.includes(question.id); return <div key={question.id} className="flex items-start gap-2 py-1 text-xs"><FileText size={13} className="mt-0.5 shrink-0 text-slate-400" /><span className="min-w-0 flex-1 break-words text-slate-600">{String(question.title)}</span>{questionTrial ? <Tag className="m-0 shrink-0 rounded border-emerald-200 bg-emerald-50 px-1.5 py-0 text-[11px] text-emerald-700">可试用</Tag> : null}{questionSprint ? <Tag className="m-0 shrink-0 rounded border-orange-200 bg-orange-50 px-1.5 py-0 text-[11px] text-orange-700">冲刺题</Tag> : null}</div>; }) : <div className="py-2 text-center text-xs text-slate-400">暂无题目</div>}</div> : null}</div>;
                  }) : <div className="px-2 py-2 text-center text-xs text-slate-400">该科目暂未选择章节</div>}</div> : null}
                </section>
              );
            })}
          </div>
        ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} className="my-6" description={<span className="text-slate-400">暂未配置题库范围</span>} />}
      </div>
    </aside>
  );
}

export default BankCompositionPreview;



