import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, Empty, Radio, Select, Switch, Tag, message } from "antd";
import { BookOpen, Save } from "lucide-react";
import {
  fetchProductQuestionBankOptions,
  fetchProductQuestionBankScopes,
  replaceProductQuestionBankScopes,
  type CourseProductItem,
  type CourseProductSkuItem,
  type ProductQuestionBankOption,
  type ProductQuestionBankScope,
} from "@/api/courseProduct";
import PermissionControl from "@/components/auth/PermissionControl";
import { QUESTION_SCOPE_TYPE_LABELS } from "@/constants/product";

type DraftScope = ProductQuestionBankScope;

function defaultScope(item: CourseProductSkuItem, options: ProductQuestionBankOption[]): DraftScope {
  const bank = options.find((candidate) => candidate.isDefault) ?? options[0];
  return {
    productSkuId: item.id ?? item.skuId,
    questionBankId: bank?.id ?? 0,
    subjectScopeType: "ALL",
    subjectIds: [],
    chapterScopeType: "ALL",
    chapterIds: [],
  };
}

function scopeTypeText(value?: string) {
  return value === "SELECTED" ? "指定范围" : "全部范围";
}

function allSubjectIds(bank?: ProductQuestionBankOption) {
  return bank?.subjects.map((subject) => subject.id) ?? [];
}

function allChapterIds(bank?: ProductQuestionBankOption) {
  return bank?.chapters.map((chapter) => chapter.id) ?? [];
}

/** Configure dynamic question-bank entitlements for the product service items. */
export default function QuestionBankEntitlementPanel({
  product,
  skuItems,
}: {
  product: CourseProductItem;
  skuItems: CourseProductSkuItem[];
}) {
  const [options, setOptions] = useState<ProductQuestionBankOption[]>([]);
  const [drafts, setDrafts] = useState<Record<number, DraftScope>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const questionItems = useMemo(
    () => skuItems.filter((item) => item.category === "QUESTION_BANK"),
    [skuItems],
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([
      fetchProductQuestionBankOptions(product.certificateId),
      fetchProductQuestionBankScopes(product.id),
    ])
      .then(([bankOptions, scopes]) => {
        if (cancelled) return;
        setOptions(bankOptions);
        const saved = new Map(scopes.map((scope) => [scope.productSkuId, scope]));
        setDrafts(Object.fromEntries(questionItems.map((item) => {
          const key = item.id ?? item.skuId;
          return [key, saved.get(key) ?? defaultScope(item, bankOptions)];
        })));
      })
      .catch((error) => {
        if (!cancelled) message.error(error instanceof Error ? error.message : "题库权益加载失败");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [product.certificateId, product.id, questionItems]);

  function updateScope(productSkuId: number, patch: Partial<DraftScope>) {
    setDrafts((current) => ({
      ...current,
      [productSkuId]: { ...current[productSkuId], ...patch },
    }));
  }

  async function save() {
    if (questionItems.some((item) => !drafts[item.id ?? item.skuId]?.questionBankId)) {
      message.warning("请先为每个题库权限SKU选择题库");
      return;
    }
    setSaving(true);
    try {
      await replaceProductQuestionBankScopes(product.id, Object.values(drafts));
      message.success("题库权益已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库权益保存失败");
    } finally {
      setSaving(false);
    }
  }

  if (questionItems.length === 0) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="请先在服务项配置中添加题库权限SKU" />;
  }

  return (
    <Card
      title={<span className="inline-flex items-center gap-2"><BookOpen size={16} />题库权益</span>}
      extra={<PermissionControl permission="product:package:question-bank-scope:update"><Button type="primary" icon={<Save size={15} />} loading={saving} onClick={() => void save()}>保存题库权益</Button></PermissionControl>}
      loading={loading}
    >
      <Alert className="mb-4" type="info" showIcon message="全部科目和全部章节采用动态范围；题库新增内容后，产品权益会自动包含新增内容。" />
      <div className="space-y-4">
        {questionItems.map((item) => {
          const key = item.id ?? item.skuId;
          const draft = drafts[key];
          const bank = options.find((candidate) => candidate.id === draft?.questionBankId);
          if (!draft) return null;
          const selectedSubjectIds = draft.subjectScopeType === "ALL" ? allSubjectIds(bank) : draft.subjectIds;
          const selectedChapterIds = draft.chapterScopeType === "ALL" ? allChapterIds(bank) : draft.chapterIds;
          const subjectIdSet = new Set(selectedSubjectIds);
          const updateSubject = (subjectId: number, checked: boolean) => {
            const subjectIds = checked
              ? [...new Set([...selectedSubjectIds, subjectId])]
              : selectedSubjectIds.filter((id) => id !== subjectId);
            const chapterIds = checked
              ? draft.chapterIds
              : draft.chapterIds.filter((chapterId) => {
                const chapter = bank?.chapters.find((item) => item.id === chapterId);
                return chapter?.subjectId !== subjectId;
              });
            updateScope(key, { subjectScopeType: "SELECTED", subjectIds, chapterScopeType: draft.chapterScopeType, chapterIds });
          };
          return (
            <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-900">{item.skuName}</span>
                <Tag color={item.questionScopeType === "SPRINT" ? "orange" : "blue"}>{QUESTION_SCOPE_TYPE_LABELS[item.questionScopeType ?? "NORMAL"]}</Tag>
                <span className="text-xs text-slate-500">有效期使用产品统一有效期</span>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <label className="text-sm text-slate-700">题库版本
                  <Select className="mt-1 w-full" showSearch optionFilterProp="label" value={draft.questionBankId || undefined} options={options.map((option) => ({ value: option.id, label: `${option.bankName}（${option.bankCode}）` }))} onChange={(value) => updateScope(key, { questionBankId: value, subjectIds: [], chapterIds: [] })} placeholder="请选择题库版本" />
                </label>
                <div className="text-sm text-slate-700">题目范围
                  <div className="mt-2"><Tag color={item.questionScopeType === "SPRINT" ? "orange" : "blue"}>{QUESTION_SCOPE_TYPE_LABELS[item.questionScopeType ?? "NORMAL"]}</Tag></div>
                </div>
                <label className="text-sm text-slate-700">科目范围
                  <Radio.Group className="mt-2 block" value={draft.subjectScopeType} onChange={(event) => updateScope(key, event.target.value === "ALL" ? { subjectScopeType: "ALL", subjectIds: [] } : { subjectScopeType: "SELECTED", subjectIds: allSubjectIds(bank) })} options={[{ value: "ALL", label: "全部科目" }, { value: "SELECTED", label: "指定科目" }]} />
                  {draft.subjectScopeType === "SELECTED" ? <div className="mt-2 max-h-48 space-y-1 overflow-y-auto rounded-lg border border-slate-200 bg-white p-2">{bank?.subjects.length ? bank.subjects.map((subject) => <div key={subject.id} className="flex items-center justify-between gap-3 rounded-md px-2 py-1.5 hover:bg-slate-50"><span className="min-w-0 truncate text-slate-700">{subject.name}</span><Switch size="small" checked={subjectIdSet.has(subject.id)} checkedChildren="开放" unCheckedChildren="关闭" onChange={(checked) => updateSubject(subject.id, checked)} /></div>) : <div className="py-3 text-center text-xs text-slate-400">当前题库暂无可用科目</div>}</div> : <div className="mt-2 text-xs text-slate-500">当前题库内启用科目全部开放</div>}
                </label>
                <label className="text-sm text-slate-700">章节范围
                  <Radio.Group className="mt-2 block" value={draft.chapterScopeType} onChange={(event) => updateScope(key, event.target.value === "ALL" ? { chapterScopeType: "ALL", chapterIds: [] } : { chapterScopeType: "SELECTED", chapterIds: allChapterIds(bank) })} options={[{ value: "ALL", label: "全部章节" }, { value: "SELECTED", label: "指定章节" }]} />
                  {draft.chapterScopeType === "SELECTED" ? <div className="mt-2 max-h-56 space-y-1 overflow-y-auto rounded-lg border border-slate-200 bg-white p-2">{bank?.chapters.length ? bank.chapters.map((chapter) => { const available = draft.subjectScopeType !== "SELECTED" || subjectIdSet.has(chapter.subjectId); return <div key={chapter.id} className={`flex items-center justify-between gap-3 rounded-md px-2 py-1.5 ${available ? "hover:bg-slate-50" : "bg-slate-50"}`}><span className={`min-w-0 truncate ${available ? "text-slate-700" : "text-slate-400"}`}>{chapter.name}</span><Switch size="small" checked={selectedChapterIds.includes(chapter.id)} disabled={!available} checkedChildren="开放" unCheckedChildren="关闭" onChange={(checked) => updateScope(key, { chapterScopeType: "SELECTED", chapterIds: checked ? [...new Set([...selectedChapterIds, chapter.id])] : selectedChapterIds.filter((id) => id !== chapter.id) })} /></div>; }) : <div className="py-3 text-center text-xs text-slate-400">当前题库暂无可用章节</div>}</div> : <div className="mt-2 text-xs text-slate-500">当前题库内启用章节全部开放</div>}
                </label>
              </div>
              <div className="mt-3 text-xs text-slate-400">当前配置：{scopeTypeText(draft.subjectScopeType)} · {scopeTypeText(draft.chapterScopeType)} · {bank?.bankName ?? "未选择题库"}</div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
