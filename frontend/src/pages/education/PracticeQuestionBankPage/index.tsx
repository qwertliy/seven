import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, Modal, Tag, message, type TableColumnsType } from "antd";
import { Pencil, Power, RotateCcw, Search } from "lucide-react";
import { PlusOutlined } from "@ant-design/icons";
import DataTable from "@/components/DataTable";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  createQuestionBank,
  fetchQuestionBankTree,
  fetchQuestionBanks,
  updateQuestionBank,
  updateQuestionBankStatus,
  type QuestionBankItem,
  type QuestionBankPayload,
  type QuestionBankTreeItem,
  type StatusValue,
} from "@/api/questionBank";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import ApplicationDateShortcutBar, { type ApplicationDateRangeValue } from "@/components/finance/ApplicationDateShortcutBar";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  bankType?: string | "ALL";
  certificateId?: number | "ALL";
  status?: StatusValue | "ALL";
};

type BankFormValues = {
  bankName?: string;
  bankType?: string;
  certificateIds?: number[];
  status?: StatusValue;
  remark?: string;
};

type DrawerState = { type: "none" } | { type: "create" } | { type: "edit"; record: QuestionBankItem };

const BANK_TYPE_OPTIONS = [
  { label: "全部题库类型", value: "ALL" },
  { label: "基础题库", value: "BASIC" },
  { label: "冲刺题库", value: "SPRINT" },
  { label: "专项题库", value: "SPECIAL" },
];

const BANK_TYPE_LABELS: Record<string, string> = {
  BASIC: "基础题库",
  SPRINT: "冲刺题库",
  SPECIAL: "专项题库",
};

const STATUS_OPTIONS = [
  { label: "全部状态", value: "ALL" },
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

const STATUS_LABELS: Record<StatusValue, string> = {
  ACTIVE: "启用",
  DISABLED: "停用",
};

function statusTag(status: StatusValue) {
  return <StatusTag variant={status === "ACTIVE" ? "success" : "danger"} label={STATUS_LABELS[status]} />;
}

function bankTypeTag(bankType: string) {
  const variant = bankType === "BASIC" ? "info" : bankType === "SPRINT" ? "warning" : "danger";
  return <StatusTag variant={variant} label={BANK_TYPE_LABELS[bankType] || bankType} />;
}

function normalizeFilterValue<T>(value: T | "ALL" | undefined) {
  return value === "ALL" ? undefined : value;
}

function normalizePinyin(value: string) {
  return value.replace(/\s+/g, "").toUpperCase();
}

function generateBankCode(bankName?: string, certificateIds?: number[], bankType?: string) {
  const normalizedName = bankName?.trim() || "BANK";
  const prefix = normalizePinyin(normalizedName).replace(/[^A-Z0-9]/g, "").slice(0, 8) || "BANK";
  const typeCode = (bankType || "BASIC").slice(0, 1).toUpperCase();
  const certCode = certificateIds?.length ? String(certificateIds[0]).padStart(4, "0") : "0000";
  return `PQB${typeCode}${certCode}${prefix}`;
}

function buildPayload(values: BankFormValues): QuestionBankPayload {
  const certificateIds = Array.isArray(values.certificateIds) ? values.certificateIds : [];
  return {
    bankCode: generateBankCode(values.bankName, certificateIds, values.bankType),
    bankName: values.bankName?.trim() || "",
    bankType: values.bankType || "BASIC",
    certificateIds,
    status: values.status || "ACTIVE",
    remark: values.remark?.trim() || undefined,
  };
}

function resolveCertificateOptions(certificates: CertificateOptionItem[]) {
  return certificates.map((item) => ({ label: item.label, value: item.id }));
}

function BankFormDrawer({
  state,
  certificates,
  onClose,
  onSaved,
}: {
  state: DrawerState;
  certificates: CertificateOptionItem[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<BankFormValues>();
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (state.type === "none") {
      form.resetFields();
      return;
    }
    if (state.type === "create") {
      form.setFieldsValue({ bankType: "BASIC", status: "ACTIVE", certificateIds: [] });
      return;
    }
    form.setFieldsValue({
      bankName: state.record.bankName,
      bankType: state.record.bankType,
      certificateIds: state.record.certificateIds ?? [],
      status: state.record.status,
      remark: state.record.remark,
    });
  }, [form, state]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload = buildPayload(values);
      if (state.type === "edit") {
        await updateQuestionBank(state.record.id, payload);
      } else {
        await createQuestionBank(payload);
      }
      message.success(state.type === "edit" ? "题库已配置" : "题库已创建");
      onSaved();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Drawer
      open={state.type !== "none"}
      title={state.type === "edit" ? "配置题库" : "新建题库"}
      width={860}
      onClose={onClose}
      destroyOnClose
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={state.type === "edit" ? "education:practice-question-bank:update" : "education:practice-question-bank:create"}>
            <Button type="primary" loading={saving} onClick={() => void handleSubmit()}>
              保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form form={form} layout="vertical" initialValues={{ bankType: "BASIC", status: "ACTIVE", certificateIds: [] }}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Form.Item name="bankName" label="题库名称" rules={[{ required: true, message: "请输入题库名称" }, { max: 200, message: "题库名称不能超过200字" }]}>
            <Input placeholder="请输入题库名称" />
          </Form.Item>
          <Form.Item name="bankType" label="题库类型" rules={[{ required: true, message: "请选择题库类型" }]}>
            <Select options={BANK_TYPE_OPTIONS} searchMode="off" placeholder="请选择题库类型" allowClear={false} />
          </Form.Item>
          <Form.Item name="certificateIds" label="适用证书">
            <Select
              mode="multiple"
              options={resolveCertificateOptions(certificates)}
              searchMode="local"
              allowClear
              maxTagCount="responsive"
              placeholder="请选择适用证书"
            />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select options={STATUS_OPTIONS} searchMode="off" placeholder="请选择状态" allowClear={false} />
          </Form.Item>
        </div>
        <Form.Item name="remark" label="备注" rules={[{ max: 500, message: "备注不能超过500字" }]}>
          <Input.TextArea rows={4} placeholder="请输入备注" />
        </Form.Item>
      </Form>
    </Drawer>
  );
}

function PracticeQuestionBankPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [items, setItems] = useState<QuestionBankItem[]>([]);
  const [banks, setBanks] = useState<QuestionBankTreeItem[]>([]);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [rangeKey, setRangeKey] = useState<"all" | "today" | "week" | "month" | "quarter" | "year">("all");
  const [dateRange, setDateRange] = useState<ApplicationDateRangeValue>(null);
  const [drawerState, setDrawerState] = useState<DrawerState>({ type: "none" });
  const initialFilters: FilterValues = {
    bankType: "ALL",
    certificateId: "ALL",
    status: "ALL",
  };

  async function loadCertificates() {
    try {
      setCertificates(await fetchCertificateOptions());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "证书选项加载失败");
    }
  }

  async function loadBanks() {
    try {
      setBanks(await fetchQuestionBankTree());
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库统计加载失败");
    }
  }

  async function loadItems(nextPage = page, nextPageSize = pageSize, nextRange: ApplicationDateRangeValue = dateRange) {
    const values = filterForm.getFieldsValue();
    setLoading(true);
    try {
      const data = await fetchQuestionBanks({
        keyword: values.keyword?.trim(),
        bankType: normalizeFilterValue(values.bankType),
        certificateId: normalizeFilterValue(values.certificateId),
        status: normalizeFilterValue(values.status),
        ...((nextRange?.[0] && nextRange?.[1])
          ? {
              updatedAfter: nextRange[0].format("YYYY-MM-DDTHH:mm:ss"),
              updatedBefore: nextRange[1].format("YYYY-MM-DDTHH:mm:ss"),
            }
          : {}),
        page: nextPage,
        pageSize: nextPageSize,
      });
      setItems(data.items);
      setPage(data.page);
      setPageSize(data.pageSize);
      setTotal(data.total);
    } catch (error) {
      message.error(error instanceof Error ? error.message : "题库列表加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadCertificates();
    void loadBanks();
    void loadItems(1, 10, null);
  }, []);

  const metrics = useMemo(() => {
    const totalCount = banks.length;
    const activeCount = banks.filter((item) => item.status === "ACTIVE").length;
    const sprintCount = banks.filter((item) => item.bankType === "SPRINT").length;
    const questionCount = banks.reduce((sum, item) => sum + (item.questionCount || 0), 0);
    return [
      { label: "题库总数", value: `${totalCount}` },
      { label: "启用题库", value: `${activeCount}` },
      { label: "冲刺题库", value: `${sprintCount}` },
      { label: "题目总数", value: `${questionCount}` },
    ];
  }, [banks]);

  const columns = useMemo<TableColumnsType<QuestionBankItem>>(
    () => [
      {
        title: "题库名称",
        dataIndex: "bankName",
        width: 260,
        render: (value: string) => <div className="max-w-[260px] truncate font-medium text-slate-800">{value}</div>,
      },
      { title: "题库类型", dataIndex: "bankType", width: 120, render: (value) => bankTypeTag(value) },
      {
        title: "适用标签",
        dataIndex: "certificateNames",
        width: 260,
        render: (value?: string[]) => {
          const names = value ?? [];
          if (!names.length) return <span className="text-slate-400">全部证书</span>;
          return (
            <div className="flex flex-wrap gap-1">
              {names.map((name) => (
                <Tag key={name} color="blue" className="mr-0">
                  {name}
                </Tag>
              ))}
            </div>
          );
        },
      },
      { title: "科目数", dataIndex: "subjectCount", width: 90 },
      { title: "章节数", dataIndex: "chapterCount", width: 90 },
      { title: "题目数", dataIndex: "questionCount", width: 90 },
      { title: "冲刺题数", dataIndex: "sprintQuestionCount", width: 100 },
      { title: "可组卷题数", dataIndex: "examEnabledQuestionCount", width: 110 },
      { title: "状态", dataIndex: "status", width: 90, render: (value: StatusValue) => statusTag(value) },
      { title: "更新时间", dataIndex: "updatedAt", width: 170, render: (value?: string) => formatDateTime(value) },
      {
        title: "操作",
        key: "actions",
        width: 180,
        render: (_, record) => {
          const nextStatus: StatusValue = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
          return (
            <div className="prototype-table-actions">
              <PermissionControl permission="education:practice-question-bank:update">
                <Button size="small" color="default" variant="filled" icon={<Pencil size={14} />} onClick={() => setDrawerState({ type: "edit", record })}>
                  配置
                </Button>
              </PermissionControl>
              <PermissionControl permission="education:practice-question-bank:update-status">
                <Button
                  size="small"
                  color={record.status === "ACTIVE" ? "danger" : "default"}
                  variant="filled"
                  icon={<Power size={14} />}
                  onClick={() => {
                    Modal.confirm({
                      title: record.status === "ACTIVE" ? "停用题库" : "启用题库",
                      content: `确认${record.status === "ACTIVE" ? "停用" : "启用"}题库「${record.bankName}」吗？`,
                      okText: record.status === "ACTIVE" ? "停用" : "启用",
                      okButtonProps: { danger: record.status === "ACTIVE" },
                      cancelText: "取消",
                      onOk: async () => {
                        await updateQuestionBankStatus(record.id, nextStatus);
                        message.success(record.status === "ACTIVE" ? "题库已停用" : "题库已启用");
                        void loadItems(page, pageSize);
                      },
                    });
                  }}
                >
                  {record.status === "ACTIVE" ? "停用" : "启用"}
                </Button>
              </PermissionControl>
            </div>
          );
        },
      },
    ],
    [page, pageSize, banks],
  );

  return (
    <div className="prototype-page-shell">
      <PageHeader title="练习题库" />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {metrics.map((item) => (
          <MetricCard key={item.label} value={item.value} label={item.label} />
        ))}
      </div>

      <div className="prototype-filter-card mb-4 flex items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <PermissionControl permission="education:practice-question-bank:create">
            <Button type="primary" icon={<PlusOutlined />} onClick={() => setDrawerState({ type: "create" })}>
              新建题库
            </Button>
          </PermissionControl>
          <Button icon={<RotateCcw size={14} />} onClick={() => void loadItems(page, pageSize)} loading={loading}>
            刷新
          </Button>
        </div>
      </div>

      <div className="prototype-filter-card">
        <Form
          form={filterForm}
          layout="vertical"
          initialValues={initialFilters}
          onFinish={() => void loadItems(1, 10, dateRange)}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
            <Form.Item name="keyword" label="关键词">
              <Input placeholder="题库名称" allowClear />
            </Form.Item>
            <Form.Item name="bankType" label="题库类型">
              <Select options={BANK_TYPE_OPTIONS} searchMode="off" allowClear={false} />
            </Form.Item>
            <Form.Item name="certificateId" label="适用证书">
              <Select
                options={[{ label: "全部证书", value: "ALL" }, ...certificates.map((item) => ({ label: item.label, value: item.id }))]}
                searchMode="local"
                allowClear={false}
              />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select options={STATUS_OPTIONS} searchMode="off" allowClear={false} />
            </Form.Item>
          </div>
          <div className="mt-2 flex justify-end gap-2">
            <Button icon={<Search size={14} />} type="primary" htmlType="submit" loading={loading}>
              查询
            </Button>
            <Button
              onClick={() => {
                filterForm.resetFields();
                setRangeKey("all");
                setDateRange(null);
                void loadItems(1, 10, null);
              }}
            >
              重置
            </Button>
          </div>
        </Form>
      </div>

      <ApplicationDateShortcutBar
        rangeKey={rangeKey}
        range={dateRange}
        startPlaceholder="更新时间开始"
        endPlaceholder="更新时间结束"
        onRangeKeyChange={setRangeKey}
        onRangeChange={setDateRange}
        onSearch={(range) => {
          setDateRange(range ?? null);
          void loadItems(1, 10, range ?? null);
        }}
        onReset={() => {
          filterForm.resetFields();
          setRangeKey("all");
          setDateRange(null);
          void loadItems(1, 10, null);
        }}
      />

      <DataTable<QuestionBankItem>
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

      <BankFormDrawer
        state={drawerState}
        certificates={certificates}
        onClose={() => setDrawerState({ type: "none" })}
        onSaved={() => {
          setDrawerState({ type: "none" });
          void loadItems(page, pageSize);
        }}
      />
    </div>
  );
}

export default PracticeQuestionBankPage;
