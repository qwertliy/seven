import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Drawer, Empty, Form, Input, InputNumber, Modal, Select, Space, Switch, Tag, message } from "antd";
import { Pencil, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import PageHeader from "@/components/PageHeader";
import DataTable from "@/components/DataTable";
import { formatDateTime } from "@/utils/date";
import { newQuestionBankApi } from "@/api/newQuestionBank";
import type { Entity } from "@/api/newQuestionBank";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import BankCompositionPreview from "./BankCompositionPreview";
import QuestionManager from "./QuestionManager";
import QuestionFormModal from "./QuestionFormModal";
import RelatedRuleModal, { type RelatedRuleDraft } from "./RelatedRuleModal";

type PageMode = "banks" | "subjects" | "questions" | "rules";
type Config = { title: string; resource: string; fields: Array<{ name: string; label: string; required?: boolean; type?: "number" | "select" | "textarea"; options?: { label: string; value: string }[] }> };

const STATUS_OPTIONS = [{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }];
const QUESTION_TYPE_LABELS: Record<string, string> = { SINGLE: "单选题", MULTIPLE: "多选题", JUDGE: "判断题", ANSWER: "简答题" };
const BANK_TYPE_LABELS: Record<string, string> = { BASIC: "基础题库", SPRINT: "冲刺题库", MIXED: "混合题库" };
const RULE_TYPE_LABELS: Record<string, string> = { TRIAL: "试用规则", SPRINT: "冲刺规则", OPEN_WINDOW: "开放时间", CHAPTER_SCOPE: "章节范围" };
const CONFIGS: Record<Exclude<PageMode, "subjects">, Config> = {
  banks: { title: "题库列表", resource: "banks", fields: [{ name: "bankName", label: "题库名称", required: true }, { name: "bankType", label: "题库类型", required: true, type: "select", options: [{ label: "基础题库", value: "BASIC" }, { label: "冲刺题库", value: "SPRINT" }, { label: "混合题库", value: "MIXED" }] }, { name: "remark", label: "备注", type: "textarea" }] },
  questions: { title: "题目管理", resource: "questions", fields: [{ name: "questionType", label: "题型", required: true, type: "select", options: [{ label: "单选题", value: "SINGLE" }, { label: "多选题", value: "MULTIPLE" }, { label: "判断题", value: "JUDGE" }, { label: "简答题", value: "ANSWER" }] }, { name: "title", label: "题目内容", required: true, type: "textarea" }, { name: "correctAnswer", label: "正确答案", type: "textarea" }, { name: "analysis", label: "答案解析", type: "textarea" }, { name: "difficulty", label: "难度（1-5）", type: "number" }] },
  rules: { title: "题库规则", resource: "rules", fields: [{ name: "ruleType", label: "规则类型", required: true, type: "select", options: [{ label: "试用规则", value: "TRIAL" }, { label: "冲刺规则", value: "SPRINT" }, { label: "开放时间", value: "OPEN_WINDOW" }, { label: "章节范围", value: "CHAPTER_SCOPE" }] }, { name: "ruleName", label: "规则名称", required: true }, { name: "remark", label: "备注", type: "textarea" }] },
};

/** Render a colored pill label for each question bank type. */
function BankTypeTag({ value }: { value?: unknown }) {
  const type = String(value);
  const styles: Record<string, string> = {
    BASIC: "bg-blue-50 text-blue-700",
    SPRINT: "bg-orange-50 text-orange-700",
    MIXED: "bg-violet-50 text-violet-700",
  };
  return <Tag className={`m-0 rounded-full border-0 px-2 py-0.5 text-xs leading-5 ${styles[type] || "bg-slate-100 text-slate-600"}`}>{BANK_TYPE_LABELS[type] || "未知类型"}</Tag>;
}

function StatusSwitch({ checked, onChange }: { checked: boolean; onChange: (checked: boolean) => void }) {
  return <span className="inline-flex h-8 items-center"><Switch className="new-question-bank-status-switch" checked={checked} checkedChildren="启用" unCheckedChildren="停用" onChange={onChange} /></span>;
}

function ActionButtons({ onEdit, onDelete }: { onEdit: () => void; onDelete: () => void }) {
  return <div className="prototype-table-actions"><Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={onEdit}>编辑</Button><Button size="small" color="danger" variant="filled" icon={<Trash2 size={14} />} onClick={onDelete}>删除</Button></div>;
}

/** Render searchable subject and chapter selectors for question editing. */
function QuestionDimensionFields({ form }: { form: ReturnType<typeof Form.useForm>[0] }) {
  const selectedSubjectId = Form.useWatch("subjectId", form);
  const [subjects, setSubjects] = useState<Entity[]>([]);
  const [chapters, setChapters] = useState<Entity[]>([]);
  useEffect(() => { void newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100 }).then((data) => setSubjects(data.items)).catch(() => message.error("加载科目失败")); }, []);
  useEffect(() => { if (!selectedSubjectId) { setChapters([]); return; } void newQuestionBankApi.list<Entity>("chapters", { subjectId: selectedSubjectId, page: 1, pageSize: 100 }).then((data) => setChapters(data.items)).catch(() => message.error("加载章节失败")); }, [selectedSubjectId]);
  return <div className="grid grid-cols-1 gap-3 md:grid-cols-2"><Form.Item name="subjectId" label="所属科目" rules={[{ required: true, message: "请选择所属科目" }]}><Select showSearch optionFilterProp="label" placeholder="请选择科目" onChange={() => form.setFieldValue("chapterId", undefined)} options={subjects.map((item) => ({ value: item.id, label: `${String(item.subjectName)}（${String(item.subjectCode)}）` }))} /></Form.Item><Form.Item name="chapterId" label="所属章节" rules={[{ required: true, message: "请选择所属章节" }]}><Select showSearch optionFilterProp="label" disabled={!selectedSubjectId} placeholder={selectedSubjectId ? "请选择章节" : "请先选择科目"} options={chapters.map((item) => ({ value: item.id, label: `${String(item.chapterName)}（${String(item.chapterCode)}）` }))} /></Form.Item></div>;
}

/** Render editable objective-question options and their answer markers. */
function QuestionOptionFields() {
  return <Form.List name="options">{(fields, { add, remove }) => <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-3"><div className="mb-3 flex items-center justify-between"><span className="font-medium text-slate-700">题目选项</span><Button size="small" onClick={() => add({ optionKey: String.fromCharCode(65 + fields.length), sort: fields.length, isCorrect: false })}>新增选项</Button></div>{fields.map((field) => <div key={field.key} className="mb-3 rounded-[8px] border border-slate-200 bg-white p-3"><div className="mb-2 grid grid-cols-[145px_minmax(0,1fr)_145px_100px_32px] gap-2 text-xs text-slate-500"><span>选项</span><span>内容</span><span>排序</span><span>正确</span><span /></div><div className="grid grid-cols-[145px_minmax(0,1fr)_145px_100px_32px] items-center gap-2"><Form.Item name={[field.name, "optionKey"]} noStyle rules={[{ required: true, message: "请填写标识" }]}><Input placeholder="A" /></Form.Item><Form.Item name={[field.name, "optionContent"]} noStyle rules={[{ required: true, message: "请填写选项内容" }]}><Input placeholder="选项内容" /></Form.Item><Form.Item name={[field.name, "sort"]} noStyle><InputNumber className="w-full" min={0} /></Form.Item><Form.Item name={[field.name, "isCorrect"]} valuePropName="checked" noStyle><Switch /></Form.Item><Button type="text" danger onClick={() => remove(field.name)}>删除</Button></div></div>)}</div>}</Form.List>;
}

/** Configure a question bank's scope plus its trial and sprint rules. */
function BankScopeModal({ bank, open, onClose, onSaved }: { bank: Entity | null; open: boolean; onClose: () => void; onSaved?: () => void }) {
  const [form] = Form.useForm();
  const [subjects, setSubjects] = useState<Entity[]>([]);
  const [chapters, setChapters] = useState<Entity[]>([]);
  const [questions, setQuestions] = useState<Entity[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [activeSubjectId, setActiveSubjectId] = useState<number>();
  const [subjectKeyword, setSubjectKeyword] = useState("");
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [createSubjectOpen, setCreateSubjectOpen] = useState(false);
  const [createChapterOpen, setCreateChapterOpen] = useState(false);
  const [createQuestionChapterId, setCreateQuestionChapterId] = useState<number>();
  const [createForm] = Form.useForm();
  const [previewRules, setPreviewRules] = useState<RelatedRuleDraft>({ trialEnabled: false, trialMode: "COUNT", trialChapterIds: [], trialQuestionIds: [], questionLimit: 10, sprintEnabled: false, sprintQuestionIds: [] });
  useEffect(() => {
    if (!open || !bank) return;
    setLoading(true);
    void Promise.all([newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100, activeOnly: true, certificateId: bank.certificateId }), newQuestionBankApi.list<Entity>("chapters", { page: 1, pageSize: 500, activeOnly: true }), newQuestionBankApi.list<Entity>("questions", { page: 1, pageSize: 500 }), newQuestionBankApi.getBank(bank.id), newQuestionBankApi.listRules({ bankId: bank.id, page: 1, pageSize: 100 })])
      .then(([subjectPage, chapterPage, questionPage, detail, rulePage]) => {
        const trialRule = rulePage.items.find((item) => item.ruleType === "TRIAL"); const sprintRule = rulePage.items.find((item) => item.ruleType === "SPRINT");
        const trialScope = (trialRule?.scopeConfig || {}) as { chapterIds?: number[]; questionIds?: number[]; questionLimit?: number };
        const sprintScope = (sprintRule?.scopeConfig || {}) as { questionIds?: number[] };
        setSubjects(subjectPage.items);
        setChapters(chapterPage.items);
        setQuestions(questionPage.items);
        const trialChapterIds = trialScope.chapterIds || [];
        const trialQuestionIds = trialScope.questionIds || [];
        form.setFieldsValue({ subjectIds: detail.subjectIds || [], chapterIds: detail.chapterIds || [], trialRuleId: trialRule?.id, trialEnabled: trialRule?.status === "ACTIVE", trialMode: trialChapterIds.length || trialQuestionIds.length ? "MANUAL" : "COUNT", trialChapterIds, trialQuestionIds, questionLimit: trialScope.questionLimit || 10, sprintRuleId: sprintRule?.id, sprintEnabled: sprintRule?.status === "ACTIVE", sprintQuestionIds: [...new Set([...(sprintScope.questionIds || []), ...questionPage.items.filter((item) => item.isSprint).map((item) => item.id)])] });
        setPreviewRules({ trialEnabled: trialRule?.status === "ACTIVE", trialMode: trialChapterIds.length || trialQuestionIds.length ? "MANUAL" : "COUNT", trialChapterIds, trialQuestionIds, questionLimit: trialScope.questionLimit || 10, sprintEnabled: sprintRule?.status === "ACTIVE", sprintQuestionIds: [...new Set([...(sprintScope.questionIds || []), ...questionPage.items.filter((item) => item.isSprint).map((item) => item.id)])] });
        setActiveSubjectId(detail.subjectIds?.[0] || subjectPage.items[0]?.id);
      })
      .catch((error) => message.error(error instanceof Error ? error.message : "加载配置失败"))
      .finally(() => setLoading(false));
  }, [bank, form, open]);
  const selectedSubjectIds = Form.useWatch("subjectIds", form) as number[] | undefined;
  const selectedChapterIds = Form.useWatch("chapterIds", form) as number[] | undefined;
  const activeChapters = chapters.filter((chapter) => chapter.subjectId === activeSubjectId);
  const filteredSubjects = subjects.filter((subject) => {
    const keyword = subjectKeyword.trim().toLowerCase();
    if (!keyword) return true;
    return [subject.subjectName, subject.subjectCode].some((value) => String(value || "").toLowerCase().includes(keyword));
  });
  const trialQuestions = questions.filter((question) => (selectedChapterIds || []).includes(Number(question.chapterId)));
  const configuredQuestionCount = chapters.filter((chapter) => (selectedChapterIds || []).includes(chapter.id)).reduce((total, chapter) => total + Number(chapter.questionCount || 0), 0);
  const onSubjectsChange = (nextSubjectIds: number[]) => {
    const visibleIds = new Set(chapters.filter((chapter) => nextSubjectIds.includes(Number(chapter.subjectId))).map((chapter) => chapter.id));
    form.setFieldsValue({ subjectIds: nextSubjectIds, chapterIds: ((form.getFieldValue("chapterIds") || []) as number[]).filter((id) => visibleIds.has(id)) });
    if (!nextSubjectIds.includes(activeSubjectId || -1)) setActiveSubjectId(nextSubjectIds[0]);
  };
  const toggleSubject = (subjectId: number) => {
    const nextSubjectIds = (selectedSubjectIds || []).includes(subjectId) ? (selectedSubjectIds || []).filter((id) => id !== subjectId) : [...(selectedSubjectIds || []), subjectId];
    onSubjectsChange(nextSubjectIds);
  };
  const toggleChapter = (chapterId: number) => {
    const nextChapterIds = (selectedChapterIds || []).includes(chapterId) ? (selectedChapterIds || []).filter((id) => id !== chapterId) : [...(selectedChapterIds || []), chapterId];
    form.setFieldValue("chapterIds", nextChapterIds);
  };
  const toggleAllActiveChapters = () => {
    const activeChapterIds = activeChapters.map((chapter) => chapter.id);
    const currentChapterIds = selectedChapterIds || [];
    const allSelected = activeChapterIds.length > 0 && activeChapterIds.every((id) => currentChapterIds.includes(id));
    form.setFieldValue("chapterIds", allSelected ? currentChapterIds.filter((id) => !activeChapterIds.includes(id)) : [...new Set([...currentChapterIds, ...activeChapterIds])]);
  };
  const openCreateSubject = () => { createForm.resetFields(); createForm.setFieldsValue({ certificateId: bank?.certificateId, status: "ACTIVE", sort: 0 }); setCreateSubjectOpen(true); };
  const openCreateChapter = () => { if (!activeSubjectId) { message.warning("请先选择科目"); return; } createForm.resetFields(); createForm.setFieldsValue({ subjectId: activeSubjectId, status: "ACTIVE", sort: 0 }); setCreateChapterOpen(true); };
  const openCreateQuestion = (chapterId: number) => setCreateQuestionChapterId(chapterId);
  const saveInlineEntity = async (resource: "subjects" | "chapters" | "questions") => {
    try {
      await newQuestionBankApi.create(resource, await createForm.validateFields());
      message.success(resource === "subjects" ? "科目已创建" : resource === "chapters" ? "章节已创建" : "题目已创建");
      setCreateSubjectOpen(false); setCreateChapterOpen(false);
      const [subjectPage, chapterPage, questionPage] = await Promise.all([newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100, activeOnly: true }), newQuestionBankApi.list<Entity>("chapters", { page: 1, pageSize: 500, activeOnly: true }), newQuestionBankApi.list<Entity>("questions", { page: 1, pageSize: 500 })]);
      setSubjects(subjectPage.items); setChapters(chapterPage.items); setQuestions(questionPage.items);
    } catch (error) { if (error && typeof error === "object" && "errorFields" in error) return; message.error(error instanceof Error ? error.message : "创建失败"); }
  };
  const save = async () => {
    if (!bank) return;
    try {
      const values = await form.validateFields();
      const rules = previewRules;
      const selectedChapterIds = (values.chapterIds || []).map((id: number | string) => Number(id));
      const validTrialChapterIds = (rules.trialChapterIds || []).filter((id: number) => selectedChapterIds.includes(id));
      const validTrialQuestionIds = (rules.trialQuestionIds || []).filter((id: number) => trialQuestions.some((question) => question.id === id));
      if (rules.trialEnabled && rules.trialMode === "MANUAL" && !validTrialChapterIds.length && !validTrialQuestionIds.length) {
        message.error("请至少选择一个整章试用范围或指定题目");
        return;
      }
      if (rules.sprintEnabled && !(rules.sprintQuestionIds || []).length) { message.error("请至少选择一道冲刺题"); return; }
      setSaving(true);
      await newQuestionBankApi.update("banks", bank.id, { bankName: bank.bankName, certificateId: bank.certificateId, isDefault: Boolean(bank.isDefault), bankType: bank.bankType, status: bank.status, remark: bank.remark, subjectIds: (values.subjectIds || []).map((id: number | string) => Number(id)), chapterIds: selectedChapterIds });
      if (rules.trialRemoved && rules.trialRuleId) {
        await newQuestionBankApi.remove("rules", rules.trialRuleId);
      } else if (rules.trialEnabled) {
        const payload = { bankId: bank.id, ruleType: "TRIAL", ruleName: "试用规则", status: "ACTIVE", scopeConfig: { chapterIds: validTrialChapterIds, questionIds: validTrialQuestionIds, questionLimit: rules.questionLimit || 10 } };
        if (rules.trialRuleId) await newQuestionBankApi.update("rules", rules.trialRuleId, payload); else await newQuestionBankApi.create("rules", payload);
      } else if (rules.trialRuleId) {
        await newQuestionBankApi.update("rules", rules.trialRuleId, { bankId: bank.id, ruleType: "TRIAL", ruleName: "试用规则", status: "DISABLED", scopeConfig: { chapterIds: validTrialChapterIds, questionIds: validTrialQuestionIds, questionLimit: rules.questionLimit || 10 } });
      }
      if (rules.sprintRemoved && rules.sprintRuleId) {
        await newQuestionBankApi.remove("rules", rules.sprintRuleId);
      } else if (rules.sprintEnabled) {
        const payload = { bankId: bank.id, ruleType: "SPRINT", ruleName: "冲刺规则", status: "ACTIVE", scopeConfig: { questionIds: rules.sprintQuestionIds || [] } };
        if (rules.sprintRuleId) await newQuestionBankApi.update("rules", rules.sprintRuleId, payload); else await newQuestionBankApi.create("rules", payload);
      } else if (rules.sprintRuleId) {
        await newQuestionBankApi.update("rules", rules.sprintRuleId, { bankId: bank.id, ruleType: "SPRINT", ruleName: "冲刺规则", status: "DISABLED", scopeConfig: { questionIds: rules.sprintQuestionIds || [] } });
      }
      message.success("题库配置已保存");
      onSaved?.();
      onClose();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "题库配置保存失败");
    } finally {
      setSaving(false);
    }
  };
  return <Drawer destroyOnHidden open={open} title={`配置题库 - ${String(bank?.bankName || "")}`} width={1280} loading={loading} onClose={onClose} footer={<div className="flex justify-end gap-2"><Button onClick={onClose}>取消</Button><Button type="primary" loading={saving} onClick={() => void save()}>确认配置</Button></div>}>
    <Form form={form} layout="vertical">
      <Form.Item name="subjectIds" hidden><Input /></Form.Item><Form.Item name="chapterIds" hidden rules={[{ required: true, message: "请至少选择一个章节" }]}><Input /></Form.Item>
      <div className="grid items-start grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1.65fr)_360px] xl:gap-0">
        <div className="min-w-0 xl:border-r xl:border-slate-200 xl:pr-5">
          <div className="mb-3 flex items-center gap-2 text-xs font-semibold tracking-wide text-slate-400"><span className="h-px flex-1 bg-slate-200" /><span>配置区</span><span className="h-px flex-1 bg-slate-200" /></div>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-[8px] bg-blue-50 px-4 py-3 text-sm text-blue-700"><span>题库以章节为实际范围。先勾选科目，再选择章节；右侧预览仅反映当前未提交配置。</span><Button size="small" type="primary" onClick={() => setRuleModalOpen(true)}>相关规则配置</Button></div>
          <div className="mb-3 grid grid-cols-3 gap-2"><div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"><div className="text-lg font-semibold text-slate-900">{selectedSubjectIds?.length || 0}</div><div className="text-xs text-slate-500">已选科目</div></div><div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"><div className="text-lg font-semibold text-slate-900">{selectedChapterIds?.length || 0}</div><div className="text-xs text-slate-500">已选章节</div></div><div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2"><div className="text-lg font-semibold text-slate-900">{configuredQuestionCount}</div><div className="text-xs text-slate-500">覆盖题目</div></div></div>
          <div className="grid grid-cols-1 gap-3 lg:grid-cols-[minmax(250px,0.8fr)_minmax(0,1.6fr)]"><section className="flex h-[460px] min-h-0 flex-col overflow-hidden rounded-lg border border-slate-200 bg-slate-50/60"><div className="border-b border-slate-100 bg-white px-3 py-2"><div className="flex items-center justify-between gap-2"><div><div className="font-semibold text-slate-800">选择科目</div><div className="text-xs text-slate-400">点击科目切换章节</div></div><span className="shrink-0 text-xs text-slate-500">已选 {selectedSubjectIds?.length || 0}</span><Button type="link" size="small" className="px-0" icon={<Plus size={14} />} onClick={openCreateSubject}>新建科目</Button></div><Input allowClear value={subjectKeyword} onChange={(event) => setSubjectKeyword(event.target.value)} prefix={<Search size={14} className="text-slate-400" />} placeholder="搜索科目名称或编码" className="mt-2 h-8 rounded-md bg-slate-50 text-xs" /></div><div className="min-h-0 flex-1 space-y-1 overflow-y-auto p-1.5">{filteredSubjects.length ? filteredSubjects.map((subject) => { const selected = (selectedSubjectIds || []).includes(subject.id); const active = activeSubjectId === subject.id; return <button key={subject.id} type="button" className={`flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left transition ${active ? "border-blue-200 bg-blue-50" : "border-transparent bg-white hover:border-slate-200 hover:bg-white"}`} onClick={() => setActiveSubjectId(subject.id)}><span className={`flex size-4 shrink-0 items-center justify-center rounded border text-[10px] ${selected ? "border-blue-600 bg-blue-600 text-white" : "border-slate-300 bg-white text-transparent"}`} onClick={(event) => { event.stopPropagation(); toggleSubject(subject.id); }}>✓</span><span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">{String(subject.subjectName)}</span><span className="shrink-0 text-[11px] text-slate-500"><strong className="font-semibold text-sky-700">{Number(subject.questionCount || 0)}题</strong><span className="mx-1 text-slate-300">·</span>{Number(subject.chapterCount || 0)}章</span></button>; }) : <Empty className="py-12" image={Empty.PRESENTED_IMAGE_SIMPLE} description="未找到匹配科目" />}</div></section><section className="flex h-[460px] min-h-0 flex-col overflow-hidden rounded-lg border border-slate-200"><div className="flex items-center justify-between border-b border-slate-100 bg-white px-3 py-2"><div className="min-w-0"><div className="truncate font-semibold text-slate-800">选择章节{subjects.find((item) => item.id === activeSubjectId) ? ` · ${String(subjects.find((item) => item.id === activeSubjectId)?.subjectName)}` : ""}</div><div className="text-xs text-slate-400">点击章节即可加入或移出题库</div></div>{activeSubjectId && (selectedSubjectIds || []).includes(activeSubjectId) ? <div className="flex items-center gap-2"><Button type="link" size="small" className="shrink-0 px-1" onClick={openCreateChapter} icon={<Plus size={14} />}>新增章节</Button><Button type="link" size="small" className="shrink-0 px-1" onClick={toggleAllActiveChapters}>{activeChapters.length > 0 && activeChapters.every((chapter) => (selectedChapterIds || []).includes(chapter.id)) ? "清空当前科目" : "全选当前科目"}</Button></div> : null}</div><div className="min-h-0 flex-1 overflow-y-auto p-1.5">{!activeSubjectId ? <Empty className="py-16" description="请选择科目" /> : !(selectedSubjectIds || []).includes(activeSubjectId) ? <Empty className="py-16" description="请先勾选当前科目" /> : activeChapters.map((chapter) => { const selected = (selectedChapterIds || []).includes(chapter.id); return <button key={chapter.id} type="button" className={`flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left transition ${selected ? "border-blue-200 bg-blue-50/70" : "border-transparent bg-white hover:border-slate-200"}`} onClick={() => toggleChapter(chapter.id)}><span className={`flex size-4 shrink-0 items-center justify-center rounded border text-[10px] ${selected ? "border-blue-600 bg-blue-600 text-white" : "border-slate-300 bg-white text-transparent"}`}>✓</span><span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">{String(chapter.chapterName)}</span><span className="shrink-0 rounded-full bg-sky-50 px-2 py-0.5 text-xs font-semibold text-sky-700">{Number(chapter.questionCount || 0)} 道题</span><Button type="link" size="small" className="shrink-0 px-1" onClick={(event) => { event.stopPropagation(); openCreateQuestion(chapter.id); }}>新增题目</Button></button>; })}</div></section></div>
        </div>
        <div className="min-h-0 xl:pl-5"><div className="mb-3 flex items-center gap-2 text-xs font-semibold tracking-wide text-sky-600"><span className="h-px flex-1 bg-sky-200" /><span>最终效果预览</span><span className="h-px flex-1 bg-sky-200" /></div><div className="max-h-[540px] min-h-0"><BankCompositionPreview subjects={subjects} chapters={chapters} questions={questions} selectedSubjectIds={selectedSubjectIds || []} selectedChapterIds={selectedChapterIds || []} trialEnabled={previewRules.trialEnabled} trialMode={previewRules.trialMode} questionLimit={previewRules.questionLimit} trialChapterIds={previewRules.trialChapterIds} trialQuestionIds={previewRules.trialQuestionIds} sprintEnabled={previewRules.sprintEnabled} sprintQuestionIds={previewRules.sprintQuestionIds} /></div></div>
      </div>
      <RelatedRuleModal open={ruleModalOpen} form={form} chapters={chapters} questions={questions} selectedChapterIds={selectedChapterIds || []} draft={previewRules} onClose={() => setRuleModalOpen(false)} onMarked={setPreviewRules} />
    </Form>
    <Modal destroyOnHidden open={createSubjectOpen} title="新建科目" onCancel={() => setCreateSubjectOpen(false)} onOk={() => void saveInlineEntity("subjects")}><Form form={createForm} layout="vertical"><Form.Item name="subjectName" label="科目名称" rules={[{ required: true, message: "请填写科目名称" }]}><Input /></Form.Item><Form.Item name="certificateId" label="适用证书"><Select disabled options={bank?.certificateId ? [{ value: bank.certificateId, label: String(bank.certificateName || "当前题库适用证书") }] : []} /></Form.Item><Form.Item name="sort" label="排序"><InputNumber className="w-full" min={0} /></Form.Item><Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} /></Form.Item></Form></Modal>
    <Modal destroyOnHidden open={createChapterOpen} title="新增章节" onCancel={() => setCreateChapterOpen(false)} onOk={() => void saveInlineEntity("chapters")}><Form form={createForm} layout="vertical"><Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请填写章节名称" }]}><Input /></Form.Item><Form.Item name="subjectId" label="所属科目" rules={[{ required: true, message: "请选择所属科目" }]}><Select options={subjects.map((subject) => ({ value: subject.id, label: String(subject.subjectName) }))} disabled /></Form.Item><Form.Item name="sort" label="排序"><InputNumber className="w-full" min={0} /></Form.Item><Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} /></Form.Item></Form></Modal>
    <QuestionFormModal open={Boolean(createQuestionChapterId)} initialValue={null} defaultValue={{ chapterId: createQuestionChapterId, subjectId: activeSubjectId }} onClose={() => setCreateQuestionChapterId(undefined)} onSaved={() => {
      const selectedIds = (form.getFieldValue("chapterIds") || []) as number[];
      setCreateQuestionChapterId(undefined);
      void Promise.all([
        newQuestionBankApi.list<Entity>("chapters", { page: 1, pageSize: 500, activeOnly: true }),
        newQuestionBankApi.list<Entity>("questions", { page: 1, pageSize: 500 }),
      ]).then(([chapterPage, questionPage]) => {
        setChapters(chapterPage.items);
        setQuestions(questionPage.items);
        form.setFieldValue("chapterIds", selectedIds.filter((id) => chapterPage.items.some((chapter) => chapter.id === id)));
      }).catch((error) => message.error(error instanceof Error ? error.message : "刷新章节和题目失败"));
    }} />
  </Drawer>;
}

/** Display the selected scope and question list for a question bank. */
function BankQuestionDrawer({ bank, open, onClose }: { bank: Entity | null; open: boolean; onClose: () => void }) {
  const [detail, setDetail] = useState<Entity | null>(null);
  const [subjects, setSubjects] = useState<Entity[]>([]);
  const [chapters, setChapters] = useState<Entity[]>([]);
  const [questions, setQuestions] = useState<Entity[]>([]);
  const [total, setTotal] = useState(0);
  const [trialScope, setTrialScope] = useState<{ enabled: boolean; chapterIds: number[]; questionIds: number[] }>({ enabled: false, chapterIds: [], questionIds: [] });
  const [expandedChapters, setExpandedChapters] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!open || !bank) return;
    setLoading(true);
    void Promise.all([newQuestionBankApi.getBank(bank.id), newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100 }), newQuestionBankApi.list<Entity>("chapters", { page: 1, pageSize: 500 }), newQuestionBankApi.list<Entity>("questions", { bankId: bank.id, page: 1, pageSize: 100 }), newQuestionBankApi.listRules({ bankId: bank.id, page: 1, pageSize: 100 })])
      .then(([bankDetail, subjectPage, chapterPage, questionPage, rulePage]) => { const rule = rulePage.items.find((item) => item.ruleType === "TRIAL"); const scope = (rule?.scopeConfig || {}) as { chapterIds?: number[]; questionIds?: number[] }; setDetail(bankDetail); setSubjects(subjectPage.items); setChapters(chapterPage.items); setQuestions(questionPage.items); setTotal(questionPage.total); setTrialScope({ enabled: rule?.status === "ACTIVE", chapterIds: rule?.status === "ACTIVE" ? scope.chapterIds || [] : [], questionIds: rule?.status === "ACTIVE" ? scope.questionIds || [] : [] }); })
      .catch((error) => message.error(error instanceof Error ? error.message : "加载题目详情失败"))
      .finally(() => setLoading(false));
  }, [bank, open]);
  const selectedSubjectIds = (detail?.subjectIds as number[] | undefined) || [];
  const selectedChapterIds = (detail?.chapterIds as number[] | undefined) || [];
  const selectedSubjects = subjects.filter((item) => selectedSubjectIds.includes(item.id));
  const selectedChapters = chapters.filter((item) => selectedChapterIds.includes(item.id));
  const trialChapterIds = trialScope.chapterIds; const trialQuestionIds = trialScope.questionIds;
  return <Drawer open={open} title={`题目详情 - ${String(bank?.bankName || "")}`} width={760} onClose={onClose} destroyOnHidden>
    <div className="grid grid-cols-3 gap-3"><div className="rounded-[8px] border border-slate-200 bg-slate-50 p-4"><div className="text-2xl font-semibold text-slate-900">{selectedSubjects.length}</div><div className="mt-1 text-sm text-slate-500">配置科目</div></div><div className="rounded-[8px] border border-slate-200 bg-slate-50 p-4"><div className="text-2xl font-semibold text-slate-900">{selectedChapters.length}</div><div className="mt-1 text-sm text-slate-500">配置章节</div></div><div className="rounded-[8px] border border-slate-200 bg-slate-50 p-4"><div className="text-2xl font-semibold text-slate-900">{total}</div><div className="mt-1 text-sm text-slate-500">覆盖题目</div></div></div>
    <section className="mt-4 rounded-[8px] border border-slate-200 bg-white p-4"><div className="font-semibold text-slate-800">配置科目</div><div className="mt-3 flex flex-wrap gap-2">{selectedSubjects.length ? selectedSubjects.map((item) => <Tag key={item.id} color="blue">{String(item.subjectName)} · {Number(item.questionCount || 0)} 题</Tag>) : <span className="text-sm text-slate-400">暂未配置科目</span>}</div></section>
    <section className="mt-4 rounded-[8px] border border-slate-200 bg-slate-50 p-4"><div className="flex items-center justify-between"><div className="font-semibold text-slate-800">配置章节与题目</div><Tag color={trialScope.enabled ? "green" : "default"}>{trialScope.enabled ? "试用规则已启用" : "试用规则未启用"}</Tag></div><div className="mt-3 space-y-2">{loading ? <div className="p-8 text-center text-sm text-slate-400">加载中...</div> : selectedChapters.length ? selectedChapters.map((item) => { const chapterQuestions = questions.filter((question) => question.chapterId === item.id); const trialCount = chapterQuestions.filter((question) => trialQuestionIds.includes(question.id)).length; const trialLabel = trialChapterIds.includes(item.id) || (chapterQuestions.length > 0 && trialCount === chapterQuestions.length) ? "全部可试用" : trialCount > 0 ? "部分可试用" : "不可试用"; const expanded = expandedChapters.includes(item.id); return <div key={item.id} className="overflow-hidden rounded-[8px] border border-slate-200 bg-white"><button type="button" className="flex w-full items-center justify-between px-3 py-3 text-left" onClick={() => setExpandedChapters(expanded ? expandedChapters.filter((id) => id !== item.id) : [...expandedChapters, item.id])}><div><div className="font-medium text-slate-800">{expanded ? "⌄" : "›"} {String(item.subjectName)} / {String(item.chapterName)} <Tag color={trialLabel === "不可试用" ? "default" : trialLabel === "全部可试用" ? "green" : "gold"}>{trialLabel}</Tag></div><div className="mt-1 text-xs text-slate-400">{String(item.chapterCode)} · {Number(item.questionCount || 0)} 道题目</div></div><span className="text-xs text-slate-400">{expanded ? "收起题目" : "展开题目"}</span></button>{expanded ? <div className="border-t border-slate-100 bg-slate-50 px-4 py-2">{chapterQuestions.length ? chapterQuestions.map((question, index) => <div key={question.id} className="flex items-start justify-between gap-3 border-b border-slate-100 py-2 last:border-0"><div className="min-w-0 text-sm text-slate-700">{index + 1}. {String(question.title)}</div><div className="flex shrink-0 items-center gap-2"><Tag color={trialChapterIds.includes(item.id) || trialQuestionIds.includes(question.id) ? "green" : "default"}>{trialChapterIds.includes(item.id) || trialQuestionIds.includes(question.id) ? "可试用" : "不可试用"}</Tag><Tag color="blue">{QUESTION_TYPE_LABELS[String(question.questionType)] || "未知题型"}</Tag></div></div>) : <div className="py-3 text-sm text-slate-400">暂无题目</div>}</div> : null}</div>; }) : <span className="text-sm text-slate-400">暂未配置章节</span>}</div></section>
  </Drawer>;
}

/** Render a searchable question bank selector for rule editing. */
function RuleBankSelector({ value, onChange }: { value?: number; onChange?: (value: number) => void }) {
  const [banks, setBanks] = useState<Entity[]>([]);
  useEffect(() => { void newQuestionBankApi.list<Entity>("banks", { page: 1, pageSize: 100 }).then((data) => setBanks(data.items)).catch(() => message.error("加载题库失败")); }, []);
  return <Select value={value} onChange={onChange} showSearch optionFilterProp="label" placeholder="请选择题库" options={banks.map((item) => ({ value: item.id, label: `${String(item.bankName)}（${String(item.bankCode)}）` }))} />;
}

/** Render trial scope as a subject, chapter, and question hierarchy. */
function TrialScopeFields({ form }: { form: ReturnType<typeof Form.useForm>[0] }) {
  const ruleType = Form.useWatch("ruleType", form); const bankId = Form.useWatch("bankId", form) as number | undefined;
  const selectedChapters = (Form.useWatch("chapterIds", form) as number[] | undefined) || []; const selectedQuestions = (Form.useWatch("questionIds", form) as number[] | undefined) || [];
  const [subjects, setSubjects] = useState<Entity[]>([]); const [chapters, setChapters] = useState<Entity[]>([]); const [questions, setQuestions] = useState<Entity[]>([]); const [expanded, setExpanded] = useState<number[]>([]); const [loading, setLoading] = useState(false);
  useEffect(() => { if (!bankId) { setSubjects([]); setChapters([]); setQuestions([]); return; } setLoading(true); void Promise.all([newQuestionBankApi.getBank(bankId), newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100 }), newQuestionBankApi.list<Entity>("chapters", { page: 1, pageSize: 500 }), newQuestionBankApi.list<Entity>("questions", { bankId, page: 1, pageSize: 500 }), newQuestionBankApi.listRules({ bankId, page: 1, pageSize: 100 })]).then(([detail, subjectPage, chapterPage, questionPage, rulePage]) => { const chapterIds = (detail.chapterIds as number[] | undefined) || []; const rule = rulePage.items.find((item) => item.ruleType === ruleType); setSubjects(subjectPage.items); setChapters(chapterPage.items.filter((item) => chapterIds.includes(item.id))); setQuestions(questionPage.items); form.setFieldsValue({ ruleId: rule?.id, chapterIds: (rule?.scopeConfig as { chapterIds?: number[] } | undefined)?.chapterIds || [], questionIds: (rule?.scopeConfig as { questionIds?: number[] } | undefined)?.questionIds || [] }); }).catch(() => message.error("加载试用范围失败")).finally(() => setLoading(false)); }, [bankId, form]);
  if (ruleType !== "TRIAL" && ruleType !== "SPRINT") return null;
  const toggleChapter = (chapterId: number) => form.setFieldValue("chapterIds", selectedChapters.includes(chapterId) ? selectedChapters.filter((id) => id !== chapterId) : [...selectedChapters, chapterId]);
  const toggleQuestion = (questionId: number) => form.setFieldValue("questionIds", selectedQuestions.includes(questionId) ? selectedQuestions.filter((id) => id !== questionId) : [...selectedQuestions, questionId]);
  const saveScope = async () => {
    if (!bankId) return;
    const values = form.getFieldsValue(["chapterIds", "questionIds"]);
    const existingRule = form.getFieldValue("ruleId");
    const payload = { bankId, ruleType, ruleName: form.getFieldValue("ruleName") || (ruleType === "SPRINT" ? "冲刺规则" : "章节试用"), status: form.getFieldValue("status") || "ACTIVE", scopeConfig: { chapterIds: values.chapterIds || [], questionIds: values.questionIds || [] } };
    if (existingRule) await newQuestionBankApi.update("rules", existingRule, payload); else { const created = await newQuestionBankApi.create<Entity>("rules", payload); form.setFieldValue("ruleId", created.id); }
    message.success(`${ruleType === "SPRINT" ? "冲刺" : "试用"}范围已保存`);
  };
  const boundSubjectIds = new Set(chapters.map((item) => Number(item.subjectId)));
  return <div className="rounded-[8px] border border-slate-200 bg-slate-50 p-4"><Form.Item name="ruleId" hidden><Input /></Form.Item><Form.Item name="chapterIds" hidden><Input /></Form.Item><Form.Item name="questionIds" hidden><Input /></Form.Item><div className="mb-3 flex items-center justify-between"><div><div className="font-semibold text-slate-800">{ruleType === "SPRINT" ? "冲刺范围" : "试用范围"}</div><div className="mt-1 text-xs text-slate-500">章节可直接标记；展开章节后可逐题标记，二者可以同时配置。</div></div><Button type="primary" size="small" onClick={() => void saveScope()} disabled={!bankId}>保存范围</Button></div><div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1.55fr)_minmax(220px,0.75fr)]"><section className="h-[460px] overflow-y-auto rounded-[8px] border border-slate-200 bg-white p-3">{loading ? <div className="py-10 text-center text-sm text-slate-400">加载中...</div> : !bankId ? <Empty className="py-10" description="请先选择题库" /> : [...boundSubjectIds].map((subjectId) => { const subject = subjects.find((item) => item.id === subjectId); const subjectChapters = chapters.filter((item) => item.subjectId === subjectId); return <div key={subjectId} className="mb-3 last:mb-0"><div className="rounded-[6px] bg-slate-100 px-3 py-2 text-sm font-semibold text-slate-700">{String(subject?.subjectName || "未命名科目")}</div>{subjectChapters.map((chapter) => { const childQuestions = questions.filter((item) => item.chapterId === chapter.id); const isExpanded = expanded.includes(chapter.id); const selected = selectedChapters.includes(chapter.id); return <div key={chapter.id} className="border-b border-slate-100 last:border-0"><div className="flex items-center gap-2 px-3 py-2"><button type="button" className="w-5 text-slate-400" onClick={() => setExpanded(isExpanded ? expanded.filter((id) => id !== chapter.id) : [...expanded, chapter.id])}>{isExpanded ? "⌄" : "›"}</button><button type="button" className="flex-1 text-left text-sm text-slate-800" onClick={() => setExpanded(isExpanded ? expanded.filter((id) => id !== chapter.id) : [...expanded, chapter.id])}>{String(chapter.chapterName)} <span className="text-xs text-slate-400">({childQuestions.length} 题)</span></button><Button size="small" type={selected ? "primary" : "default"} onClick={(event) => { event.stopPropagation(); toggleChapter(chapter.id); }}>{selected ? "移除整章试用" : "设为整章试用"}</Button></div>{isExpanded ? <div className="ml-8 border-l border-slate-200 pb-2">{childQuestions.length ? childQuestions.map((question) => { const questionSelected = selectedQuestions.includes(question.id); return <div key={question.id} className={`flex items-start gap-2 px-3 py-2 text-sm ${questionSelected ? "bg-emerald-50" : "hover:bg-slate-50"}`}><button type="button" className={`mt-0.5 rounded px-2 py-0.5 text-xs ${questionSelected ? "bg-emerald-600 text-white" : "bg-white text-slate-500"}`} onClick={() => toggleQuestion(question.id)}>{questionSelected ? "移除试用" : "设为试用"}</button><span className="min-w-0 flex-1 text-slate-600">{String(question.title)}</span></div>; }) : <div className="px-3 py-2 text-xs text-slate-400">暂无题目</div>}</div> : null}</div>; })}</div>; })}</section><aside className="rounded-[8px] border border-slate-200 bg-white p-4"><div className="font-semibold text-slate-800">已标记范围</div><div className="mt-4 grid grid-cols-2 gap-3"><div className="rounded-[6px] bg-blue-50 p-3"><div className="text-xl font-semibold text-blue-700">{selectedChapters.length}</div><div className="mt-1 text-xs text-slate-500">{ruleType === "SPRINT" ? "冲刺章节" : "试用章节"}</div></div><div className="rounded-[6px] bg-emerald-50 p-3"><div className="text-xl font-semibold text-emerald-700">{selectedQuestions.length}</div><div className="mt-1 text-xs text-slate-500">指定题目</div></div></div><div className="mt-4 text-xs leading-6 text-slate-500">当前只是页面标记，保存试用范围后才会正式写入题库规则。</div></aside></div></div>;
}

/** Render the left-subject and right-chapter linked management layout. */
function SubjectChapterPage() {
  const [subjectForm] = Form.useForm(); const [chapterForm] = Form.useForm();
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [subjects, setSubjects] = useState<Entity[]>([]); const [chapters, setChapters] = useState<Entity[]>([]);
  const [subjectPage, setSubjectPage] = useState(1); const [subjectTotal, setSubjectTotal] = useState(0);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number>(); const [loadingSubjects, setLoadingSubjects] = useState(false); const [loadingChapters, setLoadingChapters] = useState(false);
  const [subjectEditor, setSubjectEditor] = useState<Entity | null>(null); const [chapterEditor, setChapterEditor] = useState<Entity | null>(null); const [subjectModalOpen, setSubjectModalOpen] = useState(false); const [chapterModalOpen, setChapterModalOpen] = useState(false);
  const selectedSubject = subjects.find((item) => item.id === selectedSubjectId);
  const loadSubjects = useCallback(async (page = 1) => { setLoadingSubjects(true); try { const data = await newQuestionBankApi.list<Entity>("subjects", { page, pageSize: 10 }); setSubjects(data.items); setSubjectPage(data.page || page); setSubjectTotal(data.total || 0); setSelectedSubjectId((current) => data.items.some((item) => item.id === current) ? current : data.items[0]?.id); } catch (error) { message.error(error instanceof Error ? error.message : "加载科目失败"); } finally { setLoadingSubjects(false); } }, []);
  const loadChapters = useCallback(async (subjectId?: number) => { if (!subjectId) { setChapters([]); return; } setLoadingChapters(true); try { const data = await newQuestionBankApi.list<Entity>("chapters", { subjectId, page: 1, pageSize: 100 }); setChapters(data.items); } catch (error) { message.error(error instanceof Error ? error.message : "加载章节失败"); } finally { setLoadingChapters(false); } }, []);
  useEffect(() => { void loadSubjects(); }, [loadSubjects]);
  useEffect(() => { void fetchCertificateOptions().then(setCertificates).catch(() => message.error("加载证书失败")); }, []);
  useEffect(() => { void loadChapters(selectedSubjectId); }, [loadChapters, selectedSubjectId]);
  const openSubjectEditor = (item?: Entity) => { setSubjectEditor(item ?? null); subjectForm.setFieldsValue(item ?? { status: "ACTIVE", sort: 0 }); setSubjectModalOpen(true); };
  const openChapterEditor = (item?: Entity) => { if (!selectedSubjectId) return; setChapterEditor(item ?? null); chapterForm.setFieldsValue(item ?? { subjectId: selectedSubjectId, status: "ACTIVE", sort: 0 }); setChapterModalOpen(true); };
  const deleteEntity = (resource: string, item: Entity, label: string, reload: () => void) => Modal.confirm({ title: `删除${label}`, content: `确认删除「${String(item.subjectName || item.chapterName)}」吗？`, okText: "删除", cancelText: "取消", okButtonProps: { danger: true }, onOk: async () => { await newQuestionBankApi.remove(resource, item.id); message.success("已删除"); reload(); } });
  const subjectColumns = useMemo(() => [{ title: "科目", dataIndex: "subjectName", render: (value: string, record: Entity) => <button className="text-left font-medium text-slate-800" onClick={() => setSelectedSubjectId(record.id)}>{value}<div className="mt-1 text-xs font-normal text-slate-400">{String(record.certificateName || "未设置适用证书")}</div></button> }, { title: "章节", dataIndex: "chapterCount", width: 72, render: (value: number) => `${value || 0} 个` }, { title: "题目", dataIndex: "questionCount", width: 72, render: (value: number) => `${value || 0} 题` }, { title: "状态", dataIndex: "status", width: 112, render: (value: unknown, record: Entity) => <StatusSwitch checked={value === "ACTIVE"} onChange={(checked) => void newQuestionBankApi.update("subjects", record.id, { subjectName: record.subjectName, certificateId: record.certificateId, sort: record.sort, status: checked ? "ACTIVE" : "DISABLED", remark: record.remark }).then(() => loadSubjects())} /> }, { title: "操作", key: "actions", width: 118, render: (_: unknown, record: Entity) => <ActionButtons onEdit={() => openSubjectEditor(record)} onDelete={() => deleteEntity("subjects", record, "科目", () => void loadSubjects())} /> }], [loadSubjects]);
  const chapterColumns = useMemo(() => [{ title: "章节编码", dataIndex: "chapterCode", width: 150 }, { title: "章节名称", dataIndex: "chapterName", width: 240 }, { title: "题目", dataIndex: "questionCount", width: 76, render: (value: number) => `${value || 0} 题` }, { title: "排序", dataIndex: "sort", width: 80 }, { title: "状态", dataIndex: "status", width: 90, render: (value: unknown, record: Entity) => <StatusSwitch checked={value === "ACTIVE"} onChange={(checked) => void newQuestionBankApi.update("chapters", record.id, { subjectId: record.subjectId, chapterName: record.chapterName, sort: record.sort, status: checked ? "ACTIVE" : "DISABLED", remark: record.remark }).then(() => loadChapters(selectedSubjectId))} /> }, { title: "操作", key: "actions", width: 124, render: (_: unknown, record: Entity) => <ActionButtons onEdit={() => openChapterEditor(record)} onDelete={() => deleteEntity("chapters", record, "章节", () => void loadChapters(selectedSubjectId))} /> }], [loadChapters, selectedSubjectId]);
  const saveSubject = async () => { const values = await subjectForm.validateFields(); await (subjectEditor ? newQuestionBankApi.update("subjects", subjectEditor.id, values) : newQuestionBankApi.create("subjects", values)); message.success("科目已保存"); setSubjectModalOpen(false); await loadSubjects(subjectEditor ? subjectPage : 1); };
  const saveChapter = async () => { const values = await chapterForm.validateFields(); values.subjectId = selectedSubjectId; await (chapterEditor ? newQuestionBankApi.update("chapters", chapterEditor.id, values) : newQuestionBankApi.create("chapters", values)); message.success("章节已保存"); setChapterModalOpen(false); await loadChapters(selectedSubjectId); };
  return <div className="prototype-page-shell"><PageHeader title="科目与章节" /><div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-3"><div className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-sm"><div className="text-2xl font-semibold text-slate-900">{subjectTotal}</div><div className="mt-1 text-sm text-slate-500">科目总数</div></div><div className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-sm"><div className="text-2xl font-semibold text-slate-900">{chapters.length}</div><div className="mt-1 text-sm text-slate-500">当前科目章节数</div></div></div><div className="mb-4 flex gap-2 rounded-[8px] bg-white p-3"><Button icon={<RefreshCw size={16} />} onClick={() => { void loadSubjects(subjectPage); void loadChapters(selectedSubjectId); }}>刷新数据</Button></div><div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,3fr)_minmax(0,7fr)]"><section className="new-question-bank-subject-panel overflow-hidden rounded-[8px] bg-white shadow-md"><div className="flex items-center justify-between border-b border-blue-100 bg-blue-50/60 px-4 py-3"><div><div className="font-semibold text-slate-900">科目列表</div><div className="mt-1 text-xs text-blue-600">主列表 · 选中科目后查看右侧章节</div></div><Button type="primary" size="small" icon={<Plus size={15} />} onClick={() => openSubjectEditor()}>新增科目</Button></div><DataTable<Entity> rowKey="id" loading={loadingSubjects} columns={subjectColumns} dataSource={subjects} pagination={subjectTotal > 8 ? { current: subjectPage, pageSize: 8, total: subjectTotal, showSizeChanger: false, onChange: (page) => void loadSubjects(page) } : false} rowClassName={(record) => record.id === selectedSubjectId ? "new-question-bank-selected-subject" : ""} onRow={(record) => ({ onClick: () => setSelectedSubjectId(record.id) })} /></section><section className="new-question-bank-chapter-panel overflow-hidden rounded-[8px] border border-slate-200 bg-slate-50 shadow-sm"><div className="flex items-center justify-between border-b border-slate-200 bg-slate-100/70 px-4 py-3"><div><div className="font-medium text-slate-700">章节列表{selectedSubject ? ` - ${String(selectedSubject.subjectName)}` : ""}</div><div className="mt-1 text-xs text-slate-500">次列表 · 当前展示：{selectedSubject ? `${String(selectedSubject.subjectName)}（${String(selectedSubject.subjectCode)}）` : "未选择科目"}</div></div>{selectedSubjectId ? <Button type="primary" ghost size="small" icon={<Plus size={15} />} onClick={() => openChapterEditor()}>新增章节</Button> : null}</div>{selectedSubjectId ? <DataTable<Entity> rowKey="id" loading={loadingChapters} columns={chapterColumns} dataSource={chapters} pagination={false} /> : <Empty className="py-16" description="请先新增或选择一个科目" />}</section></div><Modal destroyOnHidden open={subjectModalOpen} title={subjectEditor ? "编辑科目" : "新增科目"} onCancel={() => setSubjectModalOpen(false)} onOk={() => void saveSubject()}><Form form={subjectForm} layout="vertical"><Form.Item name="subjectName" label="科目名称" rules={[{ required: true, message: "请填写科目名称" }]}><Input /></Form.Item><Form.Item name="certificateId" label="适用证书" rules={[{ required: true, message: "请选择适用证书" }]}><Select showSearch optionFilterProp="label" options={certificates.map((item) => ({ value: item.id, label: item.certificateName }))} disabled={Boolean(subjectEditor)} /></Form.Item><Form.Item name="sort" label="排序"><InputNumber className="w-full" min={0} /></Form.Item><Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} /></Form.Item><Form.Item name="remark" label="备注"><Input.TextArea rows={3} /></Form.Item></Form></Modal><Modal destroyOnHidden open={chapterModalOpen} title={chapterEditor ? "编辑章节" : "新增章节"} onCancel={() => setChapterModalOpen(false)} onOk={() => void saveChapter()}><Form form={chapterForm} layout="vertical"><Form.Item name="chapterName" label="章节名称" rules={[{ required: true, message: "请填写章节名称" }]}><Input /></Form.Item><Form.Item name="sort" label="排序"><InputNumber className="w-full" min={0} /></Form.Item><Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} /></Form.Item><Form.Item name="remark" label="备注"><Input.TextArea rows={3} /></Form.Item></Form></Modal></div>;
}

function getColumns(mode: Exclude<PageMode, "subjects">, onStatusChange?: (record: Entity, checked: boolean) => void) {
  const base = mode === "banks" ? [{ title: "题库名称", width: 220, render: (_: unknown, record: Entity) => <div><div className="font-medium text-slate-800">{String(record.bankName)}</div><div className="mt-1 text-xs text-slate-400">{String(record.bankCode)}</div></div> }, { title: "题库类型", dataIndex: "bankType", width: 120, render: (value: unknown) => <BankTypeTag value={value} /> }, { title: "题库规模", width: 160, render: (_: unknown, record: Entity) => <div><div className="text-lg font-semibold text-slate-900">{Number(record.questionCount || 0)} <span className="text-xs font-medium">题</span></div><div className="mt-1 text-xs text-slate-400">{Number(record.subjectCount || 0)} 个科目 · {Number(record.chapterCount || 0)} 个章节</div></div> }] : mode === "questions" ? [{ title: "题目内容", dataIndex: "title", width: 320, render: (value: string) => <span className="line-clamp-2">{value}</span> }, { title: "科目 / 章节", width: 220, render: (_: unknown, record: Entity) => `${record.subjectName || "-"} / ${record.chapterName || "-"}` }, { title: "题型", dataIndex: "questionType", width: 100, render: (value: unknown) => QUESTION_TYPE_LABELS[String(value)] || "未知题型" }] : [{ title: "规则名称", dataIndex: "ruleName", width: 220 }, { title: "题库", dataIndex: "bankName", width: 180 }, { title: "规则类型", dataIndex: "ruleType", width: 130, render: (value: unknown) => RULE_TYPE_LABELS[String(value)] || "未知规则" }, { title: "配置范围", dataIndex: "scopeConfig", width: 220, render: (value: unknown, record: Entity) => { const scope = value as { chapterIds?: number[]; questionIds?: number[]; questionLimit?: number }; if (record.ruleType === "TRIAL") return scope.questionLimit && !scope.chapterIds?.length && !scope.questionIds?.length ? `按题量每次可试用 ${scope.questionLimit} 题` : `${scope.chapterIds?.length || 0} 个章节 / ${scope.questionIds?.length || 0} 道指定题`; return record.ruleType === "SPRINT" ? `${scope.questionIds?.length || 0} 道冲刺题` : "按规则类型配置"; } }];
  return [...base, { title: "状态", dataIndex: "status", width: 90, render: (value: unknown, record: Entity) => <StatusSwitch checked={value === "ACTIVE"} onChange={(checked) => onStatusChange?.(record, checked)} /> }, { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value: string) => formatDateTime(value) }];
}

/** Render a standard new question bank center list page. */
function GenericCenterPage({ mode }: { mode: Exclude<PageMode, "subjects"> }) {
  const config = CONFIGS[mode]; const [form] = Form.useForm(); const [searchForm] = Form.useForm(); const [items, setItems] = useState<Entity[]>([]); const [total, setTotal] = useState(0); const [page, setPage] = useState(1); const [loading, setLoading] = useState(false); const [editor, setEditor] = useState<Entity | null>(null); const [open, setOpen] = useState(false); const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [checkingDefaultBank, setCheckingDefaultBank] = useState(false);
  const defaultBankCheckRef = useRef(0);
  const [scopeBank, setScopeBank] = useState<Entity | null>(null);
  const [questionBank, setQuestionBank] = useState<Entity | null>(null);
  const load = useCallback(async (nextPage = page) => { setLoading(true); try { const data = await newQuestionBankApi.list<Entity>(config.resource, { ...searchForm.getFieldsValue(), page: nextPage, pageSize: 10 }); setItems(data.items); setTotal(data.total); setPage(nextPage); } catch (error) { message.error(error instanceof Error ? error.message : "加载失败"); } finally { setLoading(false); } }, [config.resource, page, searchForm]);
  useEffect(() => { void load(1); }, [load]);
  useEffect(() => { if (mode === "banks") void fetchCertificateOptions().then(setCertificates).catch(() => message.error("加载证书失败")); }, [mode]);
  const handleCertificateChange = useCallback(async (certificateId: number) => {
    if (mode !== "banks") return;
    const certificate = certificates.find((item) => item.id === certificateId);
    if (!certificate) return;
    form.setFieldsValue({ bankName: `${certificate.certificateName}题库`, bankType: "MIXED", isDefault: false });
    const requestId = defaultBankCheckRef.current + 1;
    defaultBankCheckRef.current = requestId;
    setCheckingDefaultBank(true);
    try {
      const data = await newQuestionBankApi.list<Entity>("banks", { certificateId, page: 1, pageSize: 100 });
      if (defaultBankCheckRef.current !== requestId) return;
      const hasDefaultBank = data.items.some((item) => item.id !== editor?.id && Boolean(item.isDefault));
      form.setFieldValue("isDefault", !hasDefaultBank);
    } catch (error) {
      if (defaultBankCheckRef.current === requestId) {
        form.setFieldValue("isDefault", false);
        message.error(error instanceof Error ? error.message : "检查默认题库失败，请手动确认");
      }
    } finally {
      if (defaultBankCheckRef.current === requestId) setCheckingDefaultBank(false);
    }
  }, [certificates, editor?.id, form, mode]);
  const openEditor = useCallback(async (record: Entity) => {
    try {
      const detail = mode === "questions" ? await newQuestionBankApi.getQuestion(record.id) : mode === "banks" ? await newQuestionBankApi.getBank(record.id) : record;
      setEditor(detail);
      form.setFieldsValue({ ...detail, ...(detail.scopeConfig as Record<string, unknown> || {}) });
      setOpen(true);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载详情失败");
    }
  }, [form, mode]);
  const updateStatus = useCallback(async (record: Entity, checked: boolean) => {
    try {
      const detail = mode === "questions" ? await newQuestionBankApi.getQuestion(record.id) : mode === "banks" ? await newQuestionBankApi.getBank(record.id) : record;
      await newQuestionBankApi.update(config.resource, record.id, { ...detail, status: checked ? "ACTIVE" : "DISABLED" });
      message.success(checked ? "已启用" : "已停用");
      await load(page);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "状态更新失败");
    }
  }, [config.resource, load, mode, page]);
  const columns = useMemo(() => [...getColumns(mode, (record, checked) => { void updateStatus(record, checked); }), { title: "操作", key: "actions", width: mode === "banks" ? 300 : 150, render: (_: unknown, record: Entity) => <div className="prototype-table-actions">{mode === "banks" ? <><Button size="small" color="default" variant="filled" onClick={(event) => { event.stopPropagation(); setQuestionBank(record); }}>题目详情</Button><Button size="small" color="default" variant="filled" onClick={(event) => { event.stopPropagation(); setScopeBank(record); }}>配置</Button></> : null}<ActionButtons onEdit={() => void openEditor(record)} onDelete={() => Modal.confirm({ title: "确认删除", content: "删除后不可恢复，确认继续吗？", okButtonProps: { danger: true }, onOk: async () => { await newQuestionBankApi.remove(config.resource, record.id); message.success("已删除"); void load(1); } })} /></div> }], [load, mode, openEditor, updateStatus]);
  const save = async () => {
    try {
      const values = await form.validateFields();
      if (mode === "questions") {
        values.options = (values.options || []).map((option: Record<string, unknown>, index: number) => ({ optionKey: String(option.optionKey || String.fromCharCode(65 + index)), optionContent: String(option.optionContent || ""), isCorrect: Boolean(option.isCorrect), sort: Number(option.sort ?? index) }));
      }
      if (mode === "rules") {
        values.scopeConfig = ["TRIAL", "SPRINT"].includes(values.ruleType) ? { chapterIds: values.chapterIds || [], questionIds: values.ruleType === "TRIAL" ? values.questionIds || [] : [] } : {};
        delete values.chapterIds;
        delete values.questionIds;
      }
      values.status ??= "ACTIVE";
      const payload = mode === "banks" && editor
        ? { ...values, subjectIds: editor.subjectIds ?? [], chapterIds: editor.chapterIds ?? [] }
        : values;
      await (editor ? newQuestionBankApi.update(config.resource, editor.id, payload) : newQuestionBankApi.create(config.resource, payload));
      message.success(editor ? "已保存" : "已新增");
      setOpen(false);
      void load(editor ? page : 1);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    }
  };
  const createLabel = mode === "banks" ? "创建题库" : mode === "questions" ? "创建题目" : "新增";
  return <div className="prototype-page-shell"><PageHeader title={config.title} /><div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-3"><div className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-sm"><div className="text-2xl font-semibold text-slate-900">{total}</div><div className="mt-1 text-sm text-slate-500">{config.title}总数</div></div></div><div className="mb-4 flex gap-2 rounded-[8px] bg-white p-3"><Button type="primary" icon={<Plus size={16} />} onClick={() => { setEditor(null); form.resetFields(); form.setFieldsValue({ status: "ACTIVE", bankType: mode === "banks" ? "MIXED" : undefined, questionType: mode === "questions" ? "SINGLE" : undefined, sort: 0, isDefault: false, options: mode === "questions" ? [{ optionKey: "A", sort: 0, isCorrect: false }, { optionKey: "B", sort: 1, isCorrect: false }] : undefined }); setOpen(true); }}>{createLabel}</Button><Button icon={<RefreshCw size={16} />} onClick={() => void load()}>刷新</Button></div><div className="prototype-filter-card"><Form form={searchForm} layout="inline" onFinish={() => void load(1)}><Form.Item name="keyword"><Input allowClear placeholder="请输入关键词" onPressEnter={() => void load(1)} /></Form.Item>{mode === "banks" && <Form.Item name="status"><Select allowClear placeholder="全部状态" options={STATUS_OPTIONS} className="w-32" /></Form.Item>}<Space><Button htmlType="submit" type="primary" icon={<Search size={16} />}>查询</Button><Button onClick={() => { searchForm.resetFields(); void load(1); }}>重置</Button></Space></Form></div><div className="mb-4 flex items-center justify-between rounded-[8px] bg-white px-4 py-3"><span className="text-sm text-slate-500">创建时间</span><span className="text-sm text-slate-400">全部</span></div><DataTable<Entity> rowKey="id" loading={loading} columns={columns} dataSource={items} pagination={{ current: page, pageSize: 10, total, showSizeChanger: false, onChange: (next) => void load(next) }} /><Modal destroyOnHidden open={open} title={`${editor ? "编辑" : "新增"}${config.title.replace("列表", "")}`} onCancel={() => setOpen(false)} onOk={() => void save()} width={mode === "rules" ? 980 : 640}><Form form={form} layout="vertical">{mode === "questions" ? <QuestionDimensionFields form={form} /> : null}{mode === "rules" ? <div className="grid grid-cols-1 gap-3 md:grid-cols-2"><Form.Item name="bankId" label="题库" rules={[{ required: true, message: "请选择题库" }]}><RuleBankSelector /></Form.Item><Form.Item name="ruleType" label="规则类型" rules={[{ required: true, message: "请选择规则类型" }]}><Select options={CONFIGS.rules.fields[0].options} /></Form.Item></div> : null}{mode === "banks" ? <><Form.Item name="certificateId" label="适用证书" rules={[{ required: true, message: "请选择适用证书" }]}><Select showSearch optionFilterProp="label" options={certificates.map((item) => ({ value: item.id, label: item.certificateName }))} placeholder="请选择题库归属证书" onChange={(value: number) => void handleCertificateChange(value)} /></Form.Item><Form.Item name="isDefault" label="默认题库" valuePropName="checked"><Switch loading={checkingDefaultBank} checkedChildren="是" unCheckedChildren="否" /></Form.Item></> : null}{config.fields.filter((field) => mode !== "rules" || field.name !== "ruleType").map((field) => <Form.Item key={field.name} name={field.name} label={field.label} rules={field.required ? [{ required: true, message: `请填写${field.label}` }] : undefined}>{field.type === "select" ? <Select options={field.options} /> : field.type === "number" ? <InputNumber className="w-full" /> : field.type === "textarea" ? <Input.TextArea rows={field.name === "title" ? 5 : 3} /> : field.name === "bankName" && mode === "banks" ? <Input placeholder="选择适用证书后自动生成" /> : <Input />}</Form.Item>)}{mode === "rules" ? <TrialScopeFields form={form} /> : null}{mode === "questions" ? <QuestionOptionFields /> : null}<Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} /></Form.Item></Form></Modal><BankScopeModal bank={scopeBank} open={Boolean(scopeBank)} onClose={() => { setScopeBank(null); void load(); }} /><BankQuestionDrawer bank={questionBank} open={Boolean(questionBank)} onClose={() => setQuestionBank(null)} /></div>;
}

/** Select the page layout for each new question bank center menu. */
function NewQuestionBankCenterPage({ mode }: { mode: PageMode }) {
  return mode === "subjects" ? <SubjectChapterPage /> : mode === "questions" ? <QuestionManager /> : <GenericCenterPage mode={mode} />;
}

export default NewQuestionBankCenterPage;






