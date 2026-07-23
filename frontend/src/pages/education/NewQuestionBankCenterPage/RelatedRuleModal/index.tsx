import { Button, Empty, Form, Input, InputNumber, Modal, Select, Switch, Tag, message } from "antd";
import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import type { Entity } from "@/api/newQuestionBank";
import { newQuestionBankApi } from "@/api/newQuestionBank";

type RelatedRuleModalProps = {
  open: boolean;
  bankId: number;
  form: ReturnType<typeof Form.useForm>[0];
  chapters: Entity[];
  questions: Entity[];
  selectedChapterIds: number[];
  onClose: () => void;
  onMarked: (draft: RelatedRuleDraft) => void;
};

export type RelatedRuleDraft = { trialRuleId?: number; trialRemoved?: boolean; trialEnabled: boolean; trialMode: "MANUAL" | "COUNT"; trialChapterIds: number[]; trialQuestionIds: number[]; questionLimit?: number; sprintRuleId?: number; sprintRemoved?: boolean; sprintEnabled: boolean; sprintQuestionIds: number[] };

/** Edit related-rule draft fields without persisting them before the parent configuration is confirmed. */
function RelatedRuleModal({ open, bankId, form, chapters, questions, selectedChapterIds, onClose, onMarked }: RelatedRuleModalProps) {
  const [ruleTypes, setRuleTypes] = useState<string[]>([]);
  const [addRuleOpen, setAddRuleOpen] = useState(false);
  const [ruleTypeToAdd, setRuleTypeToAdd] = useState<string>();
  const trialEnabled = Form.useWatch("trialEnabled", form) as boolean | undefined;
  const sprintEnabled = Form.useWatch("sprintEnabled", form) as boolean | undefined;
  const trialChapterIds = (Form.useWatch("trialChapterIds", form) as number[] | undefined) || [];
  const trialQuestionIds = (Form.useWatch("trialQuestionIds", form) as number[] | undefined) || [];
  const trialMode = (Form.useWatch("trialMode", form) as "MANUAL" | "COUNT" | undefined) || "COUNT";
  const sprintQuestionIds = (Form.useWatch("sprintQuestionIds", form) as number[] | undefined) || [];
  useEffect(() => {
    if (!open) return;
    setRuleTypes([...(form.getFieldValue("trialRuleId") ? ["TRIAL"] : []), ...(form.getFieldValue("sprintRuleId") ? ["SPRINT"] : [])]);
  }, [form, open]);
  const scopedChapters = chapters.filter((chapter) => selectedChapterIds.includes(chapter.id));
  const scopedQuestions = questions.filter((question) => selectedChapterIds.includes(Number(question.chapterId)));
  const toggle = (field: string, id: number) => {
    const current = (form.getFieldValue(field) || []) as number[];
    form.setFieldValue(field, current.includes(id) ? current.filter((item) => item !== id) : [...current, id]);
  };
  const saveRule = async () => {
    try {
      const bank = await newQuestionBankApi.getBank(bankId);
      // Rules can only reference chapters that are already bound to this bank.
      // Synchronize the current configuration scope before validating rule items.
      await newQuestionBankApi.update("banks", bankId, {
        bankName: bank.bankName,
        bankType: bank.bankType,
        status: bank.status,
        remark: bank.remark,
        subjectIds: ((form.getFieldValue("subjectIds") || []) as Array<number | string>).map(Number),
        chapterIds: selectedChapterIds.map(Number),
      });
      const trialRuleId = form.getFieldValue("trialRuleId") as number | undefined;
      const sprintRuleId = form.getFieldValue("sprintRuleId") as number | undefined;
      const trialPayload = { bankId, ruleType: "TRIAL", ruleName: "试用规则", status: trialEnabled ? "ACTIVE" : "DISABLED", scopeConfig: { chapterIds: trialChapterIds.map(Number), questionIds: trialQuestionIds.map(Number), questionLimit: form.getFieldValue("questionLimit") || 10 } };
      const sprintPayload = { bankId, ruleType: "SPRINT", ruleName: "冲刺规则", status: sprintEnabled ? "ACTIVE" : "DISABLED", scopeConfig: { questionIds: sprintQuestionIds.map(Number) } };
      if (hasTrialRule && !form.getFieldValue("trialRemoved")) { if (trialRuleId) await newQuestionBankApi.update("rules", trialRuleId, trialPayload); else { const created = await newQuestionBankApi.create<Entity>("rules", trialPayload); form.setFieldValue("trialRuleId", created.id); } } else if (trialRuleId && form.getFieldValue("trialRemoved")) { await newQuestionBankApi.remove("rules", trialRuleId); form.setFieldValue("trialRuleId", undefined); }
      if (hasSprintRule && !form.getFieldValue("sprintRemoved")) { if (sprintRuleId) await newQuestionBankApi.update("rules", sprintRuleId, sprintPayload); else { const created = await newQuestionBankApi.create<Entity>("rules", sprintPayload); form.setFieldValue("sprintRuleId", created.id); } } else if (sprintRuleId && form.getFieldValue("sprintRemoved")) { await newQuestionBankApi.remove("rules", sprintRuleId); form.setFieldValue("sprintRuleId", undefined); }
      onMarked({ trialRuleId: form.getFieldValue("trialRuleId"), trialRemoved: !hasTrialRule, trialEnabled: Boolean(form.getFieldValue("trialEnabled")), trialMode: form.getFieldValue("trialMode") || "COUNT", trialChapterIds, trialQuestionIds, questionLimit: form.getFieldValue("questionLimit") || 10, sprintRuleId: form.getFieldValue("sprintRuleId"), sprintRemoved: !hasSprintRule, sprintEnabled: Boolean(form.getFieldValue("sprintEnabled")), sprintQuestionIds });
      onClose();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "保存规则失败");
    }
  };
  const addRule = () => {
    if (!ruleTypeToAdd || ruleTypes.includes(ruleTypeToAdd)) return;
    setRuleTypes((current) => [...current, ruleTypeToAdd]);
    if (ruleTypeToAdd === "TRIAL") {
      form.setFieldsValue({ trialRuleId: undefined, trialRemoved: false, trialEnabled: true, trialMode: "COUNT", trialChapterIds: [], trialQuestionIds: [], questionLimit: 10 });
    } else {
      form.setFieldsValue({ sprintRuleId: undefined, sprintRemoved: false, sprintEnabled: true, sprintQuestionIds: questions.filter((question) => selectedChapterIds.includes(Number(question.chapterId)) && question.isSprint).map((question) => question.id) });
    }
    setAddRuleOpen(false);
    setRuleTypeToAdd(undefined);
  };
  const removeRule = (ruleType: "TRIAL" | "SPRINT") => {
    const field = ruleType === "TRIAL" ? "trialRuleId" : "sprintRuleId";
    const ruleId = form.getFieldValue(field);
    form.setFieldsValue(ruleType === "TRIAL" ? { trialRuleId: ruleId, trialRemoved: true, trialEnabled: false, trialChapterIds: [], trialQuestionIds: [], questionLimit: undefined } : { sprintRuleId: ruleId, sprintRemoved: true, sprintEnabled: false, sprintQuestionIds: [] });
    setRuleTypes((current) => current.filter((type) => type !== ruleType));
  };
  const hasTrialRule = ruleTypes.includes("TRIAL");
  const hasSprintRule = ruleTypes.includes("SPRINT");

  return <Modal destroyOnHidden open={open} title="相关规则配置" width={980} onCancel={onClose} footer={<div className="flex justify-end"><Button type="primary" onClick={saveRule}>保存规则</Button></div>}>
    <Form form={form} layout="vertical"><Form.Item name="trialRuleId" hidden><Input /></Form.Item><Form.Item name="trialChapterIds" hidden><Input /></Form.Item><Form.Item name="trialQuestionIds" hidden><Input /></Form.Item><Form.Item name="sprintRuleId" hidden><Input /></Form.Item><Form.Item name="sprintQuestionIds" hidden><Input /></Form.Item>
      {hasTrialRule ? <section className="overflow-hidden rounded-[8px] border border-slate-200"><div className="flex items-start justify-between gap-4 border-b border-slate-100 px-4 py-3"><div><div className="font-semibold text-slate-800">试用规则</div><div className="mt-1 text-xs text-slate-500">手动指定范围与按题量试用二选一。</div></div><div className="flex shrink-0 items-center gap-2"><Form.Item name="trialEnabled" valuePropName="checked" noStyle><Switch checkedChildren="启用" unCheckedChildren="停用" /></Form.Item><Button size="small" danger onClick={() => removeRule("TRIAL")}>移除</Button></div></div>{trialEnabled ? <div className="p-4"><Form.Item name="trialMode" label="试用方式" className="mb-3"><Select className="w-full max-w-xs" options={[{ label: "手动指定章节/题目", value: "MANUAL" }, { label: "按题量自动试用", value: "COUNT" }]} onChange={(value) => form.setFieldsValue(value === "COUNT" ? { trialChapterIds: [], trialQuestionIds: [] } : { questionLimit: undefined })} /></Form.Item>{trialMode === "COUNT" ? <div className="rounded bg-blue-50 p-3"><Form.Item name="questionLimit" label="每次可试用题数" className="mb-0" rules={[{ required: true, message: "请输入可试用题数" }]}><InputNumber className="w-40" min={1} /></Form.Item><div className="mt-2 text-xs text-slate-500">按题量模式不指定章节和题目，由系统从题库范围内抽取。</div></div> : <div className="max-h-[300px] space-y-3 overflow-y-auto rounded-[8px] bg-slate-50 p-3">{scopedChapters.length ? scopedChapters.map((chapter) => { const chapterQuestions = scopedQuestions.filter((question) => question.chapterId === chapter.id); const wholeChapter = trialChapterIds.includes(chapter.id); return <div key={chapter.id} className="overflow-hidden rounded-[8px] border border-slate-200 bg-white"><div className="flex items-center justify-between gap-3 px-3 py-2.5"><span className="font-medium text-slate-800">{String(chapter.chapterName)}</span><Button size="small" type={wholeChapter ? "primary" : "default"} onClick={() => toggle("trialChapterIds", chapter.id)}>{wholeChapter ? "已整章试用" : "设为整章试用"}</Button></div>{chapterQuestions.map((question) => <button key={question.id} type="button" className={`flex w-full items-center justify-between gap-3 border-t border-slate-100 px-3 py-2 text-left text-sm ${trialQuestionIds.includes(question.id) ? "bg-emerald-50" : "hover:bg-slate-50"}`} onClick={() => toggle("trialQuestionIds", question.id)}><span className="min-w-0 flex-1 truncate text-slate-600">{String(question.title)}</span><span className={`rounded px-2 py-0.5 text-xs ${trialQuestionIds.includes(question.id) ? "bg-emerald-600 text-white" : "bg-slate-100 text-slate-500"}`}>{trialQuestionIds.includes(question.id) ? "已指定" : "指定题目"}</span></button>)}</div>; }) : <Empty description="请先选择题库章节" />}</div>}</div> : <div className="px-4 py-7 text-center text-sm text-slate-400">启用后可标记试用范围。</div>}</section> : null}
      {hasSprintRule ? <section className="mt-4 overflow-hidden rounded-[8px] border border-orange-200"><div className="flex items-start justify-between gap-4 border-b border-orange-100 bg-orange-50/60 px-4 py-3"><div><div className="font-semibold text-slate-800">冲刺规则</div><div className="mt-1 text-xs text-slate-500">题目冲刺标记会自动建议，仍可手动调整。</div></div><div className="flex shrink-0 items-center gap-2"><Form.Item name="sprintEnabled" valuePropName="checked" noStyle><Switch checkedChildren="启用" unCheckedChildren="停用" /></Form.Item><Button size="small" danger onClick={() => removeRule("SPRINT")}>移除</Button></div></div>{sprintEnabled ? <div className="max-h-[300px] space-y-3 overflow-y-auto p-3">{scopedChapters.length ? scopedChapters.map((chapter) => <div key={chapter.id} className="overflow-hidden rounded-[8px] border border-slate-200"><div className="bg-slate-50 px-3 py-2 text-sm font-medium text-slate-800">{String(chapter.chapterName)}</div>{scopedQuestions.filter((question) => question.chapterId === chapter.id).map((question) => { const selected = sprintQuestionIds.includes(question.id); return <button key={question.id} type="button" className={`flex w-full items-center gap-3 border-t border-slate-100 px-3 py-2.5 text-left text-sm ${selected ? "bg-orange-50" : "hover:bg-slate-50"}`} onClick={() => toggle("sprintQuestionIds", question.id)}><span className={`flex size-5 items-center justify-center rounded border text-xs ${selected ? "border-orange-500 bg-orange-500 text-white" : "border-slate-300 text-transparent"}`}>✓</span><span className="min-w-0 flex-1 truncate text-slate-700">{String(question.title)}</span>{question.isSprint ? <Tag className="m-0 border-0 bg-orange-100 text-orange-700">题目冲刺标记</Tag> : null}</button>; })}</div>) : <Empty description="请先选择题库章节" />}</div> : <div className="px-4 py-7 text-center text-sm text-slate-400">启用后可手动标记冲刺题。</div>}</section> : null}
      {!hasTrialRule && !hasSprintRule ? <div className="rounded-[8px] border border-dashed border-slate-300 py-12 text-center"><div className="text-sm text-slate-500">当前题库暂无规则配置</div><Button className="mt-3" type="primary" icon={<Plus size={15} />} onClick={() => { setRuleTypeToAdd(undefined); setAddRuleOpen(true); }}>添加规则项</Button></div> : <Button type="dashed" icon={<Plus size={15} />} onClick={() => { setRuleTypeToAdd(undefined); setAddRuleOpen(true); }}>添加规则项</Button>}
    </Form>
    <Modal title="添加规则项" open={addRuleOpen} onCancel={() => setAddRuleOpen(false)} onOk={addRule} okText="添加"><Select className="w-full" placeholder="请选择规则类型" value={ruleTypeToAdd} onChange={setRuleTypeToAdd} options={[{ label: "试用规则", value: "TRIAL", disabled: hasTrialRule }, { label: "冲刺规则", value: "SPRINT", disabled: hasSprintRule }]} /></Modal>
  </Modal>;
}

export default RelatedRuleModal;

