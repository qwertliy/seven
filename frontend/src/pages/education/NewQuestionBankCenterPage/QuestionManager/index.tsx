import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Form, Input, Modal, Space, Switch, Tag, message } from "antd";
import { Pencil, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import { newQuestionBankApi, type Entity } from "@/api/newQuestionBank";
import { formatDateTime } from "@/utils/date";
import QuestionFormModal from "../QuestionFormModal";

const QUESTION_TYPE_LABELS: Record<string, string> = { SINGLE: "单选题", MULTIPLE: "多选题", JUDGE: "判断题", ANSWER: "简答题" };
const QUESTION_TYPE_TAG_STYLES: Record<string, string> = {
  SINGLE: "border-blue-200 bg-blue-50 text-blue-700",
  MULTIPLE: "border-amber-200 bg-amber-50 text-amber-700",
  JUDGE: "border-emerald-200 bg-emerald-50 text-emerald-700",
  ANSWER: "border-violet-200 bg-violet-50 text-violet-700",
};

/** Manage new-system questions and use the shared practice-style editor modal. */
function QuestionManager() {
  const [searchForm] = Form.useForm();
  const [items, setItems] = useState<Entity[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [editor, setEditor] = useState<Entity | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);

  const load = useCallback(async (nextPage = page) => {
    setLoading(true);
    try {
      const data = await newQuestionBankApi.list<Entity>("questions", { ...searchForm.getFieldsValue(), page: nextPage, pageSize: 10 });
      setItems(data.items);
      setTotal(data.total);
      setPage(nextPage);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载题目失败");
    } finally {
      setLoading(false);
    }
  }, [page, searchForm]);

  useEffect(() => { void load(1); }, [load]);

  const openEditor = async (item?: Entity) => {
    try {
      setEditor(item ? await newQuestionBankApi.getQuestion(item.id) : null);
      setEditorOpen(true);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载题目详情失败");
    }
  };

  const updateQuestion = async (item: Entity, patch: Record<string, unknown>, successMessage: string) => {
    try {
      const detail = await newQuestionBankApi.getQuestion(item.id);
      await newQuestionBankApi.update("questions", item.id, { ...detail, ...patch });
      message.success(successMessage);
      await load(page);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "更新题目失败");
    }
  };

  const columns = useMemo(() => [
    { title: "题目内容", dataIndex: "title", width: 360, render: (value: string, item: Entity) => <div className="min-w-0"><div className="line-clamp-2 font-medium text-slate-800">{value}</div><div className="mt-1 truncate text-xs text-slate-500">正确答案：{String(item.correctAnswer || "未设置")}</div><div className="mt-1 flex items-center gap-2 text-xs text-slate-400">{item.analysis ? <span>已填写解析</span> : <span>未填写解析</span>}{item.coverUrl ? <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-500">含图片</span> : null}</div></div> },
    { title: "科目 / 章节", width: 220, render: (_: unknown, item: Entity) => <div className="min-w-0"><div className="truncate font-medium text-slate-800">{String(item.subjectName || "-")}</div><div className="mt-1 truncate text-xs text-slate-400">{String(item.chapterName || "未归属章节")}</div></div> },
    { title: "题型", dataIndex: "questionType", width: 104, render: (value: unknown) => <Tag className={`m-0 rounded-full px-2 py-0.5 text-xs ${QUESTION_TYPE_TAG_STYLES[String(value)] || "border-slate-200 bg-slate-50 text-slate-600"}`}>{QUESTION_TYPE_LABELS[String(value)] || "未知题型"}</Tag> },
    { title: "分值", dataIndex: "score", width: 82, render: (value: unknown) => value ?? "-" },
    { title: "难度", dataIndex: "difficulty", width: 82, render: (value: unknown) => value ? `${value} 级` : "-" },
    { title: "练习次数", dataIndex: "practiceCount", width: 96, render: (value: unknown) => value ?? 0 },
    { title: "正确率", dataIndex: "correctRate", width: 88, render: (value: unknown) => value === null || value === undefined ? "-" : `${value}%` },
    { title: "冲刺标记", dataIndex: "isSprint", width: 132, render: (value: unknown, item: Entity) => <Switch checked={Boolean(value)} checkedChildren="已标记" unCheckedChildren="未标记" onChange={(checked) => void updateQuestion(item, { isSprint: checked }, checked ? "已标记为冲刺题" : "已取消冲刺题标记")} /> },
    { title: "模拟考试标记", dataIndex: "isExamEnabled", width: 148, render: (value: unknown, item: Entity) => <Switch checked={Boolean(value)} checkedChildren="已标记" unCheckedChildren="未标记" onChange={(checked) => void updateQuestion(item, { isExamEnabled: checked }, checked ? "已标记为模拟考试可用" : "已取消模拟考试标记")} /> },
    { title: "状态", dataIndex: "status", width: 110, render: (value: unknown, item: Entity) => <Switch checked={value === "ACTIVE"} checkedChildren="启用" unCheckedChildren="停用" onChange={(checked) => void updateQuestion(item, { status: checked ? "ACTIVE" : "DISABLED" }, checked ? "已启用" : "已停用")} /> },
    { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value: string) => formatDateTime(value) },
    { title: "操作", key: "actions", width: 154, fixed: "right" as const, render: (_: unknown, item: Entity) => <div className="prototype-table-actions"><Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={() => void openEditor(item)}>编辑</Button><Button size="small" color="danger" variant="filled" icon={<Trash2 size={14} />} onClick={() => Modal.confirm({ title: "确认删除", content: `确认删除题目「${String(item.title)}」吗？`, okText: "删除", cancelText: "取消", okButtonProps: { danger: true }, onOk: async () => { await newQuestionBankApi.remove("questions", item.id); message.success("已删除"); void load(1); } })}>删除</Button></div> },
  ], [load, page]);

  return <div className="prototype-page-shell">
    <PageHeader title="题目管理" />
    <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-3"><div className="rounded-[8px] border border-slate-200 bg-white px-4 py-4 shadow-sm"><div className="text-2xl font-semibold text-slate-900">{total}</div><div className="mt-1 text-sm text-slate-500">题目管理总数</div></div></div>
    <div className="mb-4 flex gap-2 rounded-[8px] bg-white p-3"><Button type="primary" icon={<Plus size={16} />} onClick={() => void openEditor()}>创建题目</Button><Button icon={<RefreshCw size={16} />} onClick={() => void load()}>刷新</Button></div>
    <div className="prototype-filter-card"><Form form={searchForm} layout="inline" onFinish={() => void load(1)}><Form.Item name="keyword"><Input allowClear placeholder="请输入关键词" onPressEnter={() => void load(1)} /></Form.Item><Space><Button htmlType="submit" type="primary" icon={<Search size={16} />}>查询</Button><Button onClick={() => { searchForm.resetFields(); void load(1); }}>重置</Button></Space></Form></div>
    <div className="mb-4 flex items-center justify-between rounded-[8px] bg-white px-4 py-3"><span className="text-sm text-slate-500">创建时间</span><span className="text-sm text-slate-400">全部</span></div>
    <DataTable<Entity> rowKey="id" loading={loading} columns={columns} dataSource={items} pagination={{ current: page, pageSize: 10, total, showSizeChanger: false, onChange: (next) => void load(next) }} />
    <QuestionFormModal open={editorOpen} initialValue={editor} onClose={() => setEditorOpen(false)} onSaved={() => { setEditorOpen(false); setEditor(null); void load(editor ? page : 1); }} />
  </div>;
}

export default QuestionManager;
