import { useEffect, useMemo, useState } from "react";
import {
  Button,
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
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import {
  createExamPaperRule,
  deleteExamPaperRule,
  fetchExamPaperRules,
  fetchQuestionBankTree,
  updateExamPaperRule,
  type ExamPaperRuleItem,
  type ExamPaperRulePayload,
  type QuestionBankTreeItem,
} from "@/api/questionBank";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  status?: "ACTIVE" | "DISABLED";
  certificateId?: number;
};

type RuleFormValues = {
  ruleName?: string;
  bankId?: number;
  certificateId?: number;
  judgeNum?: number;
  judgeScore?: number;
  singleNum?: number;
  singleScore?: number;
  multipleNum?: number;
  multipleScore?: number;
  answerNum?: number;
  answerScore?: number;
  passScore?: number;
  totalScore?: number;
  examDurationMinutes?: number;
  status?: "ACTIVE" | "DISABLED";
  remark?: string;
};

const STATUS_LABELS = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

function statusTag(status: "ACTIVE" | "DISABLED") {
  return <StatusTag variant={status === "ACTIVE" ? "success" : "danger"} label={STATUS_LABELS[status]} />;
}

function bankOptions(tree: QuestionBankTreeItem[]) {
  return tree.map((item) => ({ label: item.bankName, value: item.id }));
}

function certificateOptions(items: CertificateOptionItem[]) {
  return items.map((item) => ({ label: item.label || item.certificateName, value: item.id }));
}

function buildPayload(values: RuleFormValues): ExamPaperRulePayload {
  return {
    ruleName: values.ruleName?.trim() ?? "",
    bankId: values.bankId ?? 0,
    certificateId: values.certificateId,
    judgeNum: values.judgeNum ?? 0,
    judgeScore: values.judgeScore ?? 0,
    singleNum: values.singleNum ?? 0,
    singleScore: values.singleScore ?? 0,
    multipleNum: values.multipleNum ?? 0,
    multipleScore: values.multipleScore ?? 0,
    answerNum: values.answerNum ?? 0,
    answerScore: values.answerScore ?? 0,
    passScore: values.passScore ?? 0,
    totalScore: values.totalScore ?? 0,
    examDurationSeconds: Math.round((values.examDurationMinutes ?? 0) * 60),
    status: values.status ?? "ACTIVE",
    remark: values.remark?.trim() || undefined,
  };
}

function RuleFormModal({
  open,
  tree,
  certificates,
  initialValue,
  onClose,
  onSaved,
}: {
  open: boolean;
  tree: QuestionBankTreeItem[];
  certificates: CertificateOptionItem[];
  initialValue?: ExamPaperRuleItem | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<RuleFormValues>();
  const [saving, setSaving] = useState(false);
  const bankSelectOptions = useMemo(() => bankOptions(tree), [tree]);
  const certificateSelectOptions = useMemo(() => certificateOptions(certificates), [certificates]);

  useEffect(() => {
    if (!open) return;
    if (initialValue) {
      form.setFieldsValue({
        ruleName: initialValue.ruleName,
        bankId: initialValue.bankId,
        certificateId: initialValue.certificateId,
        judgeNum: initialValue.judgeNum,
        judgeScore: initialValue.judgeScore,
        singleNum: initialValue.singleNum,
        singleScore: initialValue.singleScore,
        multipleNum: initialValue.multipleNum,
        multipleScore: initialValue.multipleScore,
        answerNum: initialValue.answerNum,
        answerScore: initialValue.answerScore,
        passScore: initialValue.passScore,
        totalScore: initialValue.totalScore,
        examDurationMinutes: Math.round((initialValue.examDurationSeconds || 0) / 60),
        status: initialValue.status,
        remark: initialValue.remark,
      });
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      status: "ACTIVE",
      judgeNum: 0,
      judgeScore: 0,
      singleNum: 0,
      singleScore: 0,
      multipleNum: 0,
      multipleScore: 0,
      answerNum: 0,
      answerScore: 0,
      passScore: 60,
      totalScore: 100,
      examDurationMinutes: 120,
    });
  }, [form, initialValue, open]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = buildPayload(values);
      if (initialValue) {
        await updateExamPaperRule(initialValue.id, payload);
        message.success("随机组卷规则已更新");
      } else {
        await createExamPaperRule(payload);
        message.success("随机组卷规则已创建");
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
      width={860}
      title={initialValue ? "编辑随机组卷规则" : "新增随机组卷规则"}
      onCancel={onClose}
      destroyOnClose
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={initialValue ? "education:question-bank:exam-rule:update" : "education:question-bank:exam-rule:create"}>
            <Button type="primary" loading={saving} onClick={() => void handleSubmit()}>
              保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form form={form} layout="vertical">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="ruleName" label="规则名称" rules={[{ required: true, message: "请输入规则名称" }, { max: 200, message: "规则名称不能超过200字" }]}>
            <Input placeholder="请输入规则名称" />
          </Form.Item>
          <Form.Item name="bankId" label="所属题库" rules={[{ required: true, message: "请选择所属题库" }]}>
            <Select options={bankSelectOptions} placeholder="请选择题库" searchMode="local" />
          </Form.Item>
          <Form.Item name="certificateId" label="关联证书">
            <Select options={certificateSelectOptions} placeholder="可选" allowClear searchMode="local" />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select
              options={[
                { label: "启用", value: "ACTIVE" },
                { label: "停用", value: "DISABLED" },
              ]}
              searchMode="off"
            />
          </Form.Item>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <Form.Item name="singleNum" label="单选题数">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="singleScore" label="单选分值">
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="multipleNum" label="多选题数">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="multipleScore" label="多选分值">
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="judgeNum" label="判断题数">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="judgeScore" label="判断分值">
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="answerNum" label="解答题数">
            <InputNumber className="w-full" min={0} />
          </Form.Item>
          <Form.Item name="answerScore" label="解答分值">
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Form.Item name="totalScore" label="总分" rules={[{ required: true, message: "请输入总分" }]}>
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="passScore" label="及格分" rules={[{ required: true, message: "请输入及格分" }]}>
            <InputNumber className="w-full" min={0} precision={2} />
          </Form.Item>
          <Form.Item name="examDurationMinutes" label="考试时长（分钟）" rules={[{ required: true, message: "请输入考试时长" }]}>
            <InputNumber className="w-full" min={0} />
          </Form.Item>
        </div>

        <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500字" }]}>
          <Input.TextArea rows={3} placeholder="可填写规则说明" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

/** Render the random exam paper rule management page. */
function ExamPaperRulePage() {
  const [form] = Form.useForm<FilterValues>();
  const [tree, setTree] = useState<QuestionBankTreeItem[]>([]);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [items, setItems] = useState<ExamPaperRuleItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ExamPaperRuleItem | null>(null);

  const certificateSelectOptions = useMemo(() => certificateOptions(certificates), [certificates]);

  async function loadBaseOptions() {
    try {
      const [nextTree, nextCertificates] = await Promise.all([
        fetchQuestionBankTree(),
        fetchCertificateOptions(),
      ]);
      setTree(nextTree);
      setCertificates(nextCertificates);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "基础选项加载失败");
    }
  }

  async function loadItems(nextPage = page, nextPageSize = pageSize) {
    const values = form.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchExamPaperRules({
        keyword: values.keyword?.trim(),
        status: values.status,
        certificateId: values.certificateId,
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(data.page);
      setPageSize(data.pageSize);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "随机组卷规则加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadBaseOptions();
    void loadItems(1, 10);
  }, []);

  const columns = useMemo<TableColumnsType<ExamPaperRuleItem>>(
    () => [
      {
        title: "规则名称",
        dataIndex: "ruleName",
        width: 260,
        render: (value, record) => (
          <div className="max-w-[260px]">
            <div className="truncate font-medium text-slate-800">{value}</div>
            <div className="mt-1 truncate text-xs text-slate-500">{record.bankName || "-"}</div>
          </div>
        ),
      },
      { title: "关联证书", dataIndex: "certificateName", width: 180, render: (value) => value || "-" },
      { title: "单选", key: "single", width: 110, render: (_, record) => `${record.singleNum}题 / ${record.singleScore}分` },
      { title: "多选", key: "multiple", width: 110, render: (_, record) => `${record.multipleNum}题 / ${record.multipleScore}分` },
      { title: "判断", key: "judge", width: 110, render: (_, record) => `${record.judgeNum}题 / ${record.judgeScore}分` },
      { title: "解答", key: "answer", width: 110, render: (_, record) => `${record.answerNum}题 / ${record.answerScore}分` },
      { title: "总分", dataIndex: "totalScore", width: 90 },
      { title: "及格分", dataIndex: "passScore", width: 90 },
      { title: "时长", dataIndex: "examDurationSeconds", width: 100, render: (value) => `${Math.round((value || 0) / 60)}分钟` },
      { title: "状态", dataIndex: "status", width: 90, render: (value) => statusTag(value) },
      { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 150,
        render: (_, record) => (
          <div className="prototype-table-actions">
            <PermissionControl permission="education:question-bank:exam-rule:update">
              <Button size="small" color="default" variant="filled" onClick={() => { setEditingItem(record); setEditorOpen(true); }}>
                编辑
              </Button>
            </PermissionControl>
            <PermissionControl permission="education:question-bank:exam-rule:delete">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={() => {
                  Modal.confirm({
                    title: "删除随机组卷规则",
                    content: `确认删除规则「${record.ruleName}」吗？`,
                    okText: "删除",
                    okButtonProps: { danger: true },
                    cancelText: "取消",
                    onOk: async () => {
                      await deleteExamPaperRule(record.id);
                      message.success("随机组卷规则已删除");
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
        title="随机组卷规则"
        actions={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void loadItems()} loading={loading}>
              刷新
            </Button>
            <PermissionControl permission="education:question-bank:exam-rule:create">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingItem(null); setEditorOpen(true); }}>
                新增规则
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <div className="prototype-filter-card">
        <Form form={form} layout="vertical" onFinish={() => void loadItems(1, pageSize)}>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="规则名称或规则ID" allowClear />
            </Form.Item>
            <Form.Item name="certificateId" label="关联证书">
              <Select options={certificateSelectOptions} placeholder="全部证书" allowClear searchMode="local" />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select
                options={[
                  { label: "启用", value: "ACTIVE" },
                  { label: "停用", value: "DISABLED" },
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

      <DataTable<ExamPaperRuleItem>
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

      <RuleFormModal
        open={editorOpen}
        tree={tree}
        certificates={certificates}
        initialValue={editingItem}
        onClose={() => setEditorOpen(false)}
        onSaved={() => {
          setEditorOpen(false);
          setEditingItem(null);
          void loadItems();
        }}
      />
    </div>
  );
}

export default ExamPaperRulePage;
