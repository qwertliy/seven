import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createExamPaper,
  deleteExamPaper,
  fetchExamPaperDetail,
  fetchExamPapers,
  fetchQuestionBankTree,
  type ExamPaperItem,
  type ExamPaperPayload,
  type ExamPaperQuestionPayload,
  type QuestionBankTreeItem,
  updateExamPaper,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  bankId?: number;
  status?: "DRAFT" | "ACTIVE" | "DISABLED";
  paperType?: "FIXED";
};

type ExamPaperFormValues = {
  paperName?: string;
  paperType?: "FIXED";
  bankId?: number;
  ruleId?: number;
  totalScore?: number;
  passScore?: number;
  examDurationSeconds?: number;
  status?: "DRAFT" | "ACTIVE" | "DISABLED";
  questions?: ExamPaperQuestionPayload[];
};

const PAPER_TYPE_LABELS = {
  FIXED: "固定组卷",
  RANDOM_SNAPSHOT: "随机组卷",
};

const PAPER_STATUS_LABELS = {
  DRAFT: "草稿",
  ACTIVE: "已发布",
  DISABLED: "已停用",
};

function statusTag(status: "DRAFT" | "ACTIVE" | "DISABLED") {
  const variant = status === "ACTIVE" ? "success" : status === "DRAFT" ? "warning" : "danger";
  return <StatusTag variant={variant} label={PAPER_STATUS_LABELS[status]} />;
}

function paperTypeTag(paperType: "FIXED" | "RANDOM_SNAPSHOT") {
  return <StatusTag variant="info" label={PAPER_TYPE_LABELS[paperType]} />;
}

function flattenTree(tree: QuestionBankTreeItem[]) {
  return tree.map((bank) => ({
    label: bank.bankName,
    value: bank.id,
  }));
}

function buildPayload(values: ExamPaperFormValues): ExamPaperPayload {
  return {
    paperName: values.paperName?.trim() ?? "",
    paperType: values.paperType ?? "FIXED",
    bankId: values.bankId ?? 0,
    ruleId: values.ruleId,
    totalScore: values.totalScore,
    passScore: values.passScore,
    examDurationSeconds: values.examDurationSeconds,
    status: values.status ?? "DRAFT",
    questions: values.questions ?? [],
  };
}

function PaperFormModal({
  open,
  tree,
  initialValue,
  onClose,
  onSaved,
}: {
  open: boolean;
  tree: QuestionBankTreeItem[];
  initialValue?: ExamPaperItem | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<ExamPaperFormValues>();
  const [saving, setSaving] = useState(false);
  const bankOptions = useMemo(() => flattenTree(tree), [tree]);

  useEffect(() => {
    if (!open) return;
    if (initialValue) {
      form.setFieldsValue({
        paperName: initialValue.paperName,
        paperType: "FIXED",
        bankId: initialValue.bankId,
        ruleId: initialValue.ruleId,
        totalScore: initialValue.totalScore,
        passScore: initialValue.passScore,
        examDurationSeconds: initialValue.examDurationSeconds,
        status: initialValue.status,
        questions: initialValue.questions.map((item) => ({
          questionId: item.questionId,
          questionType: item.questionType,
          score: item.score,
          sort: item.sort,
          remark: item.remark,
        })),
      });
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      paperType: "FIXED",
      status: "DRAFT",
      questions: [],
    });
  }, [form, initialValue, open]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = buildPayload(values);
      if (initialValue) {
        await updateExamPaper(initialValue.id, payload);
        message.success("试卷已更新");
        onSaved();
      } else {
        await createExamPaper(payload);
        message.success("试卷已创建");
        onSaved();
      }
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open={open}
      width={920}
      title={initialValue ? "编辑试卷" : "新增试卷"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={initialValue ? "education:exam-paper:update" : "education:exam-paper:create"}>
            <Button type="primary" loading={saving} onClick={() => void handleSubmit()}>
              保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form form={form} layout="vertical">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="paperName" label="试卷名称" rules={[{ required: true, message: "请输入试卷名称" }, { max: 200 }]}>
            <Input placeholder="请输入试卷名称" />
          </Form.Item>
          <Form.Item name="paperType" label="试卷类型" rules={[{ required: true, message: "请选择试卷类型" }]}>
            <Select
              options={[
                { label: "固定组卷", value: "FIXED" },
              ]}
              searchMode="off"
            />
          </Form.Item>
          <Form.Item name="bankId" label="所属题库" rules={[{ required: true, message: "请选择题库" }]}>
            <Select options={bankOptions} searchMode="local" />
          </Form.Item>
          <Form.Item name="ruleId" label="组卷规则ID">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Form.Item name="totalScore" label="总分">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="passScore" label="及格分">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="examDurationSeconds" label="考试时长（秒）">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
        </div>
        <Form.Item name="status" label="状态">
          <Select
            options={[
              { label: "草稿", value: "DRAFT" },
              { label: "已发布", value: "ACTIVE" },
              { label: "已停用", value: "DISABLED" },
            ]}
            searchMode="off"
          />
        </Form.Item>
        <Form.List name="questions">
          {(fields, { add, remove }) => (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium text-slate-700">试卷题目</div>
                <PermissionControl permission={initialValue ? "education:exam-paper:update" : "education:exam-paper:create"}>
                  <Button size="small" icon={<PlusOutlined />} onClick={() => add({ score: 1, sort: fields.length })}>
                    添加题目
                  </Button>
                </PermissionControl>
              </div>
              {fields.map((field) => (
                <div key={field.key} className="grid grid-cols-12 gap-2 rounded border border-slate-200 p-3">
                  <Form.Item className="col-span-3 mb-0" name={[field.name, "questionId"]} label="题目ID" rules={[{ required: true, message: "请输入题目ID" }]}>
                    <InputNumber className="w-full" min={1} />
                  </Form.Item>
                  <Form.Item className="col-span-3 mb-0" name={[field.name, "questionType"]} label="题型" rules={[{ required: true, message: "请选择题型" }]}>
                    <Select
                      options={[
                        { label: "单选题", value: "SINGLE" },
                        { label: "多选题", value: "MULTIPLE" },
                        { label: "判断题", value: "JUDGE" },
                        { label: "问答题", value: "ANSWER" },
                      ]}
                      searchMode="off"
                    />
                  </Form.Item>
                  <Form.Item className="col-span-2 mb-0" name={[field.name, "score"]} label="分值">
                    <InputNumber className="w-full" min={0} />
                  </Form.Item>
                  <Form.Item className="col-span-2 mb-0" name={[field.name, "sort"]} label="排序">
                    <InputNumber className="w-full" min={0} />
                  </Form.Item>
                  <div className="col-span-2 flex items-end justify-end">
                    <PermissionControl permission={initialValue ? "education:exam-paper:update" : "education:exam-paper:create"}>
                      <Button danger type="text" onClick={() => remove(field.name)}>
                        删除
                      </Button>
                    </PermissionControl>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Form.List>
      </Form>
    </Modal>
  );
}

/** Render the education exam paper management page. */
function ExamPaperPage() {
  const [form] = Form.useForm<FilterValues>();
  const [tree, setTree] = useState<QuestionBankTreeItem[]>([]);
  const [items, setItems] = useState<ExamPaperItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ExamPaperItem | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailItem, setDetailItem] = useState<ExamPaperItem | null>(null);

  const bankOptions = useMemo(() => flattenTree(tree), [tree]);

  async function loadTree() {
    try {
      setTree(await fetchQuestionBankTree());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库结构加载失败");
    }
  }

  async function loadItems(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchExamPapers({
        keyword: values.keyword?.trim(),
        bankId: values.bankId,
        status: values.status,
        paperType: "FIXED",
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "试卷列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTree();
    void loadItems(1, 10);
  }, []);

  const columns = useMemo<TableColumnsType<ExamPaperItem>>(
    () => [
      {
        title: "试卷名称",
        dataIndex: "paperName",
        width: 280,
        render: (value, record) => (
          <div className="max-w-[280px]">
            <div className="truncate font-medium text-slate-800">{value}</div>
            <div className="mt-1 text-xs text-slate-500">{record.bankName || "-"}</div>
          </div>
        ),
      },
      { title: "试卷类型", dataIndex: "paperType", width: 120, render: (value) => paperTypeTag(value) },
      { title: "题目数量", dataIndex: "questions", width: 90, render: (_, record) => record.questions.length },
      { title: "总分", dataIndex: "totalScore", width: 90, render: (value) => value },
      { title: "及格分", dataIndex: "passScore", width: 90, render: (value) => value },
      { title: "考试时长", dataIndex: "examDurationSeconds", width: 120, render: (value) => `${Math.round((value || 0) / 60)} 分钟` },
      { title: "状态", dataIndex: "status", width: 100, render: (value) => statusTag(value) },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 180,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () => {
                try {
                  setDetailItem(await fetchExamPaperDetail(record.id));
                  setDetailOpen(true);
                } catch (error) {
                  message.error(error instanceof Error ? error.message : "加载详情失败");
                }
              }}
            >
              详情
            </Button>
            <PermissionControl permission="education:exam-paper:update">
              <Button size="small" color="default" variant="filled" onClick={() => { setEditingItem(record); setEditorOpen(true); }}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:exam-paper:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  Modal.confirm({
                    title: "删除试卷",
                    content: `确认删除试卷「${record.paperName}」吗？`,
                    okText: "删除",
                    okButtonProps: { danger: true },
                    cancelText: "取消",
                    onOk: async () => {
                      await deleteExamPaper(record.id);
                      message.success("试卷已删除");
                      void loadItems();
                    },
                  });
                }}
              >
                删除
              </Button>
            </PermissionControl>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="试卷管理"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void loadItems()} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:exam-paper:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingItem(null); setEditorOpen(true); }}>
                新增试卷
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => void loadItems(1, pageSize)}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="试卷名称" allowClear />
            </Form.Item>
            <Form.Item name="bankId" label="所属题库">
              <Select options={bankOptions} placeholder="全部题库" searchMode="local" allowClear />
            </Form.Item>
            <Form.Item name="paperType" label="试卷类型">
              <Select
                options={[
                  { label: "固定组卷", value: "FIXED" },
                ]}
                placeholder="固定组卷"
                searchMode="off"
                allowClear
              />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select
                options={[
                  { label: "草稿", value: "DRAFT" },
                  { label: "已发布", value: "ACTIVE" },
                  { label: "已停用", value: "DISABLED" },
                ]}
                placeholder="全部状态"
                searchMode="off"
                allowClear
              />
            </Form.Item>
          </div>
          <div className="flex justify-end gap-2">
            <Button icon={<SearchOutlined />} type="primary" onClick={() => void loadItems(1, 10)}>
              查询
            </Button>
            <Button
              onClick={() => {
                form.resetFields();
                void loadItems(1, 10);
              }}
            >
              重置
            </Button>
          </div>
        </Form>
      </div>

      <DataTable<ExamPaperItem>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          pageSizeOptions: [10, 20, 50],
          onChange: (nextPage, nextPageSize) => void loadItems(nextPage, nextPageSize),
        }}
      />

      <Drawer
        open={detailOpen}
        title="试卷详情"
        width={720}
        onClose={() => setDetailOpen(false)}
      >
        {detailItem ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <div><div className="text-slate-500">试卷名称</div><div>{detailItem.paperName}</div></div>
              <div><div className="text-slate-500">所属题库</div><div>{detailItem.bankName || "-"}</div></div>
              <div><div className="text-slate-500">试卷类型</div><div>{PAPER_TYPE_LABELS[detailItem.paperType]}</div></div>
              <div><div className="text-slate-500">状态</div><div>{PAPER_STATUS_LABELS[detailItem.status]}</div></div>
              <div><div className="text-slate-500">总分</div><div>{detailItem.totalScore}</div></div>
              <div><div className="text-slate-500">及格分</div><div>{detailItem.passScore}</div></div>
            </div>
            <div>
              <div className="text-slate-500">题目列表</div>
              <div className="mt-2 space-y-2">
                {detailItem.questions.length ? detailItem.questions.map((item) => (
                  <div key={item.id} className="rounded border border-slate-200 px-3 py-2">
                    {item.sort + 1}. 题目ID {item.questionId} / {item.questionType} / {item.score}分
                  </div>
                )) : <div className="text-slate-400">暂无题目</div>}
              </div>
            </div>
            <div className="text-slate-500">更新时间：{formatDateTime(detailItem.updatedAt)}</div>
          </div>
        ) : null}
      </Drawer>

      <PaperFormModal
        open={editorOpen}
        tree={tree}
        initialValue={editingItem}
        onClose={() => setEditorOpen(false)}
        onSaved={() => {
          setEditorOpen(false);
          setEditingItem(null);
          void loadItems();
          void loadTree();
        }}
      />
    </div>
  );
}

export default ExamPaperPage;
