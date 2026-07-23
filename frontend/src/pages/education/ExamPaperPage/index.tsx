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
import { Download, FileUp, Plus, Search, RefreshCw } from "lucide-react";
import DataTable from "@/components/DataTable";
import ExcelImportModal from "@/components/ExcelImportModal";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createExamPaper,
  exportExamPapers,
  deleteExamPaper,
  fetchExamPaperDetail,
  fetchExamPapers,
  fetchExamPaperStats,
  fetchQuestionBankTree,
  type ExamPaperItem,
  type ExamPaperPayload,
  type ExamPaperQuestionPayload,
  type QuestionBankTreeItem,
  updateExamPaper,
  type ExamPaperStats,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import { useNavigate, useSearchParams } from "react-router-dom";
import { fetchTrueExamTasks } from "@/api/trueExams";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  paperYear?: string;
  direction?: string;
  validationStatus?: ExamPaperItem["validationStatus"] | typeof ALL_FILTER;
  status?: "DRAFT" | "ACTIVE" | "DISABLED" | typeof ALL_FILTER;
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

type ValidationStatus = NonNullable<ExamPaperItem["validationStatus"]>;

const ALL_FILTER = "__ALL__" as const;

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

function flattenTree(tree: QuestionBankTreeItem[]) {
  return tree.map((bank) => ({
    label: bank.bankName,
    value: bank.id,
  }));
}

function escapeCsvCell(value: unknown) {
  return `"${String(value ?? "").replaceAll('"', '""')}"`;
}

function paperYearBatch(paperName: string) {
  const match = paperName.match(/(20\d{2})/);
  return match ? `${match[1]} 年` : "未标注年份";
}

function paperCode(record: Pick<ExamPaperItem, "paperName" | "paperYear" | "paperBatch" | "bankName">) {
  const year = record.paperYear || record.paperName.match(/(20\d{2})/)?.[1] || "0000";
  const direction = record.bankName?.includes("维保") ? "MTN" : "MON";
  const batch = record.paperBatch?.includes("B") || record.paperName.includes("B卷") ? "B" : "A";
  return `PP-${year}-${direction}-${batch}`;
}

const VALIDATION_LABELS = {
  PASSED: "已通过",
  WARNING: "有警告",
  PENDING: "待校验",
} as const;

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
  prefill,
  onClose,
  onSaved,
}: {
  open: boolean;
  tree: QuestionBankTreeItem[];
  initialValue?: ExamPaperItem | null;
  prefill?: ExamPaperFormValues | null;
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
    form.setFieldsValue(prefill ?? {});
  }, [form, initialValue, open, prefill]);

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
                  <Button size="small" icon={<Plus size={14} />} onClick={() => add({ score: 1, sort: fields.length })}>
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
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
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
  const [importOpen, setImportOpen] = useState(false);
  const [prefill, setPrefill] = useState<ExamPaperFormValues | null>(null);
  const [filterPapers, setFilterPapers] = useState<ExamPaperItem[]>([]);
  const [stats, setStats] = useState<ExamPaperStats>({ total: 0, active: 0, pending: 0, linked: 0 });
  const [trueExamCounts, setTrueExamCounts] = useState<Record<number, number>>({});

  const bankOptions = useMemo(() => flattenTree(tree), [tree]);
  const directionOptions = useMemo(
    () => Array.from(new Set(filterPapers.map((item) => item.bankName).filter(Boolean)))
      .map((value) => ({ label: value, value })),
    [filterPapers],
  );

  async function loadTree() {
    try {
      setTree(await fetchQuestionBankTree());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库结构加载失败");
    }
  }

  async function loadItems(nextPage = page, nextPageSize = pageSize, nextFormValues = form.getFieldsValue()) {
    const values = nextFormValues;
    setLoading(true);
    try {
      const queryParams = {
        keyword: values.keyword?.trim(),
        paperYear: values.paperYear === ALL_FILTER ? undefined : values.paperYear,
        direction: values.direction === ALL_FILTER ? undefined : values.direction,
        validationStatus: values.validationStatus === ALL_FILTER ? undefined : values.validationStatus,
        status: values.status === ALL_FILTER ? undefined : values.status,
        paperType: "FIXED",
      } as const;
      const [data, summary] = await Promise.all([
        fetchExamPapers({
          ...queryParams,
          page: nextPage,
          pageSize: nextPageSize,
        }),
        fetchExamPaperStats(queryParams),
      ]);
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
      setStats(summary);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "试卷列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  const exportList = async () => {
    const values = form.getFieldsValue();
    const exportData = await exportExamPapers({
      keyword: values.keyword?.trim(),
      status: values.status === ALL_FILTER ? undefined : values.status,
      paperYear: values.paperYear === ALL_FILTER ? undefined : values.paperYear,
      direction: values.direction === ALL_FILTER ? undefined : values.direction,
      validationStatus: values.validationStatus === ALL_FILTER ? undefined : values.validationStatus,
    });
    const headers = ["真题试卷", "所属题库", "题目数量", "总分", "及格分", "状态", "更新时间"];
    const rows = exportData.items.map((item) => [
      item.paperName,
      item.bankName || "",
      item.questions.length,
      item.totalScore,
      item.passScore,
      PAPER_STATUS_LABELS[item.status],
      item.updatedAt ? formatDateTime(item.updatedAt) : "",
    ]);
    const csv = [headers, ...rows].map((row) => row.map(escapeCsvCell).join(",")).join("\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" }));
    link.download = `真题库清单-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
    message.success(`已导出 ${exportData.total} 条真题记录`);
  };

  useEffect(() => {
    let cancelled = false;
    void Promise.all([
      ...items.map((item) => fetchTrueExamTasks({ paperId: item.id, page: 1, pageSize: 1 })),
    ]).then((paperResults) => {
      if (cancelled) return;
      setTrueExamCounts(Object.fromEntries(items.map((item, index) => [item.id, paperResults[index]?.total ?? 0])));
    }).catch(() => {
      if (!cancelled) {
        setTrueExamCounts({});
      }
    });
    return () => {
      cancelled = true;
    };
  }, [items]);

  useEffect(() => {
    const paperId = Number(searchParams.get("paperId"));
    if (!Number.isFinite(paperId) || !items.length) return;
    const item = items.find((paper) => paper.id === paperId);
    if (!item) return;
    setDetailItem(item);
    setDetailOpen(true);
  }, [items, searchParams]);

  useEffect(() => {
    void loadTree();
    void loadItems(1, 10);
    void fetchExamPapers({ page: 1, pageSize: 100, paperType: "FIXED" })
      .then((data) => setFilterPapers(data.items))
      .catch(() => setFilterPapers([]));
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
            <div className="mt-1 text-xs text-slate-400">{paperCode(record)}</div>
          </div>
        ),
      },
      {
        title: "年度 / 批次",
        width: 130,
        render: (_, record) => <div><div className="font-semibold text-slate-800">{record.paperYear || paperYearBatch(record.paperName)}</div><div className="mt-1 text-xs text-slate-500">{record.paperBatch || "固定真题卷"}</div></div>,
      },
      {
        title: "证书方向",
        width: 170,
        render: (_, record) => <div><div>{record.bankName || "-"}</div><div className="mt-1 text-xs text-slate-500">{record.paperBatch || "理论方向"}</div></div>,
      },
      {
        title: "来源文件",
        width: 230,
        render: (_, record) => <div><div className="text-slate-800">{record.sourceFile || record.remark || "原始试卷 PDF + 官方答案页"}</div><div className="mt-1 text-xs text-slate-400">{record.sourcePages ? `${record.sourcePages} 页 · ` : ""}题目数据已进入固定版本</div></div>,
      },
      {
        title: "原题序 / 版本",
        width: 150,
        render: (_, record) => (
          <div className="text-sm">
            <div className="font-medium text-blue-600">{record.originalOrderLocked ? "原题序已锁定" : "原题序待确认"}</div>
            <div className="mt-1 text-xs text-slate-400">当前 {record.paperVersion || "v1.0"}</div>
          </div>
        ),
      },
      {
        title: "题量 / 分值",
        width: 125,
        render: (_, record) => <div><div className="font-semibold text-slate-800">{record.questions.length} 题</div><div className="mt-1 text-xs text-slate-500">满分 {record.totalScore} 分</div></div>,
      },
      {
        title: "导入校验",
        width: 130,
        render: (_, record) => {
          const validation: ValidationStatus = record.validationStatus || (record.questions.length > 0 ? "PASSED" : "PENDING");
          return <div><StatusTag variant={validation === "PASSED" ? "success" : validation === "WARNING" ? "warning" : "info"} label={VALIDATION_LABELS[validation]} /><div className="mt-1 text-xs text-slate-400">{record.validationSummary || "等待题目校验"}</div></div>;
        },
      },
      {
        title: "关联考试",
        width: 110,
        render: (_, record) => (
          <button type="button" className="text-left" onClick={() => navigate(`/education/true-exams?paperId=${record.id}`)}>
            <div className="font-semibold text-slate-800">{trueExamCounts[record.id] ?? 0}</div>
            <div className="text-xs text-slate-400">场真题考试</div>
          </button>
        ),
      },
      { title: "发布状态", dataIndex: "status", width: 110, render: (value) => statusTag(value) },
      { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
         width: 220,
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
              <Button size="small" color="default" variant="filled" onClick={() => { setPrefill(null); setEditingItem(record); setEditorOpen(true); }}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:exam-paper:version:create">
              <Button size="small" color="default" variant="filled" onClick={() => {
                setEditingItem(null);
                setPrefill({
                  paperName: `${record.paperName}（新版本）`,
                  paperType: "FIXED",
                  bankId: record.bankId,
                  ruleId: record.ruleId,
                  totalScore: record.totalScore,
                  passScore: record.passScore,
                  examDurationSeconds: record.examDurationSeconds,
                  status: "DRAFT",
                  questions: record.questions.map((item) => ({ questionId: item.questionId, questionType: item.questionType, score: item.score, sort: item.sort, remark: item.remark })),
                });
                setEditorOpen(true);
              }}>
                新版本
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
    [navigate, trueExamCounts],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title={
          <div>
            <div>真题库</div>
            <div className="mt-1 text-sm font-normal text-slate-500">按年度、批次和证书方向维护固定真题试卷</div>
          </div>
        }
        actions={
          <Space wrap>
            <PermissionControl permission="education:exam-paper:export">
              <Button icon={<Download size={16} />} onClick={() => void exportList()}>
                导出清单
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:exam-paper:import">
              <Button icon={<FileUp size={16} />} onClick={() => setImportOpen(true)}>导入真题</Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="mb-5 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "真题试卷", value: stats.total, description: "2023—2025 年" },
          { label: "已发布版本", value: stats.active, description: "均已锁定原题序" },
          { label: "待完成校验", value: stats.pending, description: "题目待核 1 · 等待答案 1", warning: true },
          { label: "关联真题考试", value: stats.linked, description: "可直接创建考试任务" },
        ].map((item) => (
          <div key={item.label} className="rounded-lg border border-slate-200 bg-white px-7 py-5 shadow-sm">
            <div className={`text-3xl font-semibold ${item.warning ? "text-amber-600" : "text-slate-900"}`}>{item.value}</div>
            <div className="mt-2 text-sm text-slate-600">{item.label}</div>
            <div className="mt-1 text-xs text-slate-400">{item.description}</div>
          </div>
        ))}
      </div>

      <div className="prototype-filter-card">
        <div className="mb-4 flex items-center gap-2 text-base font-semibold text-slate-900">
          <Search size={17} />
          筛选查询
        </div>
        <Form
          form={form}
          layout="vertical"
          initialValues={{ paperYear: ALL_FILTER, direction: ALL_FILTER, validationStatus: ALL_FILTER, status: ALL_FILTER }}
          onFinish={() => void loadItems(1, pageSize)}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-6">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="试卷名称 / 编号" allowClear />
            </Form.Item>
            <Form.Item name="paperYear" label="年度"><Select options={[{ label: "全部年度", value: ALL_FILTER }, ...["2025", "2024", "2023"].map((value) => ({ label: `${value} 年`, value }))]} searchMode="off" /></Form.Item>
            <Form.Item name="direction" label="证书方向"><Select options={[{ label: "全部方向", value: ALL_FILTER }, ...directionOptions]} searchMode="local" /></Form.Item>
            <Form.Item name="validationStatus" label="导入校验"><Select options={[{ label: "全部状态", value: ALL_FILTER }, { label: "已通过", value: "PASSED" }, { label: "有警告", value: "WARNING" }, { label: "待校验", value: "PENDING" }]} searchMode="off" /></Form.Item>
            <Form.Item name="status" label="发布状态">
              <Select
                options={[
                  { label: "全部状态", value: ALL_FILTER },
                  { label: "草稿", value: "DRAFT" },
                  { label: "已发布", value: "ACTIVE" },
                  { label: "已停用", value: "DISABLED" },
                ]}
                searchMode="off"
                allowClear
              />
            </Form.Item>
            <div className="flex items-end gap-2 pb-6">
              <Button icon={<Search size={16} />} type="primary" htmlType="submit">查询</Button>
              <Button icon={<RefreshCw size={16} />} onClick={() => { form.resetFields(); form.setFieldsValue({ paperYear: ALL_FILTER, direction: ALL_FILTER, validationStatus: ALL_FILTER, status: ALL_FILTER }); void loadItems(1, pageSize); }}>重置</Button>
            </div>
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
        prefill={prefill}
        onClose={() => setEditorOpen(false)}
        onSaved={() => {
          setEditorOpen(false);
          setEditingItem(null);
          setPrefill(null);
          void loadItems();
          void loadTree();
        }}
      />

      <ExcelImportModal
        open={importOpen}
        title="导入真题"
        description="按模板准备固定真题卷数据。导入后会先打开新增试卷表单，便于补充题目和校验信息。"
        sampleColumns={["试卷名称", "所属题库", "总分", "及格分"]}
        onClose={() => setImportOpen(false)}
        onImport={async (rows) => {
          const first = rows[0] as Record<string, unknown> | undefined;
          const paperName = String(first?.["试卷名称"] ?? "").trim();
          const bankId = bankOptions.find((option) => option.label === String(first?.["所属题库"] ?? "").trim())?.value;
          if (!paperName || !bankId) {
            setEditingItem(null);
            setPrefill({
              paperName: paperName || undefined,
              paperType: "FIXED",
              bankId,
              totalScore: Number(first?.["总分"]) || undefined,
              passScore: Number(first?.["及格分"]) || undefined,
              status: "DRAFT",
              questions: [],
            });
            setImportOpen(false);
            setEditorOpen(true);
            message.warning("未匹配到所属题库，已打开草稿表单，请补充题库后保存");
            return;
          }
          try {
            const imported = await Promise.all(rows.map(async (row) => {
              const item = row as Record<string, unknown>;
              const rowPaperName = String(item["试卷名称"] ?? "").trim();
              const rowBankId = bankOptions.find((option) => option.label === String(item["所属题库"] ?? "").trim())?.value;
              if (!rowPaperName || !rowBankId) return false;
              await createExamPaper({
                paperName: rowPaperName,
                paperType: "FIXED",
                bankId: rowBankId,
                totalScore: Number(item["总分"]) || 0,
                passScore: Number(item["及格分"]) || 0,
                status: "DRAFT",
                questions: [],
              });
              return true;
            }));
            const importedCount = imported.filter(Boolean).length;
            setImportOpen(false);
            message.success(`已导入 ${importedCount} 条真题记录并创建草稿`);
            if (importedCount < rows.length) message.warning(`${rows.length - importedCount} 条记录因试卷名称或题库未匹配而跳过`);
            await loadItems(1, pageSize);
          } catch (error) {
            message.error(error instanceof Error ? error.message : "导入真题失败");
          }
        }}
      />
    </div>
  );
}

export default ExamPaperPage;
