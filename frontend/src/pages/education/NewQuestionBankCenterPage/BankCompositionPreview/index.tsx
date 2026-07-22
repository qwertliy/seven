import { Empty, Tag } from "antd";
import { Boxes, ChevronDown, FileText, ListTree } from "lucide-react";
import { useState } from "react";

type PreviewEntity = Record<string, unknown> & { id: number };

type BankCompositionPreviewProps = {
  subjects: PreviewEntity[];
  chapters: PreviewEntity[];
  questions: PreviewEntity[];
  selectedSubjectIds: number[];
  selectedChapterIds: number[];
  trialEnabled: boolean;
  trialChapterIds: number[];
  trialQuestionIds: number[];
};

/** Show the unsaved question bank range in an expandable subject, chapter, and question hierarchy. */
function BankCompositionPreview({
  subjects,
  chapters,
  questions,
  selectedSubjectIds,
  selectedChapterIds,
  trialEnabled,
  trialChapterIds,
  trialQuestionIds,
}: BankCompositionPreviewProps) {
  const [expandedSubjectIds, setExpandedSubjectIds] = useState<number[]>([]);
  const [expandedChapterIds, setExpandedChapterIds] = useState<number[]>([]);
  const selectedSubjects = subjects.filter((subject) => selectedSubjectIds.includes(subject.id));
  const selectedChapters = chapters.filter((chapter) => selectedChapterIds.includes(chapter.id));
  const configuredQuestionCount = selectedChapters.reduce((total, chapter) => total + Number(chapter.questionCount || 0), 0);

  function toggleExpanded(ids: number[], id: number, setter: (nextIds: number[]) => void) {
    setter(ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]);
  }

  return (
    <aside className="sticky top-0 overflow-hidden rounded-[8px] border border-zinc-500 bg-zinc-700 shadow-lg shadow-zinc-900/15">
      <div className="border-b border-zinc-600 px-5 py-4">
        <div className="flex items-center gap-2 font-semibold text-zinc-50">
          <span className="inline-flex size-8 items-center justify-center rounded-[6px] bg-cyan-400 text-zinc-950"><Boxes size={17} /></span>
          当前题库组成预览
        </div>
        <p className="mt-2 text-xs leading-5 text-zinc-300">仅展示本次配置内容，点击确认配置后才会正式生效。</p>
      </div>

      <div className="p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-medium text-zinc-200">
            <ListTree size={16} className="text-cyan-300" />
            已配置范围
          </div>
          <span className="text-xs text-zinc-300">{selectedSubjects.length} 个科目</span>
        </div>
        <div className="mb-4 grid grid-cols-2 gap-2">
          <div className="rounded-[8px] border border-cyan-300/30 bg-cyan-300/15 px-3 py-2.5"><div className="text-lg font-semibold text-cyan-100">{selectedChapters.length}</div><div className="text-xs text-zinc-200">已配置章节</div></div>
          <div className="rounded-[8px] border border-fuchsia-300/30 bg-fuchsia-300/15 px-3 py-2.5"><div className="text-lg font-semibold text-fuchsia-100">{configuredQuestionCount}</div><div className="text-xs text-zinc-200">关联题目</div></div>
        </div>

        {selectedSubjects.length ? (
          <div className="max-h-[calc(100vh-260px)] space-y-2 overflow-y-auto pr-1">
            {selectedSubjects.map((subject) => {
              const subjectChapters = selectedChapters.filter((chapter) => Number(chapter.subjectId) === subject.id);
              const subjectQuestionCount = subjectChapters.reduce((total, chapter) => total + Number(chapter.questionCount || 0), 0);
              const subjectExpanded = expandedSubjectIds.includes(subject.id);
              return (
                <section key={subject.id} className="overflow-hidden rounded-[8px] border border-zinc-500 bg-zinc-600">
                  <button type="button" className="flex w-full items-center justify-between gap-3 bg-zinc-600 px-3 py-3 text-left transition hover:bg-zinc-500" onClick={() => toggleExpanded(expandedSubjectIds, subject.id, setExpandedSubjectIds)}>
                    <span className="min-w-0"><span className="block truncate font-medium text-zinc-100">{String(subject.subjectName)}</span><span className="mt-1 block text-xs text-zinc-300">{subjectChapters.length} 个章节 / {subjectQuestionCount} 道题目</span></span>
                    <ChevronDown size={16} className={`shrink-0 text-zinc-300 transition-transform ${subjectExpanded ? "rotate-180" : ""}`} />
                  </button>
                  {subjectExpanded ? <div className="space-y-2 border-t border-zinc-500 p-2">{subjectChapters.length ? subjectChapters.map((chapter) => {
                    const chapterQuestions = questions.filter((question) => Number(question.chapterId) === chapter.id);
                    const selectedTrialQuestionCount = chapterQuestions.filter((question) => trialQuestionIds.includes(question.id)).length;
                    const chapterExpanded = expandedChapterIds.includes(chapter.id);
                    const wholeChapterTrial = trialEnabled && trialChapterIds.includes(chapter.id);
                    return <div key={chapter.id} className="overflow-hidden rounded-[6px] border border-zinc-500 bg-zinc-800"><button type="button" className="flex w-full items-start justify-between gap-2 px-3 py-2.5 text-left transition hover:bg-zinc-700" onClick={() => toggleExpanded(expandedChapterIds, chapter.id, setExpandedChapterIds)}><span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium text-zinc-100">{String(chapter.chapterName)}</span><span className="mt-1 flex flex-wrap gap-1.5"><Tag className="m-0 rounded border-zinc-500 bg-zinc-700 px-1.5 py-0 text-xs text-zinc-200">{Number(chapter.questionCount || 0)} 道题目</Tag>{wholeChapterTrial ? <Tag className="m-0 rounded border-emerald-300/30 bg-emerald-300/15 px-1.5 py-0 text-xs text-emerald-100">整章可试用</Tag> : null}{trialEnabled && !wholeChapterTrial && selectedTrialQuestionCount ? <Tag className="m-0 rounded border-cyan-300/30 bg-cyan-300/15 px-1.5 py-0 text-xs text-cyan-100">{selectedTrialQuestionCount} 道可试用</Tag> : null}</span></span><ChevronDown size={15} className={`mt-1 shrink-0 text-zinc-300 transition-transform ${chapterExpanded ? "rotate-180" : ""}`} /></button>{chapterExpanded ? <div className="border-t border-zinc-600 bg-zinc-700 px-3 py-2">{chapterQuestions.length ? chapterQuestions.map((question) => { const questionTrial = wholeChapterTrial || (trialEnabled && trialQuestionIds.includes(question.id)); return <div key={question.id} className="flex items-start gap-2 py-1.5 text-xs"><FileText size={14} className="mt-0.5 shrink-0 text-zinc-300" /><span className="min-w-0 flex-1 break-words text-zinc-200">{String(question.title)}</span>{questionTrial ? <Tag className="m-0 shrink-0 rounded border-emerald-300/30 bg-emerald-300/15 px-1.5 py-0 text-xs text-emerald-100">可试用</Tag> : null}</div>; }) : <div className="py-2 text-center text-xs text-zinc-300">暂无题目</div>}</div> : null}</div>;
                  }) : <div className="px-3 py-4 text-center text-xs text-amber-300">该科目暂未选择章节</div>}</div> : null}
                </section>
              );
            })}
          </div>
        ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} className="my-8 text-zinc-300" description={<span className="text-zinc-300">暂未配置题库范围</span>} />}
      </div>
    </aside>
  );
}

export default BankCompositionPreview;
