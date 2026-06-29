import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Switch,
  message,
  type TableColumnsType,
} from "antd";
import {
  DeleteOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createQuestion,
  deleteQuestion,
  fetchQuestionBankTree,
  fetchQuestions,
  fetchQuestionDetail,
  type QuestionBankTreeItem,
  type QuestionItem,
  type QuestionPayload,
  type QuestionQuery,
  type QuestionType,
  updateQuestion,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = QuestionQuery;

type QuestionFormValues = {
  subjectId?: number;
  chapterId?: number;
  questionType?: QuestionType;
  title?: string;
  coverUrl?: string;
  score?: number;
  correctAnswer?: string;
  analysis?: string;
  difficulty?: number;
  isSprint?: boolean;
  isExamEnabled?: boolean;
  status?: "ACTIVE" | "DISABLED";
  options?: Array<{
    optionKey?: string;
    optionContent?: string;
    coverUrl?: string;
    sort?: number;
    isCorrect?: boolean;
  }>;
};

const QUESTION_TYPE_LABELS: Record<QuestionType, string> = {
  SINGLE: "单选题",
  MULTIPLE: "多选题",
  JUDGE: "判断题",
  ANSWER: "问答题",
};

const STATUS_LABELS = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

const QUESTION_TYPE_OPTIONS = Object.entries(QUESTION_TYPE_LABELS).map(([value, label]) => ({
  label,
  value,
}));

const STATUS_OPTIONS = Object.entries(STATUS_LABELS).map(([value, label]) => ({
  label,
  value,
}));

function questionTypeTag(questionType: QuestionType) {
  const variant =
    questionType === "SINGLE"
      ? "info"
      : questionType === "MULTIPLE"
        ? "warning"
        : questionType === "JUDGE"
          ? "success"
          : "danger";
  return <StatusTag variant={variant} label={QUESTION_TYPE_LABELS[questionType]} />;
}

function statusTag(status: "ACTIVE" | "DISABLED") {
  return <StatusTag variant={status === "ACTIVE" ? "success" : "danger"} label={STATUS_LABELS[status]} />;
}

function flattenTree(tree: QuestionBankTreeItem[]) {
  const subjectOptions: Array<{ label: string; value: number }> = [];
  const chapterOptions: Array<{ label: string; value: number }> = [];
  const chapterMap = new Map<number, Array<{ label: string; value: number }>>();

  tree.forEach((bank) => {
    bank.subjects.forEach((subject) => {
      const item = {
        label: subject.subjectName,
        value: subject.id,
      };
      subjectOptions.push(item);
      const subjectChapters = subject.chapters.map((chapter) => {
        const item = {
          label: chapter.chapterName,
          value: chapter.id,
        };
        chapterOptions.push(item);
        return item;
      });
      chapterMap.set(subject.id, subjectChapters);
    });
  });

  return { subjectOptions, chapterOptions, chapterMap };
}

function buildQuestionPayload(values: QuestionFormValues): QuestionPayload {
  return {
    bankId: 0,
    subjectId: values.subjectId ?? 0,
    chapterId: values.chapterId ?? 0,
    questionType: values.questionType ?? "SINGLE",
    title: values.title?.trim() ?? "",
    coverUrl: values.coverUrl?.trim() || undefined,
    score: values.score,
    correctAnswer: values.correctAnswer?.trim() || undefined,
    analysis: values.analysis?.trim() || undefined,
    difficulty: values.difficulty,
    isSprint: values.isSprint ?? false,
    isExamEnabled: values.isExamEnabled ?? true,
    status: values.status ?? "ACTIVE",
    options:
      values.options?.filter((item) => item?.optionContent?.trim()).map((item, index) => ({
        optionKey: item.optionKey?.trim() || String.fromCharCode(65 + index),
        optionContent: item.optionContent?.trim() ?? "",
        coverUrl: item.coverUrl?.trim() || undefined,
        sort: item.sort ?? index,
        isCorrect: item.isCorrect ?? false,
      })) ?? [],
  };
}

function QuestionFormModal({
  open,
  tree,
  initialValue,
  onClose,
  onSaved,
}: {
  open: boolean;
  tree: QuestionBankTreeItem[];
  initialValue?: QuestionItem | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<QuestionFormValues>();
  const [saving, setSaving] = useState(false);
  const subjectId = Form.useWatch("subjectId", form);
  const questionType = Form.useWatch("questionType", form);
  const { subjectOptions, chapterMap } = useMemo(() => flattenTree(tree), [tree]);

  useEffect(() => {
    if (!open) return;
    if (initialValue) {
      void form.setFieldsValue({
        subjectId: initialValue.subjectId,
        chapterId: initialValue.chapterId,
        questionType: initialValue.questionType,
        title: initialValue.title,
        coverUrl: initialValue.coverUrl,
        score: initialValue.score,
        correctAnswer: initialValue.correctAnswer,
        analysis: initialValue.analysis,
        difficulty: initialValue.difficulty,
        isSprint: initialValue.isSprint,
        isExamEnabled: initialValue.isExamEnabled,
        status: initialValue.status,
        options: initialValue.options.length
          ? initialValue.options.map((item, index) => ({
              optionKey: item.optionKey,
              optionContent: item.optionContent,
              coverUrl: item.coverUrl,
              sort: item.sort ?? index,
              isCorrect: item.isCorrect,
            }))
          : [
              { optionKey: "A", optionContent: "", sort: 0, isCorrect: false },
              { optionKey: "B", optionContent: "", sort: 1, isCorrect: false },
            ],
      });
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      isSprint: false,
      isExamEnabled: true,
      status: "ACTIVE",
      questionType: "SINGLE",
      options: [
        { optionKey: "A", optionContent: "", sort: 0, isCorrect: false },
        { optionKey: "B", optionContent: "", sort: 1, isCorrect: false },
      ],
    });
  }, [form, initialValue, open]);

  useEffect(() => {
    if (!subjectId) {
      form.setFieldValue("chapterId", undefined);
      return;
    }
    const subjectChapterOptions = chapterMap.get(subjectId) ?? [];
    if (subjectChapterOptions.length === 0) {
      form.setFieldValue("chapterId", undefined);
      return;
    }
    if (!subjectChapterOptions.some((item) => item.value === form.getFieldValue("chapterId"))) {
      form.setFieldValue("chapterId", subjectChapterOptions[0].value);
    }
  }, [chapterMap, form, subjectId]);

  useEffect(() => {
    const options = form.getFieldValue("options") ?? [];
    if (questionType === "JUDGE" && options.length < 2) {
      form.setFieldValue("options", [
        { optionKey: "A", optionContent: "正确", sort: 0, isCorrect: false },
        { optionKey: "B", optionContent: "错误", sort: 1, isCorrect: false },
      ]);
    }
  }, [form, questionType]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = buildQuestionPayload(values);
      if (!payload.subjectId || !payload.chapterId) {
        message.warning("请先选择完整的科目和章节");
        return;
      }
      const selectedSubject = tree.flatMap((bank) => bank.subjects).find((item) => item.id === payload.subjectId);
      payload.bankId = selectedSubject?.bankId ?? tree[0]?.id ?? 0;
      if (initialValue) {
        await updateQuestion(initialValue.id, payload);
        message.success("题目已更新");
      } else {
        await createQuestion(payload);
        message.success("题目已创建");
      }
      onSaved();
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
      title={initialValue ? "编辑题目" : "新增题目"}
      width={980}
      onCancel={onClose}
      destroyOnClose
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={initialValue ? "education:question-bank:question:update" : "education:question-bank:question:create"}>
            <Button type="primary" loading={saving} onClick={() => void handleSubmit()}>
              保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form form={form} layout="vertical">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="subjectId" label="科目" rules={[{ required: true, message: "请选择科目" }]}>
            <Select options={subjectOptions} placeholder="请选择科目" searchMode="local" />
          </Form.Item>
          <Form.Item name="chapterId" label="章节" rules={[{ required: true, message: "请选择章节" }]}>
            <Select
              options={chapterMap.get(subjectId ?? 0) ?? []}
              placeholder="请选择章节"
              searchMode="local"
              disabled={!subjectId}
            />
          </Form.Item>
          <Form.Item name="questionType" label="题型" rules={[{ required: true, message: "请选择题型" }]}>
            <Select options={QUESTION_TYPE_OPTIONS} placeholder="请选择题型" searchMode="off" />
          </Form.Item>
        </div>

        <Form.Item name="title" label="题目内容" rules={[{ required: true, message: "请输入题目内容" }, { max: 3000 }]}>
          <Input.TextArea rows={4} placeholder="请输入题干" />
        </Form.Item>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="coverUrl" label="题目图片URL">
            <Input placeholder="可直接填写七牛云图片地址" />
          </Form.Item>
          <Form.Item name="correctAnswer" label="正确答案">
            <Input placeholder="例如：A,B 或 文字答案" />
          </Form.Item>
          <Form.Item name="score" label="分值">
            <InputNumber className="w-full" min={0} step={1} />
          </Form.Item>
          <Form.Item name="difficulty" label="难度">
            <InputNumber className="w-full" min={0} max={100} />
          </Form.Item>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Form.Item name="isSprint" label="考前冲刺" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="isExamEnabled" label="模拟考试可用" valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="status" label="状态">
            <Select options={STATUS_OPTIONS} searchMode="off" />
          </Form.Item>
        </div>

        <Form.List name="options">
          {(fields, { add, remove }) => (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium text-slate-700">题目选项</div>
                <PermissionControl permission={initialValue ? "education:question-bank:question:update" : "education:question-bank:question:create"}>
                  <Button
                    size="small"
                    icon={<PlusOutlined />}
                    onClick={() => add({ optionKey: String.fromCharCode(65 + fields.length), sort: fields.length })}
                  >
                    新增选项
                  </Button>
                </PermissionControl>
              </div>
              {fields.map((field, index) => (
                <div key={field.key} className="grid grid-cols-12 gap-2 rounded border border-slate-200 p-3">
                  <Form.Item
                    className="col-span-2 mb-0"
                    name={[field.name, "optionKey"]}
                    label="选项"
                    rules={[{ required: true, message: "请输入选项" }]}
                  >
                    <Input placeholder={String.fromCharCode(65 + index)} />
                  </Form.Item>
                  <Form.Item
                    className="col-span-5 mb-0"
                    name={[field.name, "optionContent"]}
                    label="内容"
                    rules={[{ required: true, message: "请输入选项内容" }]}
                  >
                    <Input placeholder="选项内容" />
                  </Form.Item>
                  <Form.Item className="col-span-2 mb-0" name={[field.name, "sort"]} label="排序">
                    <InputNumber className="w-full" />
                  </Form.Item>
                  <Form.Item
                    className="col-span-2 mb-0"
                    name={[field.name, "isCorrect"]}
                    label="正确"
                    valuePropName="checked"
                  >
                    <Switch />
                  </Form.Item>
                  <div className="col-span-1 flex items-end justify-end">
                    <PermissionControl permission={initialValue ? "education:question-bank:question:update" : "education:question-bank:question:create"}>
                      <Button danger type="text" icon={<DeleteOutlined />} onClick={() => remove(field.name)} />
                    </PermissionControl>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Form.List>

        <Form.Item name="analysis" label="解析" className="mt-4">
          <Input.TextArea rows={4} placeholder="题目解析" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

/** Render the education question list page. */
function QuestionBankPage() {
  const [form] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<QuestionItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [loading, setLoading] = useState(false);
  const [tree, setTree] = useState<QuestionBankTreeItem[]>([]);
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailItem, setDetailItem] = useState<QuestionItem | null>(null);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<QuestionItem | null>(null);
  const selectedSubjectId = Form.useWatch("subjectId", form);

  const bankMetrics = useMemo(() => {
    const subjects = tree.reduce((sum, bank) => sum + bank.subjects.length, 0);
    const chapters = tree.reduce(
      (sum, bank) => sum + bank.subjects.reduce((count, subject) => count + subject.chapters.length, 0),
      0,
    );
    const questions = tree.reduce((sum, bank) => sum + (bank.questionCount || 0), 0);
    const sprint = tree.reduce((sum, bank) => sum + (bank.sprintQuestionCount || 0), 0);
    const examEnabled = tree.reduce((sum, bank) => sum + (bank.examEnabledQuestionCount || 0), 0);
    return { subjects, chapters, questions, sprint, examEnabled };
  }, [tree]);

  const { subjectOptions, chapterOptions, chapterMap } = useMemo(
    () => flattenTree(tree),
    [tree],
  );

  async function loadTree() {
    try {
      const data = await fetchQuestionBankTree();
      setTree(data);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库结构加载失败");
    }
  }

  useEffect(() => {
    if (!selectedSubjectId) {
      form.setFieldValue("chapterId", undefined);
      return;
    }
    const subjectChapters = chapterMap.get(selectedSubjectId) ?? [];
    if (subjectChapters.length === 0) {
      form.setFieldValue("chapterId", undefined);
      return;
    }
    if (!subjectChapters.some((item) => item.value === form.getFieldValue("chapterId"))) {
      form.setFieldValue("chapterId", subjectChapters[0].value);
    }
  }, [chapterMap, form, selectedSubjectId]);

  async function loadQuestions(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchQuestions({
        keyword: values.keyword?.trim(),
        subjectId: values.subjectId,
        chapterId: values.chapterId,
        questionType: values.questionType,
        status: values.status,
        isSprint: values.isSprint,
        isExamEnabled: values.isExamEnabled,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题目列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTree();
    void loadQuestions(1, 10);
  }, []);

  const columns = useMemo<TableColumnsType<QuestionItem>>(
    () => [
      {
        title: "题目内容",
        dataIndex: "title",
        width: 360,
        render: (value, record) => (
          <div className="max-w-[360px]">
            <div className="truncate font-medium text-slate-800">{value}</div>
            <div className="mt-1 text-xs text-slate-500">
              {tree.flatMap((bank) => bank.subjects).find((item) => item.id === record.subjectId)?.subjectName || "-"} /{" "}
              {tree.flatMap((bank) => bank.subjects).flatMap((subject) => subject.chapters).find((item) => item.id === record.chapterId)?.chapterName || "-"}
            </div>
          </div>
        ),
      },
      {
        title: "所属结构",
        width: 260,
        render: (_, record) => {
          const subject = tree.flatMap((bank) => bank.subjects).find((item) => item.id === record.subjectId);
          const chapter = tree.flatMap((bank) => bank.subjects).flatMap((item) => item.chapters).find((item) => item.id === record.chapterId);
          return (
            <div className="leading-6">
              <div className="truncate">{subject?.subjectName || "-"}</div>
              <div className="truncate text-xs text-slate-500">{chapter?.chapterName || "-"}</div>
            </div>
          );
        },
      },
      {
        title: "题型",
        dataIndex: "questionType",
        width: 100,
        render: (value) => questionTypeTag(value as QuestionType),
      },
      { title: "难度", dataIndex: "difficulty", width: 90, render: (value) => value ?? "-" },
      { title: "刷题次数", dataIndex: "practiceCount", width: 100, render: (value) => value ?? 0 },
      { title: "正确率", dataIndex: "correctRate", width: 100, render: (value) => (value === undefined || value === null ? "-" : `${Math.round(value)}%`) },
      {
        title: "状态",
        dataIndex: "status",
        width: 90,
        render: (value) => statusTag(value as "ACTIVE" | "DISABLED"),
      },
      {
        title: "考前冲刺",
        dataIndex: "isSprint",
        width: 90,
        render: (value) => <StatusTag variant={value ? "success" : "danger"} label={value ? "是" : "否"} />,
      },
      {
        title: "模拟考试",
        dataIndex: "isExamEnabled",
        width: 90,
        render: (value) => <StatusTag variant={value ? "success" : "danger"} label={value ? "是" : "否"} />,
      },
      { title: "创建时间", dataIndex: "createdAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 160,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:question-bank:question:update">
              <Button size="small" color="default" variant="filled" onClick={() => { setEditingItem(record); setEditorOpen(true); }}>
                编辑
              </Button>
            </PermissionControl>
            <Button size="small" color="default" variant="filled" onClick={async () => {
              try {
                const data = await fetchQuestionDetail(record.id);
                setDetailItem(data);
                setDetailOpen(true);
              } catch (error) {
                message.error(error instanceof Error ? error.message : "加载详情失败");
              }
            }}>
              详情
            </Button>
            <PermissionControl permission="education:question-bank:question:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  Modal.confirm({
                    title: "删除题目",
                    content: `确认删除题目「${record.title.slice(0, 24)}」吗？`,
                    okText: "删除",
                    okButtonProps: { danger: true },
                    cancelText: "取消",
                    onOk: async () => {
                      await deleteQuestion(record.id);
                      message.success("题目已删除");
                      void loadQuestions();
                      void loadTree();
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
    [tree],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="题目列表"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void (loadTree(), loadQuestions())} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:question-bank:question:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingItem(null); setEditorOpen(true); }}>
                新增题目
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "科目总数", value: bankMetrics.subjects },
          { label: "章节总数", value: bankMetrics.chapters },
          { label: "题目总数", value: bankMetrics.questions },
          { label: "考前冲刺题", value: bankMetrics.sprint },
          { label: "可用于考试", value: bankMetrics.examEnabled },
        ].map((item) => (
          <div key={item.label} className="rounded-lg border border-slate-200 bg-white px-4 py-4 shadow-sm">
            <div className="text-2xl font-semibold text-slate-900">{item.value}</div>
            <div className="mt-1 text-sm text-slate-500">{item.label}</div>
          </div>
        ))}
      </div>

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => void loadQuestions(1, pageSize)}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="题干、正确答案" allowClear />
            </Form.Item>
            <Form.Item name="subjectId" label="科目">
              <Select options={subjectOptions} placeholder="全部科目" searchMode="local" allowClear />
            </Form.Item>
            <Form.Item name="chapterId" label="章节">
              <Select options={chapterOptions} placeholder="全部章节" searchMode="local" allowClear />
            </Form.Item>
            <Form.Item name="questionType" label="题型">
              <Select options={QUESTION_TYPE_OPTIONS} placeholder="全部题型" searchMode="off" allowClear />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select options={STATUS_OPTIONS} placeholder="全部状态" searchMode="off" allowClear />
            </Form.Item>
            <Form.Item name="isSprint" label="考前冲刺">
              <Select
                options={[
                  { label: "全部", value: undefined },
                  { label: "是", value: true },
                  { label: "否", value: false },
                ]}
                placeholder="全部"
                searchMode="off"
                allowClear
              />
            </Form.Item>
            <Form.Item name="isExamEnabled" label="模拟考试">
              <Select
                options={[
                  { label: "全部", value: undefined },
                  { label: "是", value: true },
                  { label: "否", value: false },
                ]}
                placeholder="全部"
                searchMode="off"
                allowClear
              />
            </Form.Item>
          </div>
          <div className="flex justify-end gap-2">
            <Button icon={<SearchOutlined />} type="primary" onClick={() => void loadQuestions(1, 10)}>
              查询
            </Button>
            <Button
              onClick={() => {
                form.resetFields();
                void loadQuestions(1, 10);
              }}
            >
              重置
            </Button>
          </div>
        </Form>
      </div>

      <DataTable<QuestionItem>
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
          onChange: (nextPage, nextPageSize) => void loadQuestions(nextPage, nextPageSize),
        }}
      />

      <Drawer
        open={detailOpen}
        title="题目详情"
        onClose={() => setDetailOpen(false)}
        width={640}
      >
        {detailItem ? (
          <div className="space-y-4 text-sm">
            <div>
              <div className="text-slate-500">题目内容</div>
              <div className="mt-1 text-slate-900">{detailItem.title}</div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div><div className="text-slate-500">题型</div><div>{QUESTION_TYPE_LABELS[detailItem.questionType]}</div></div>
              <div><div className="text-slate-500">分值</div><div>{detailItem.score ?? "-"}</div></div>
              <div><div className="text-slate-500">正确答案</div><div>{detailItem.correctAnswer || "-"}</div></div>
              <div><div className="text-slate-500">难度</div><div>{detailItem.difficulty ?? "-"}</div></div>
            </div>
            <div>
              <div className="text-slate-500">选项</div>
              <div className="mt-2 space-y-2">
                {detailItem.options.length ? detailItem.options.map((item) => (
                  <div key={item.id} className="rounded border border-slate-200 px-3 py-2">
                    {item.optionKey}：{item.optionContent}
                    {item.isCorrect ? "（正确）" : ""}
                  </div>
                )) : <div className="text-slate-400">无选项</div>}
              </div>
            </div>
            <div>
              <div className="text-slate-500">解析</div>
              <div className="mt-1 whitespace-pre-wrap text-slate-900">{detailItem.analysis || "-"}</div>
            </div>
            <div className="text-slate-500">更新时间：{formatDateTime(detailItem.updatedAt)}</div>
          </div>
        ) : null}
      </Drawer>

      <QuestionFormModal
        open={editorOpen}
        tree={tree}
        initialValue={editingItem}
        onClose={() => setEditorOpen(false)}
        onSaved={() => {
          setEditorOpen(false);
          setEditingItem(null);
          void loadQuestions();
          void loadTree();
        }}
      />
    </div>
  );
}

export default QuestionBankPage;
