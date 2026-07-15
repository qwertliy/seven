import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Alert, Button, ColorPicker, Form, Input, InputNumber, Modal, Popconfirm, Space, Switch, Tag, Tooltip, message, type TableColumnsType } from "antd";
import { Edit3, GripVertical, Search } from "lucide-react";
import DataTable from "@/components/DataTable";
import { useSearchParams } from "react-router-dom";
import {
  deleteWorkTypeCourseName,
  createWorkTypeCourseName,
  fetchWorkTypeCourseNames,
  fetchWorkTypes,
  updateWorkTypeCourseName,
  updateWorkTypeCourseNameStatus,
  type StatusValue,
  type WorkTypeCourseNameFormPayload,
  type WorkTypeCourseNameItem,
  type WorkTypeItem,
} from "@/api/certificates";
import {
  createBusinessSubject,
  createPaymentChannelConfig,
  createReceiptAccount,
  createSystemTag,
  createSystemTagGroup,
  fetchBusinessSubjectOptions,
  fetchBusinessSubjects,
  fetchCrmLeadRule,
  fetchPaymentChannelConfigs,
  fetchReceiptAccountOptions,
  fetchReceiptAccounts,
  setDefaultBusinessSubject,
  setDefaultPaymentChannelConfig,
  fetchSystemTagGroups,
  fetchSystemTags,
  updateBusinessSubject,
  updateBusinessSubjectStatus,
  updateCrmLeadRule,
  updatePaymentChannelConfig,
  updatePaymentChannelConfigStatus,
  updateReceiptAccount,
  updateReceiptAccountStatus,
  updateSystemTag,
  updateSystemTagGroup,
  updateSystemTagGroupStatus,
  type BusinessSubjectItem,
  type CrmLeadRule,
  type LeadRulePayload,
  type PaymentChannelConfigItem,
  type ReceiptAccountItem,
  type ReceiptAccountPayload,
  type ReceiptAccountUpdatePayload,
  type SystemTag,
  type SystemTagGroup,
  type SystemTagGroupPayload,
  type SystemTagPayload,
} from "@/api/crm";
import type { FileAsset } from "@/api/storage";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import FieldManagementPage from "@/pages/settings/FieldManagementPage";
import SiteManagementPage from "@/pages/settings/SiteManagementPage";
import StudentMaterialPage from "@/pages/education/StudentMaterialPage";
import ExamRuleSettingsPanel from "@/pages/settings/ExamRuleSettingsPanel";
import { submitOnEnter } from "@/utils/form";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

const RECEIPT_ACCOUNT_TYPE_OPTIONS = [
  { label: "扫码支付", value: "SCAN_PAY" },
  { label: "对公转账", value: "BANK_TRANSFER" },
];

function normalizeReceiptAccountType(value?: string) {
  return value === "BANK" || !value ? "BANK_TRANSFER" : value;
}

function receiptAccountTypeLabel(value?: string) {
  const normalizedValue = normalizeReceiptAccountType(value);
  return RECEIPT_ACCOUNT_TYPE_OPTIONS.find((item) => item.value === normalizedValue)?.label || value || "-";
}

type SettingsTabKey =
  | "basic"
  | "lead-rule"
  | "rebate"
  | "notification"
  | "receipt-account"
  | "tag"
  | "business-subject"
  | "payment-channel-config"
  | "course-name"
  | "dictionary"
  | "site"
  | "student-material"
  | "exam-rule";

type SystemSettingsExtra = {
  companyName?: string;
  logoFiles?: FileAsset[];
  companyPhone?: string;
  companyAddress?: string;
  assignDelayHours?: number;
  firstContactTimeoutHours?: number;
  noDealRecycleDays?: number;
  assignNoticeEnabled?: boolean;
  followNoticeEnabled?: boolean;
  timeoutNoticeEnabled?: boolean;
  dealNoticeEnabled?: boolean;
  rebateEnabled?: boolean;
  rebateRatio?: number;
  rebateSettleDays?: number;
};

type SystemSettingsFormValues = LeadRulePayload & SystemSettingsExtra;

const SETTINGS_TABS: Array<{
  key: SettingsTabKey;
  label: string;
  permission: string;
}> = [
  { key: "basic", label: "基础设置", permission: "settings:crm-lead-rule" },
  { key: "lead-rule", label: "线索规则", permission: "settings:crm-lead-rule" },
  { key: "rebate", label: "返利规则", permission: "settings:crm-lead-rule" },
  {
    key: "notification",
    label: "消息通知",
    permission: "settings:crm-lead-rule",
  },
  { key: "receipt-account", label: "收款账户", permission: "settings:receipt-account" },
  { key: "tag", label: "标签管理", permission: "settings:tag" },
  { key: "business-subject", label: "主体管理", permission: "settings:business-subject" },
  { key: "payment-channel-config", label: "在线支付配置", permission: "settings:payment-channel-config" },
  { key: "course-name", label: "课程名称管理", permission: "settings:course-name" },
  { key: "dictionary", label: "数据字典", permission: "settings:field" },
  { key: "site", label: "站点管理", permission: "settings:crm-lead-rule" },
  { key: "student-material", label: "学员资料", permission: "education:student-material:menu" },
  { key: "exam-rule", label: "考试规则", permission: "education:exam-rule:menu" },
];

const DEFAULT_EXTRA_SETTINGS: SystemSettingsExtra = {
  companyName: "重庆瀚联教育培训学校",
  logoFiles: [],
  companyPhone: "023-12345678",
  companyAddress: "重庆市渝北区XX路XX号",
  assignDelayHours: 2,
  firstContactTimeoutHours: 4,
  noDealRecycleDays: 30,
  assignNoticeEnabled: true,
  followNoticeEnabled: true,
  timeoutNoticeEnabled: true,
  dealNoticeEnabled: true,
  rebateEnabled: false,
  rebateRatio: 0,
  rebateSettleDays: 30,
};

const selectExtraSettings = (
  settings?: Record<string, unknown> | null
): SystemSettingsExtra => ({
  ...DEFAULT_EXTRA_SETTINGS,
  ...((settings || {}) as Partial<SystemSettingsExtra>),
});

const buildPayload = (
  values: SystemSettingsFormValues,
  currentRule: CrmLeadRule | null
): LeadRulePayload => {
  const extraSettings: SystemSettingsExtra = {
    companyName: values.companyName,
    logoFiles: values.logoFiles || [],
    companyPhone: values.companyPhone,
    companyAddress: values.companyAddress,
    assignDelayHours: values.assignDelayHours,
    firstContactTimeoutHours: values.firstContactTimeoutHours,
    noDealRecycleDays: values.noDealRecycleDays,
    assignNoticeEnabled: values.assignNoticeEnabled,
    followNoticeEnabled: values.followNoticeEnabled,
    timeoutNoticeEnabled: values.timeoutNoticeEnabled,
    dealNoticeEnabled: values.dealNoticeEnabled,
    rebateEnabled: values.rebateEnabled,
    rebateRatio: values.rebateRatio,
    rebateSettleDays: values.rebateSettleDays,
  };

  return {
    autoAssignEnabled: values.autoAssignEnabled,
    autoAssignStrategy: values.autoAssignStrategy,
    recycleEnabled: values.recycleEnabled,
    noFollowRecycleDays: values.noFollowRecycleDays,
    noFollowRecycleReason: values.noFollowRecycleReason,
    maxClaimPerDay: values.maxClaimPerDay,
    maxOwnedLeads: values.maxOwnedLeads,
    claimCooldownMinutes: values.claimCooldownMinutes,
    notifyEnabled: values.notifyEnabled,
    notifyBeforeMinutes: values.notifyBeforeMinutes,
    settings: { ...(currentRule?.settings || {}), ...extraSettings },
    remark: values.remark,
  };
};

/**
 * Render one section card in the unified system settings page.
 */
function SettingsCard({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="mb-5 rounded-[8px] bg-white p-6 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
      <div className="mb-5 border-b border-slate-100 pb-3 text-base font-semibold text-slate-900">
        {title}
      </div>
      {children}
    </section>
  );
}

/**
 * Render a prototype-style settings row with a label, description and control.
 */
function SettingsRow({
  label,
  description,
  children,
}: {
  label: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 border-b border-slate-50 py-4 last:border-b-0 md:flex-row md:items-center">
      <div className="w-full shrink-0 md:w-[200px]">
        <div className="text-sm text-slate-900">{label}</div>
        {description ? (
          <div className="mt-1 text-xs text-slate-500">{description}</div>
        ) : null}
      </div>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

/**
 * Render one compact rule block inside the lead rule tab.
 */
function RulePanel({
  title,
  switchName,
  children,
}: {
  title: string;
  switchName: keyof SystemSettingsFormValues;
  children: ReactNode;
}) {
  return (
    <div className="mb-3 rounded-[8px] bg-slate-50 p-4 last:mb-0">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-900">{title}</div>
        <Form.Item name={switchName} valuePropName="checked" noStyle>
          <Switch />
        </Form.Item>
      </div>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">{children}</div>
    </div>
  );
}

function statusLabel(value?: string) {
  return value === "ACTIVE" ? "启用" : "停用";
}

function createEmptyBusinessSubject(): BusinessSubjectItem {
  return {
    subjectName: "",
    shortName: "",
    legalPerson: "",
    registeredPhone: "",
    sellerTaxNo: "",
    normalInvoiceTypeCode: "02",
    specialInvoiceTypeCode: "01",
    defaultTaxRate: 0,
    goodsCode: "",
    registeredAddress: "",
    bankName: "",
    bankAccount: "",
    taxUserName: "",
    orgCode: "",
    businessCode: "",
    invoiceTerminalCode: "",
    taxDiskNo: "",
    drawer: "",
    checker: "",
    payee: "",
    sellerAddress: "",
    sellerPhone: "",
    sellerBankName: "",
    sellerBankAccount: "",
    paperInvoiceFlag: "N",
    autoSendPdfToStudent: false,
    isDefault: false,
    sortOrder: 0,
    status: "ACTIVE",
    remark: "",
  };
}

function trimBusinessSubjectText(value?: string | null) {
  return value?.trim() || "";
}

function buildBusinessSubjectPayload(base: BusinessSubjectItem, values: BusinessSubjectItem): BusinessSubjectItem {
  return {
    ...base,
    ...values,
    subjectName: trimBusinessSubjectText(values.subjectName),
    shortName: trimBusinessSubjectText(values.shortName),
    legalPerson: trimBusinessSubjectText(values.legalPerson),
    registeredPhone: trimBusinessSubjectText(values.registeredPhone),
    sellerTaxNo: trimBusinessSubjectText(values.sellerTaxNo),
    goodsCode: trimBusinessSubjectText(values.goodsCode),
    registeredAddress: trimBusinessSubjectText(values.registeredAddress),
    bankName: trimBusinessSubjectText(values.bankName),
    bankAccount: trimBusinessSubjectText(values.bankAccount),
    normalInvoiceTypeCode: trimBusinessSubjectText(values.normalInvoiceTypeCode) || "02",
    specialInvoiceTypeCode: trimBusinessSubjectText(values.specialInvoiceTypeCode) || "01",
    paperInvoiceFlag: trimBusinessSubjectText(values.paperInvoiceFlag) || "N",
    status: trimBusinessSubjectText(values.status) || "ACTIVE",
    isDefault: Boolean(values.isDefault),
    autoSendPdfToStudent: Boolean(values.autoSendPdfToStudent),
    sortOrder: values.sortOrder || 0,
    remark: trimBusinessSubjectText(values.remark),
  };
}

function buildBusinessSubjectInvoicePayload(base: BusinessSubjectItem, values: BusinessSubjectItem): BusinessSubjectItem {
  return {
    ...base,
    ...values,
    sellerTaxNo: trimBusinessSubjectText(values.sellerTaxNo),
    goodsCode: trimBusinessSubjectText(values.goodsCode),
    defaultTaxRate: values.defaultTaxRate ?? 0,
    drawer: trimBusinessSubjectText(values.drawer),
    checker: trimBusinessSubjectText(values.checker),
    payee: trimBusinessSubjectText(values.payee),
    sellerAddress: trimBusinessSubjectText(values.sellerAddress),
    sellerPhone: trimBusinessSubjectText(values.sellerPhone),
    sellerBankName: trimBusinessSubjectText(values.sellerBankName),
    sellerBankAccount: trimBusinessSubjectText(values.sellerBankAccount),
    taxUserName: trimBusinessSubjectText(values.taxUserName),
    orgCode: trimBusinessSubjectText(values.orgCode),
    businessCode: trimBusinessSubjectText(values.businessCode),
    invoiceTerminalCode: trimBusinessSubjectText(values.invoiceTerminalCode),
    taxDiskNo: trimBusinessSubjectText(values.taxDiskNo),
  };
}

/**
 * Render the business subject management table and editor modal.
 */
function BusinessSubjectPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<BusinessSubjectItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [advancedModalOpen, setAdvancedModalOpen] = useState(false);
  const [editing, setEditing] = useState<BusinessSubjectItem | null>(null);
  const [form] = Form.useForm<BusinessSubjectItem>();
  const [advancedForm] = Form.useForm<BusinessSubjectItem>();

  const loadList = async () => {
    setLoading(true);
    try {
      const response = await fetchBusinessSubjects({
        keyword: keyword || undefined,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      setPage(response.page);
      setPageSize(response.pageSize);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载主体失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadList();
  }, [page, pageSize, refreshKey]);

  const search = () => {
    setPage(1);
    setRefreshKey((value) => value + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setPage(1);
    setRefreshKey((value) => value + 1);
  };

  const openCreate = () => {
    setEditing(null);
    const maxSortOrder = items.reduce((max, item) => Math.max(max, item.sortOrder || 0), 0);
    form.setFieldsValue({
      ...createEmptyBusinessSubject(),
      sortOrder: maxSortOrder + 1,
    });
    setModalOpen(true);
  };

  const openEdit = (record: BusinessSubjectItem) => {
    setEditing(record);
    form.setFieldsValue({
      ...createEmptyBusinessSubject(),
      ...record,
    });
    setModalOpen(true);
  };

  const openAdvancedConfig = (record: BusinessSubjectItem) => {
    setEditing(record);
    advancedForm.setFieldsValue({
      ...createEmptyBusinessSubject(),
      ...record,
    });
    setAdvancedModalOpen(true);
  };

  const submit = async () => {
    const values = await form.validateFields();
    setLoading(true);
    try {
      const basePayload = editing ? { ...editing } : createEmptyBusinessSubject();
      const payload = buildBusinessSubjectPayload(basePayload, values);
      if (editing?.id) {
        await updateBusinessSubject(editing.id, payload);
      } else {
        await createBusinessSubject(payload);
      }
      messageApi.success(editing ? "主体已更新" : "主体已新增");
      setModalOpen(false);
      form.resetFields();
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存主体失败");
    } finally {
      setLoading(false);
    }
  };

  const submitAdvancedConfig = async () => {
    if (!editing?.id) {
      return;
    }
    const values = await advancedForm.validateFields();
    setLoading(true);
    try {
      await updateBusinessSubject(editing.id, buildBusinessSubjectInvoicePayload(editing, values));
      messageApi.success("开票配置已保存");
      setAdvancedModalOpen(false);
      advancedForm.resetFields();
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存开票配置失败");
    } finally {
      setLoading(false);
    }
  };

  const toggleStatus = async (record: BusinessSubjectItem) => {
    const nextStatus = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      await updateBusinessSubjectStatus(record.id as number, nextStatus);
      messageApi.success(nextStatus === "ACTIVE" ? "主体已启用" : "主体已停用");
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新主体状态失败");
    }
  };

  const setDefault = async (record: BusinessSubjectItem) => {
    try {
      await setDefaultBusinessSubject(record.id as number);
      messageApi.success("默认主体已设置");
      setRefreshKey((value) => value + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "设置默认主体失败");
    }
  };

  const columns: TableColumnsType<BusinessSubjectItem> = [
    { title: "排序", dataIndex: "sortOrder", width: 80 },
    { title: "主体名称", dataIndex: "subjectName", width: 220 },
    { title: "主体简称", dataIndex: "shortName", width: 160 },
    { title: "纳税人识别号", dataIndex: "sellerTaxNo", width: 180 },
    {
      title: "税率",
      dataIndex: "defaultTaxRate",
      width: 100,
      render: (value?: number) => (value === undefined || value === null ? "-" : `${(value * 100).toFixed(2)}%`),
    },
    { title: "普票代码", dataIndex: "normalInvoiceTypeCode", width: 120 },
    { title: "专票代码", dataIndex: "specialInvoiceTypeCode", width: 120 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value?: string, record?: BusinessSubjectItem) => (
        <PermissionControl permission="settings:business-subject:status">
          <Switch
            checked={value === "ACTIVE"}
            checkedChildren="启用"
            unCheckedChildren="停用"
            onChange={() => {
              if (record) {
                void toggleStatus(record);
              }
            }}
          />
        </PermissionControl>
      ),
    },
    {
      title: "默认",
      dataIndex: "isDefault",
      width: 100,
      render: (value?: boolean) => (value ? <Tag color="blue">默认主体</Tag> : "-"),
    },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 180,
      render: (value?: string) => (value ? formatDateTime(value) : "-"),
    },
    {
      title: "操作",
      key: "actions",
      width: 220,
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:business-subject:update">
            <Tooltip title="编辑主体">
              <Button size="small" color="default" variant="filled" icon={<Edit3 size={14} />} onClick={() => openEdit(record)} />
            </Tooltip>
          </PermissionControl>
          <PermissionControl permission="settings:business-subject:default">
            {!record.isDefault ? (
              <Button size="small" color="default" variant="filled" onClick={() => void setDefault(record)}>
                设默认
              </Button>
            ) : null}
          </PermissionControl>
          <PermissionControl permission="settings:business-subject:update">
            <Button size="small" color="default" variant="filled" onClick={() => openAdvancedConfig(record)}>
              开票配置
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {contextHolder}
      <SettingsCard title="主体管理">
        <Alert
          className="mb-4"
          type="info"
          showIcon
          message="主体是支付、收款和开票共用的财务主数据，支付、开票都会基于这里统一管理。"
        />
        <div className="prototype-filter-card mb-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3 xl:grid-cols-4">
            <div>
              <label className="prototype-filter-label">关键词</label>
              <Input
                allowClear
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
                placeholder="主体名称 / 简称 / 纳税人识别号"
                prefix={<Search size={15} className="text-slate-400" />}
                onPressEnter={search}
              />
            </div>
            <div>
              <label className="prototype-filter-label">状态</label>
              <Select
                allowClear
                searchMode="off"
                value={status}
                onChange={setStatus}
                options={[
                  { label: "启用", value: "ACTIVE" },
                  { label: "停用", value: "DISABLED" },
                ]}
              />
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button type="primary" onClick={search}>
              查询
            </Button>
            <Button onClick={resetSearch}>重置</Button>
            <PermissionControl permission="settings:business-subject:create">
              <Button type="primary" onClick={openCreate}>
                新增主体
              </Button>
            </PermissionControl>
          </div>
        </div>
        <div className="prototype-table-card">
          <DataTable<BusinessSubjectItem>
            rowKey="id"
            columns={columns}
            dataSource={items}
            loading={loading}
            pagination={{ current: page, pageSize, total, showSizeChanger: true }}
            scroll={{ x: 1440 }}
            onChange={(pagination) => {
              setPage(pagination.current || 1);
              setPageSize(pagination.pageSize || 10);
            }}
          />
        </div>
      </SettingsCard>
      <Modal
        destroyOnHidden
        width={1100}
        open={modalOpen}
        title={editing ? "编辑主体" : "新增主体"}
        onCancel={() => {
          setModalOpen(false);
          form.resetFields();
        }}
        onOk={submit}
      >
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2 xl:grid-cols-3">
            <Form.Item name="subjectName" label="主体名称" rules={[{ required: true, message: "请输入主体名称" }, { max: 128, message: "主体名称不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入主体名称" />
            </Form.Item>
            <Form.Item name="shortName" label="主体简称" rules={[{ max: 64, message: "主体简称不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入主体简称" />
            </Form.Item>
            <Form.Item name="legalPerson" label="法人" rules={[{ max: 64, message: "法人不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入法人" />
            </Form.Item>
            <Form.Item name="registeredPhone" label="注册电话" rules={[{ max: 64, message: "注册电话不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入注册电话" />
            </Form.Item>
            <Form.Item name="sellerTaxNo" label="纳税人识别号" rules={[{ max: 64, message: "纳税人识别号不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入纳税人识别号" />
            </Form.Item>
            <Form.Item name="defaultTaxRate" label="税率" rules={[{ required: true, message: "请输入税率" }]}>
              <InputNumber min={0} max={1} precision={4} step={0.01} className="w-full" />
            </Form.Item>
            <Form.Item name="goodsCode" label="税收分类编码" rules={[{ max: 64, message: "税收分类编码不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入税收分类编码" />
            </Form.Item>
            <Form.Item name="registeredAddress" label="注册地址" rules={[{ max: 300, message: "注册地址不能超过300个字符" }]}>
              <Input maxLength={300} placeholder="请输入注册地址" />
            </Form.Item>
            <Form.Item name="bankName" label="默认开户行" rules={[{ max: 200, message: "默认开户行不能超过200个字符" }]}>
              <Input maxLength={200} placeholder="请输入默认开户行" />
            </Form.Item>
            <Form.Item name="bankAccount" label="默认银行账号" rules={[{ max: 128, message: "默认银行账号不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入默认银行账号" />
            </Form.Item>
            <Form.Item name="normalInvoiceTypeCode" label="普票代码" rules={[{ required: true, message: "请输入普票代码" }, { max: 8, message: "普票代码不能超过8个字符" }]}>
              <Input maxLength={8} placeholder="请输入普票代码" />
            </Form.Item>
            <Form.Item name="specialInvoiceTypeCode" label="专票代码" rules={[{ required: true, message: "请输入专票代码" }, { max: 8, message: "专票代码不能超过8个字符" }]}>
              <Input maxLength={8} placeholder="请输入专票代码" />
            </Form.Item>
            <Form.Item name="paperInvoiceFlag" label="纸票标识" rules={[{ required: true, message: "请选择纸票标识" }]}>
              <Select searchMode="off" options={[{ label: "否", value: "N" }, { label: "是", value: "Y" }]} />
            </Form.Item>
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
            </Form.Item>
            <Form.Item name="sortOrder" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
              <InputNumber min={0} max={9999} className="w-full" />
            </Form.Item>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-6">
            <Form.Item name="isDefault" valuePropName="checked" className="mb-0">
              <Switch checkedChildren="默认主体" unCheckedChildren="非默认" />
            </Form.Item>
            <Form.Item name="autoSendPdfToStudent" valuePropName="checked" className="mb-0">
              <Switch checkedChildren="PDF自动发送" unCheckedChildren="PDF不发送" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        destroyOnHidden
        width={960}
        open={advancedModalOpen}
        title="开票配置"
        onCancel={() => {
          setAdvancedModalOpen(false);
          advancedForm.resetFields();
        }}
        onOk={submitAdvancedConfig}
      >
        <Form form={advancedForm} layout="vertical" onKeyDown={submitOnEnter(submitAdvancedConfig)}>
          <Alert
            className="mb-4"
            type="info"
            showIcon
            message="发票云自动开票需要维护纳税人识别号、税收分类编码、税率和开票人；税收分类编码会作为 revenueCode 传给发票云。"
          />
          <div className="mb-3 text-sm font-semibold text-slate-700">发票云必填</div>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2 xl:grid-cols-3">
            <Form.Item name="sellerTaxNo" label="纳税人识别号" rules={[{ required: true, message: "请输入纳税人识别号" }, { max: 64, message: "纳税人识别号不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入纳税人识别号" />
            </Form.Item>
            <Form.Item name="goodsCode" label="税收分类编码 revenueCode" rules={[{ required: true, message: "请输入税收分类编码" }, { max: 64, message: "税收分类编码不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入税收分类编码" />
            </Form.Item>
            <Form.Item name="defaultTaxRate" label="税率" rules={[{ required: true, message: "请输入税率" }]}>
              <InputNumber min={0} max={1} precision={4} step={0.01} className="w-full" />
            </Form.Item>
            <Form.Item name="drawer" label="开票人" rules={[{ required: true, message: "请输入开票人" }, { max: 128, message: "开票人不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入开票人" />
            </Form.Item>
            <Form.Item name="checker" label="复核人" rules={[{ max: 128, message: "复核人不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入复核人" />
            </Form.Item>
            <Form.Item name="payee" label="收款人" rules={[{ max: 128, message: "收款人不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入收款人" />
            </Form.Item>
            <Form.Item name="sellerAddress" label="销方地址" rules={[{ max: 300, message: "销方地址不能超过300个字符" }]}>
              <Input maxLength={300} placeholder="请输入销方地址" />
            </Form.Item>
            <Form.Item name="sellerPhone" label="销方电话" rules={[{ max: 64, message: "销方电话不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入销方电话" />
            </Form.Item>
            <Form.Item name="sellerBankName" label="销方开户行" rules={[{ max: 200, message: "销方开户行不能超过200个字符" }]}>
              <Input maxLength={200} placeholder="请输入销方开户行" />
            </Form.Item>
            <Form.Item name="sellerBankAccount" label="销方账号" rules={[{ max: 128, message: "销方账号不能超过128个字符" }]}>
              <Input maxLength={128} placeholder="请输入销方账号" />
            </Form.Item>
          </div>
          <div className="mb-3 text-sm font-semibold text-slate-700">平台兼容字段</div>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2 xl:grid-cols-3">
            <Form.Item name="taxUserName" label="数电账号" rules={[{ max: 64, message: "数电账号不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入数电账号" />
            </Form.Item>
            <Form.Item name="orgCode" label="组织机构编码" rules={[{ max: 64, message: "组织机构编码不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入组织机构编码" />
            </Form.Item>
            <Form.Item name="businessCode" label="业务单元编码" rules={[{ max: 64, message: "业务单元编码不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入业务单元编码" />
            </Form.Item>
            <Form.Item name="invoiceTerminalCode" label="开票终端代码" rules={[{ max: 64, message: "开票终端代码不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入开票终端代码" />
            </Form.Item>
            <Form.Item name="taxDiskNo" label="税控设备编号" rules={[{ max: 64, message: "税控设备编号不能超过64个字符" }]}>
              <Input maxLength={64} placeholder="请输入税控设备编号" />
            </Form.Item>
          </div>
        </Form>
      </Modal>
    </div>
  );
}

function ReceiptAccountPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<ReceiptAccountPayload>();
  const [items, setItems] = useState<ReceiptAccountItem[]>([]);
  const [businessSubjects, setBusinessSubjects] = useState<BusinessSubjectItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ReceiptAccountItem | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchReceiptAccounts({
        keyword: keyword || undefined,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载收款账户失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  useEffect(() => {
    fetchBusinessSubjectOptions().then(setBusinessSubjects).catch(() => setBusinessSubjects([]));
  }, []);

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      businessSubjectId: businessSubjects[0]?.id,
      accountNo: "",
      accountType: "BANK_TRANSFER",
      status: "ACTIVE",
      isDefault: false,
    });
    setModalOpen(true);
  };

  const openEdit = (record: ReceiptAccountItem) => {
    setEditing(record);
    form.resetFields();
    form.setFieldsValue({
      businessSubjectId: record.businessSubjectId,
      accountName: record.accountName,
      bankName: record.bankName,
      accountNo: record.accountNoMasked,
      accountType: normalizeReceiptAccountType(record.accountType),
      isDefault: record.isDefault,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  };

  const submitAccount = async () => {
    const values = await form.validateFields();
    try {
      if (editing) {
        const payload: ReceiptAccountUpdatePayload = { ...values };
        if (!payload.accountNo || payload.accountNo === editing.accountNoMasked) {
          delete payload.accountNo;
        }
        await updateReceiptAccount(editing.id, payload);
        messageApi.success("收款账户已更新");
      } else {
        await createReceiptAccount(values);
        messageApi.success("收款账户已新增");
      }
      setModalOpen(false);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存收款账户失败");
    }
  };

  const changeStatus = async (record: ReceiptAccountItem) => {
    const nextStatus = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      await updateReceiptAccountStatus(record.id, nextStatus);
      messageApi.success(nextStatus === "ACTIVE" ? "收款账户已启用" : "收款账户已停用");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新状态失败");
    }
  };

  const columns: TableColumnsType<ReceiptAccountItem> = [
    { title: "账户名称", dataIndex: "accountName", width: 180 },
    { title: "所属主体", dataIndex: "businessSubjectName", width: 180, render: (value?: string) => value || "-" },
    { title: "开户行", dataIndex: "bankName", width: 180, render: (value?: string) => value || "-" },
    { title: "账号", dataIndex: "accountNoMasked", width: 180, render: (value?: string) => value || "-" },
    { title: "账户类型", dataIndex: "accountType", width: 120, render: (value?: string) => receiptAccountTypeLabel(value) },
    {
      title: "默认",
      dataIndex: "isDefault",
      width: 90,
      render: (value: boolean) => (value ? <Tag color="blue">默认</Tag> : "-"),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={value === "ACTIVE" ? "green" : "default"}>{statusLabel(value)}</Tag>,
    },
    { title: "更新时间", dataIndex: "updatedAt", width: 180, render: formatDateTime },
    {
      title: "操作",
      key: "actions",
      width: 180,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:receipt-account:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEdit(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="settings:receipt-account:status">
            <Button size="small" color={record.status === "ACTIVE" ? "danger" : "default"} variant="filled" onClick={() => changeStatus(record)}>
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {contextHolder}
      <div className="mb-4 rounded-[8px] bg-white p-4 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <Space wrap>
            <Input
              allowClear
              className="w-[240px]"
              placeholder="账户名称 / 开户行 / 账号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            />
            <Select
              allowClear
              searchMode="off"
              className="w-[160px]"
              placeholder="账户状态"
              value={status}
              onChange={setStatus}
              options={[
                { label: "启用", value: "ACTIVE" },
                { label: "停用", value: "DISABLED" },
              ]}
            />
            <Button
              type="primary"
              onClick={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              查询
            </Button>
            <Button
              onClick={() => {
                setKeyword("");
                setStatus(undefined);
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              重置
            </Button>
          </Space>
          <PermissionControl permission="settings:receipt-account:create">
            <Button type="primary" onClick={openCreate}>
              新增账户
            </Button>
          </PermissionControl>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<ReceiptAccountItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Modal
        destroyOnHidden
        open={modalOpen}
        title={editing ? "编辑收款账户" : "新增收款账户"}
        onCancel={() => setModalOpen(false)}
        onOk={submitAccount}
      >
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submitAccount)}>
          <Form.Item name="businessSubjectId" label="所属主体" rules={[{ required: true, message: "请选择所属主体" }]}>
            <Select
              showSearch
              placeholder="请选择主体"
              options={businessSubjects.map((item) => ({ label: item.subjectName, value: item.id }))}
            />
          </Form.Item>
          <Form.Item name="accountName" label="账户名称" rules={[{ required: true, message: "请输入账户名称" }, { max: 128, message: "账户名称不能超过128个字符" }]}>
            <Input placeholder="请输入账户名称" />
          </Form.Item>
          <Form.Item name="bankName" label="开户行" rules={[{ max: 128, message: "开户行不能超过128个字符" }]}>
            <Input placeholder="请输入开户行" />
          </Form.Item>
          <Form.Item
            name="accountNo"
            label="账号"
            rules={[
              { required: !editing, message: "请输入账号" },
              { min: 4, message: "账号至少4位" },
              { max: 128, message: "账号不能超过128个字符" },
            ]}
          >
            <Input placeholder="请输入账号" />
          </Form.Item>
          <Form.Item name="accountType" label="账户类型" rules={[{ required: true, message: "请选择账户类型" }]}>
            <Select searchMode="off" options={RECEIPT_ACCOUNT_TYPE_OPTIONS} />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </Form.Item>
          <Form.Item name="isDefault" valuePropName="checked">
            <Switch checkedChildren="默认" unCheckedChildren="非默认" />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

function createEmptyPaymentChannelConfig(subjectId?: number): PaymentChannelConfigItem {
  return {
    businessSubjectId: subjectId || 0,
    receiptAccountId: undefined,
    configName: "",
    channelType: "CHINAUMS_BILLS_QR",
    isDefault: false,
    status: "ACTIVE",
    sortOrder: 0,
    settings: {
      env: "test",
      apiBase: "https://test-api-open.chinaums.com",
      instMid: "QRPAYDEFAULT",
      requestTimeoutSeconds: 15,
    },
  };
}

function PaymentChannelConfigPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<PaymentChannelConfigItem>();
  const [items, setItems] = useState<PaymentChannelConfigItem[]>([]);
  const [businessSubjects, setBusinessSubjects] = useState<BusinessSubjectItem[]>([]);
  const [receiptAccounts, setReceiptAccounts] = useState<ReceiptAccountItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [subjectId, setSubjectId] = useState<number>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<PaymentChannelConfigItem | null>(null);
  const [configuredPaymentSubjectIds, setConfiguredPaymentSubjectIds] = useState<number[]>([]);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchPaymentChannelConfigs({
        keyword: keyword || undefined,
        status,
        businessSubjectId: subjectId,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载在线支付配置失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  useEffect(() => {
    fetchBusinessSubjectOptions().then(setBusinessSubjects).catch(() => setBusinessSubjects([]));
    fetchReceiptAccountOptions().then(setReceiptAccounts).catch(() => setReceiptAccounts([]));
  }, []);

  const loadConfiguredPaymentSubjectIds = async () => {
    const firstPage = await fetchPaymentChannelConfigs({ page: 1, pageSize: 100 });
    const allItems = [...firstPage.items];
    const totalPages = Math.ceil(firstPage.total / 100);
    for (let nextPage = 2; nextPage <= totalPages; nextPage += 1) {
      const response = await fetchPaymentChannelConfigs({ page: nextPage, pageSize: 100 });
      allItems.push(...response.items);
    }
    const ids = Array.from(new Set(allItems.map((item) => item.businessSubjectId).filter((id): id is number => typeof id === "number")));
    setConfiguredPaymentSubjectIds(ids);
    return ids;
  };

  const paymentSubjectOptions = useMemo(() => {
    const configuredSet = new Set(configuredPaymentSubjectIds);
    if (editing?.id) {
      return businessSubjects.filter((item) => item.id === editing.businessSubjectId || !configuredSet.has(item.id));
    }
    return businessSubjects.filter((item) => !configuredSet.has(item.id));
  }, [businessSubjects, configuredPaymentSubjectIds, editing]);

  const openCreate = async () => {
    try {
      const configuredIds = await loadConfiguredPaymentSubjectIds();
      const configuredSet = new Set(configuredIds);
      const availableSubjects = businessSubjects.filter((item) => !configuredSet.has(item.id));
      if (availableSubjects.length === 0) {
        messageApi.warning("所有主体均已配置在线支付参数，不能重复配置");
        return;
      }
      const defaultSubject = availableSubjects.find((item) => item.isDefault) || availableSubjects[0];
      setEditing(null);
      form.setFieldsValue(createEmptyPaymentChannelConfig(defaultSubject?.id));
      setModalOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载主体配置状态失败");
    }
  };

  const openEdit = async (record: PaymentChannelConfigItem) => {
    try {
      await loadConfiguredPaymentSubjectIds();
      setEditing(record);
      form.setFieldsValue({
        ...record,
        settings: record.settings || {},
      });
      setModalOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载主体配置状态失败");
    }
  };

  const submitConfig = async () => {
    const values = await form.validateFields();
    try {
      if (editing?.id) {
        await updatePaymentChannelConfig(editing.id, values);
        messageApi.success("在线支付配置已更新");
      } else {
        await createPaymentChannelConfig(values);
        messageApi.success("在线支付配置已新增");
      }
      setModalOpen(false);
      setQueryKey((previous) => previous + 1);
      void loadConfiguredPaymentSubjectIds();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存在线支付配置失败");
    }
  };

  const changeStatus = async (record: PaymentChannelConfigItem) => {
    if (!record.id) {
      return;
    }
    const nextStatus = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      await updatePaymentChannelConfigStatus(record.id, nextStatus);
      messageApi.success(nextStatus === "ACTIVE" ? "在线支付配置已启用" : "在线支付配置已停用");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新在线支付配置状态失败");
    }
  };

  const setDefaultConfig = async (record: PaymentChannelConfigItem) => {
    if (!record.id) {
      return;
    }
    try {
      await setDefaultPaymentChannelConfig(record.id);
      messageApi.success("默认在线支付配置已更新");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "设置默认配置失败");
    }
  };

  const columns: TableColumnsType<PaymentChannelConfigItem> = [
    { title: "配置名称", dataIndex: "configName", width: 180, fixed: "left" },
    { title: "所属主体", dataIndex: "businessSubjectName", width: 180, render: (value?: string) => value || "-" },
    { title: "入账账户", dataIndex: "receiptAccountName", width: 200, render: (value?: string) => value || "-" },
    { title: "配置编码", dataIndex: "configCode", width: 160, render: (value?: string) => value || "-" },
    { title: "渠道类型", dataIndex: "channelType", width: 160, render: (value?: string) => value === "CHINAUMS_BILLS_QR" ? "银联商务二维码" : value || "-" },
    { title: "商户号", dataIndex: "merchantNo", width: 160, render: (value?: string) => value || "-" },
    { title: "终端号", dataIndex: "terminalNo", width: 140, render: (value?: string) => value || "-" },
    { title: "来源号", dataIndex: "msgSrcId", width: 140, render: (value?: string) => value || "-" },
    {
      title: "默认",
      dataIndex: "isDefault",
      width: 90,
      render: (value: boolean) => (value ? <Tag color="blue">默认</Tag> : "-"),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={value === "ACTIVE" ? "green" : "default"}>{statusLabel(value)}</Tag>,
    },
    { title: "更新时间", dataIndex: "updatedAt", width: 180, render: formatDateTime },
    {
      title: "操作",
      key: "actions",
      width: 240,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:payment-channel-config:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEdit(record)}>
              编辑
            </Button>
          </PermissionControl>
          {!record.isDefault && record.status === "ACTIVE" ? (
            <PermissionControl permission="settings:payment-channel-config:default">
              <Button size="small" color="default" variant="filled" onClick={() => setDefaultConfig(record)}>
                设默认
              </Button>
            </PermissionControl>
          ) : null}
          <PermissionControl permission="settings:payment-channel-config:status">
            <Button size="small" color={record.status === "ACTIVE" ? "danger" : "default"} variant="filled" onClick={() => changeStatus(record)}>
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {contextHolder}
      <div className="mb-4 rounded-[8px] bg-white p-4 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <Space wrap>
            <Input
              allowClear
              className="w-[240px]"
              placeholder="配置名称 / 商户号 / 主体"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            />
            <Select
              allowClear
              showSearch
              className="w-[200px]"
              placeholder="所属主体"
              value={subjectId}
              onChange={(value) => setSubjectId(value ? Number(value) : undefined)}
              options={businessSubjects.map((item) => ({ label: item.subjectName, value: item.id }))}
            />
            <Select
              allowClear
              searchMode="off"
              className="w-[160px]"
              placeholder="配置状态"
              value={status}
              onChange={setStatus}
              options={[
                { label: "启用", value: "ACTIVE" },
                { label: "停用", value: "DISABLED" },
              ]}
            />
            <Button
              type="primary"
              onClick={() => {
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              查询
            </Button>
            <Button
              onClick={() => {
                setKeyword("");
                setStatus(undefined);
                setSubjectId(undefined);
                setPage(1);
                setQueryKey((previous) => previous + 1);
              }}
            >
              重置
            </Button>
          </Space>
          <PermissionControl permission="settings:payment-channel-config:create">
            <Button type="primary" onClick={openCreate}>
              新增配置
            </Button>
          </PermissionControl>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<PaymentChannelConfigItem>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1790 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Modal
        destroyOnHidden
        open={modalOpen}
        title={editing ? "编辑在线支付配置" : "新增在线支付配置"}
        width={760}
        onCancel={() => setModalOpen(false)}
        onOk={submitConfig}
      >
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submitConfig)}>
          <Form.Item name="businessSubjectId" label="所属主体" rules={[{ required: true, message: "请选择所属主体" }]}>
            <Select
              showSearch
              placeholder="请选择主体"
              disabled={paymentSubjectOptions.length === 0}
              notFoundContent="暂无未配置在线支付参数的主体"
              options={paymentSubjectOptions.map((item) => ({ label: item.subjectName, value: item.id }))}
              onChange={() => form.setFieldValue("receiptAccountId", undefined)}
            />
          </Form.Item>
          <Form.Item shouldUpdate={(previous, current) => previous.businessSubjectId !== current.businessSubjectId} noStyle>
            {({ getFieldValue }) => {
              const currentSubjectId = Number(getFieldValue("businessSubjectId") || 0);
              const accountOptions = receiptAccounts
                .filter((item) => item.status === "ACTIVE" && item.businessSubjectId === currentSubjectId)
                .map((item) => ({
                  label: item.accountNoMasked ? `${item.accountName}（${item.accountNoMasked}）` : item.accountName,
                  value: item.id,
                }));
              return (
                <Form.Item name="receiptAccountId" label="入账收款账户" rules={[{ required: true, message: "请选择入账收款账户" }]}>
                  <Select
                    showSearch
                    placeholder="请选择收款账户"
                    disabled={!currentSubjectId}
                    notFoundContent="当前主体暂无启用收款账户"
                    options={accountOptions}
                  />
                </Form.Item>
              );
            }}
          </Form.Item>
          <Form.Item name="configName" label="配置名称" rules={[{ required: true, message: "请输入配置名称" }, { max: 128, message: "配置名称不能超过128个字符" }]}>
            <Input placeholder="请输入配置名称" />
          </Form.Item>
          <Form.Item name="configCode" label="配置编码" rules={[{ max: 64, message: "配置编码不能超过64个字符" }]}>
            <Input placeholder="留空由系统自动生成" disabled={Boolean(editing?.id)} />
          </Form.Item>
          <Form.Item name="channelType" label="支付渠道" rules={[{ required: true, message: "请选择支付渠道" }]}>
            <Select searchMode="off" options={[{ label: "银联商务二维码", value: "CHINAUMS_BILLS_QR" }]} />
          </Form.Item>
          <div className="mb-3 text-sm font-semibold text-slate-800">商户信息</div>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item name="merchantNo" label="商户号" rules={[{ required: true, message: "请输入商户号" }, { max: 128, message: "商户号不能超过128个字符" }]}>
              <Input placeholder="请输入商户号" />
            </Form.Item>
            <Form.Item name="terminalNo" label="终端号" rules={[{ required: true, message: "请输入终端号" }, { max: 128, message: "终端号不能超过128个字符" }]}>
              <Input placeholder="请输入终端号" />
            </Form.Item>
            <Form.Item name="msgSrcId" label="来源号" rules={[{ required: true, message: "请输入来源号" }, { max: 128, message: "来源号不能超过128个字符" }]}>
              <Input placeholder="请输入来源号" />
            </Form.Item>
            <Form.Item name={["settings", "instMid"]} label="业务类型" rules={[{ required: true, message: "请输入业务类型" }, { max: 64, message: "业务类型不能超过64个字符" }]}>
              <Input placeholder="例如 QRPAYDEFAULT" />
            </Form.Item>
          </div>
          <div className="mb-3 text-sm font-semibold text-slate-800">开放平台参数</div>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item name={["settings", "env"]} label="环境" rules={[{ required: true, message: "请选择环境" }]}>
              <Select
                searchMode="off"
                options={[
                  { label: "测试环境", value: "test" },
                  { label: "生产环境", value: "prod" },
                ]}
              />
            </Form.Item>
            <Form.Item name={["settings", "apiBase"]} label="接口地址" rules={[{ required: true, message: "请输入接口地址" }, { type: "url", message: "请输入合法接口地址" }, { max: 500, message: "接口地址不能超过500个字符" }]}>
              <Input placeholder="请输入银联商务接口地址" />
            </Form.Item>
            <Form.Item name={["settings", "appId"]} label="开放平台 App ID" rules={[{ required: true, message: "请输入开放平台 App ID" }, { max: 128, message: "App ID不能超过128个字符" }]}>
              <Input placeholder="请输入开放平台 App ID" />
            </Form.Item>
            <Form.Item name={["settings", "appKey"]} label="开放平台 App Key" rules={[{ required: true, message: "请输入开放平台 App Key" }, { max: 256, message: "App Key不能超过256个字符" }]}>
              <Input.Password placeholder="请输入开放平台 App Key" />
            </Form.Item>
            <Form.Item name={["settings", "commKey"]} label="通讯密钥" rules={[{ required: true, message: "请输入通讯密钥" }, { max: 256, message: "通讯密钥不能超过256个字符" }]}>
              <Input.Password placeholder="请输入通讯密钥" />
            </Form.Item>
            <Form.Item name={["settings", "requestTimeoutSeconds"]} label="请求超时秒数" rules={[{ required: true, message: "请输入请求超时秒数" }]}>
              <InputNumber min={5} max={120} className="w-full" />
            </Form.Item>
            <Form.Item name={["settings", "orderPaymentTestAmountCent"]} label="测试支付金额（分）" rules={[{ type: "number", min: 1, max: 99999999, message: "请输入1到99999999之间的金额" }]}>
              <InputNumber min={1} max={99999999} precision={0} className="w-full" placeholder="生产环境留空" />
            </Form.Item>
            <Form.Item name="sortOrder" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
              <InputNumber min={0} max={9999} className="w-full" />
            </Form.Item>
          </div>
          <div className="mb-3 text-sm font-semibold text-slate-800">回调参数</div>
          <Form.Item name="notifyUrl" label="回调地址" rules={[{ required: true, message: "请输入支付回调地址" }, { type: "url", message: "请输入合法回调地址" }, { max: 500, message: "回调地址不能超过500个字符" }]}>
            <Input placeholder="请输入支付回调地址" />
          </Form.Item>
          <Form.Item name="returnUrl" label="返回地址" rules={[{ required: true, message: "请输入支付完成返回地址" }, { type: "url", message: "请输入合法返回地址" }, { max: 500, message: "返回地址不能超过500个字符" }]}>
            <Input placeholder="请输入支付完成返回地址" />
          </Form.Item>
          <div className="flex items-center gap-6">
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select searchMode="off" className="w-[160px]" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
            </Form.Item>
            <Form.Item name="isDefault" valuePropName="checked" label="默认配置">
              <Switch checkedChildren="默认" unCheckedChildren="非默认" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

const TAG_MODULE_OPTIONS = [
  { label: "全部", value: "ALL" },
  { label: "线索", value: "LEAD" },
  { label: "客户", value: "CUSTOMER" },
  { label: "话术", value: "SCRIPT" },
];

const TAG_COLOR_PRESETS = [
  "#3D96FF",
  "#22C55E",
  "#F97316",
  "#8B5CF6",
  "#EC4899",
  "#14B8A6",
  "#F59E0B",
  "#6366F1",
  "#EF4444",
  "#06B6D4",
];

function randomTagColor() {
  return TAG_COLOR_PRESETS[Math.floor(Math.random() * TAG_COLOR_PRESETS.length)];
}

function normalizeTagModuleSelection(nextValue: string[], previousValue?: string[]) {
  const next = nextValue || [];
  const previous = previousValue || [];
  if (!next.includes("ALL")) {
    return next;
  }
  if (previous.includes("ALL") && next.length > 1) {
    return next.filter((item) => item !== "ALL");
  }
  return ["ALL"];
}

function colorToHex(value: unknown) {
  if (typeof value === "string") {
    return value;
  }
  if (
    value &&
    typeof value === "object" &&
    "toHexString" in value &&
    typeof (value as { toHexString: () => string }).toHexString === "function"
  ) {
    return (value as { toHexString: () => string }).toHexString();
  }
  return "#3D96FF";
}

function TagManagementPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [groupForm] = Form.useForm<SystemTagGroupPayload>();
  const [tagForm] = Form.useForm<SystemTagPayload>();
  const [groups, setGroups] = useState<SystemTagGroup[]>([]);
  const [tags, setTags] = useState<SystemTag[]>([]);
  const [groupKeyword, setGroupKeyword] = useState("");
  const [tagKeyword, setTagKeyword] = useState("");
  const [selectedGroupId, setSelectedGroupId] = useState<number>();
  const [loadingGroups, setLoadingGroups] = useState(false);
  const [loadingTags, setLoadingTags] = useState(false);
  const [groupModalOpen, setGroupModalOpen] = useState(false);
  const [tagModalOpen, setTagModalOpen] = useState(false);
  const [editingGroup, setEditingGroup] = useState<SystemTagGroup | null>(null);
  const [editingTag, setEditingTag] = useState<SystemTag | null>(null);

  const selectedGroup = groups.find((item) => item.id === selectedGroupId);

  const loadGroups = async (nextSelectedId?: number) => {
    setLoadingGroups(true);
    try {
      const data = await fetchSystemTagGroups({ keyword: groupKeyword || undefined });
      setGroups(data);
      const preferredId = nextSelectedId || selectedGroupId;
      const fallbackId = data[0]?.id;
      setSelectedGroupId(data.some((item) => item.id === preferredId) ? preferredId : fallbackId);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载标签分组失败");
    } finally {
      setLoadingGroups(false);
    }
  };

  const loadTags = async () => {
    if (!selectedGroupId) {
      setTags([]);
      return;
    }
    setLoadingTags(true);
    try {
      const data = await fetchSystemTags(selectedGroupId, { keyword: tagKeyword || undefined });
      setTags(data);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载标签失败");
    } finally {
      setLoadingTags(false);
    }
  };

  useEffect(() => {
    void loadGroups();
  }, []);

  useEffect(() => {
    void loadTags();
  }, [selectedGroupId]);

  const openCreateGroup = () => {
    setEditingGroup(null);
    groupForm.setFieldsValue({ groupName: "", module: ["CUSTOMER"], sort: groups.length, status: "ACTIVE" });
    setGroupModalOpen(true);
  };

  const openEditGroup = (record: SystemTagGroup) => {
    setEditingGroup(record);
    groupForm.setFieldsValue({
      groupName: record.groupName,
      module: record.modules ?? record.module.split(",").filter(Boolean),
      sort: record.sort,
      status: record.status,
      remark: record.remark,
    });
    setGroupModalOpen(true);
  };

  const submitGroup = async () => {
    const values = await groupForm.validateFields();
    try {
      const payload = { ...values, groupName: values.groupName.trim() };
      const saved = editingGroup
        ? await updateSystemTagGroup(editingGroup.id, payload)
        : await createSystemTagGroup(payload);
      messageApi.success(editingGroup ? "标签分组已更新" : "标签分组已新增");
      setGroupModalOpen(false);
      await loadGroups(saved.id);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存标签分组失败");
    }
  };

  const changeGroupStatus = async (record: SystemTagGroup) => {
    const nextStatus = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      await updateSystemTagGroupStatus(record.id, nextStatus);
      messageApi.success(nextStatus === "ACTIVE" ? "标签分组已启用" : "标签分组已停用");
      await loadGroups(record.id);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新分组状态失败");
    }
  };

  const openCreateTag = () => {
    if (!selectedGroupId) {
      messageApi.warning("请先选择标签分组");
      return;
    }
    setEditingTag(null);
    tagForm.setFieldsValue({ tagName: "", color: randomTagColor(), sort: tags.length, status: "ACTIVE" });
    setTagModalOpen(true);
  };

  const openEditTag = (record: SystemTag) => {
    setEditingTag(record);
    tagForm.setFieldsValue({
      tagName: record.tagName,
      color: record.color,
      sort: record.sort,
      status: record.status,
      remark: record.remark,
    });
    setTagModalOpen(true);
  };

  const submitTag = async () => {
    if (!selectedGroupId) {
      return;
    }
    const values = await tagForm.validateFields();
    try {
      const payload = {
        ...values,
        tagName: values.tagName.trim(),
        color: colorToHex(values.color),
      };
      if (editingTag) {
        await updateSystemTag(editingTag.id, payload);
      } else {
        await createSystemTag(selectedGroupId, payload);
      }
      messageApi.success(editingTag ? "标签已更新" : "标签已新增");
      setTagModalOpen(false);
      await loadTags();
      await loadGroups(selectedGroupId);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存标签失败");
    }
  };

  const tagColumns: TableColumnsType<SystemTag> = [
    {
      title: "排序",
      dataIndex: "sort",
      width: 80,
      render: (value: number) => (
        <span className="inline-flex items-center gap-2 text-slate-400">
          <GripVertical size={14} />
          {value}
        </span>
      ),
    },
    { title: "标签名称", dataIndex: "tagName", width: 220 },
    {
      title: "标签颜色",
      dataIndex: "color",
      width: 180,
      render: (value: string) => (
        <span className="inline-flex items-center gap-2">
          <span className="h-4 w-4 rounded-[4px]" style={{ backgroundColor: value }} />
          <span className="text-slate-500">{value}</span>
        </span>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => <Tag color={value === "ACTIVE" ? "green" : "default"}>{statusLabel(value)}</Tag>,
    },
    {
      title: "操作",
      key: "actions",
      width: 120,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:tag:update">
            <Tooltip title="编辑标签">
              <Button size="small" color="default" variant="filled" icon={<Edit3 size={14} />} onClick={() => openEditTag(record)} />
            </Tooltip>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {contextHolder}
      <div className="rounded-[8px] border border-slate-100 bg-white shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <div className="border-b border-slate-100 p-4">
          <PermissionControl permission="settings:tag:create">
            <Button type="primary" onClick={openCreateTag}>
              新增标签
            </Button>
          </PermissionControl>
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-[360px_minmax(0,1fr)]">
          <aside className="border-b border-slate-100 lg:border-b-0 lg:border-r">
            <div className="flex gap-3 p-4">
              <Input
                allowClear
                placeholder="请输入分组名称"
                prefix={<Search size={15} className="text-slate-400" />}
                value={groupKeyword}
                onChange={(event) => setGroupKeyword(event.target.value)}
                onPressEnter={() => void loadGroups()}
              />
              <PermissionControl permission="settings:tag-group:create">
                <Button onClick={openCreateGroup}>新增分组</Button>
              </PermissionControl>
            </div>
            <div className="max-h-[560px] overflow-auto px-2 pb-4">
              {loadingGroups ? <div className="p-4 text-sm text-slate-400">加载中</div> : null}
              {groups.map((item) => (
                <div
                  key={item.id}
                  role="button"
                  tabIndex={0}
                  className={`mb-1 flex w-full items-center justify-between gap-3 rounded-[6px] px-3 py-3 text-left text-sm transition ${
                    selectedGroupId === item.id ? "bg-blue-50 text-[#2F66FF]" : "text-slate-600 hover:bg-slate-50"
                  }`}
                  onClick={() => setSelectedGroupId(item.id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      setSelectedGroupId(item.id);
                    }
                  }}
                >
                  <span className="inline-flex min-w-0 items-center gap-2">
                    <GripVertical size={14} className="shrink-0 text-slate-300" />
                    <span className="truncate">{item.groupName}</span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-2">
                    <PermissionControl permission="settings:tag-group:update">
                      <Tooltip title="编辑分组">
                        <Button
                          size="small"
                          type="text"
                          icon={<Edit3 size={14} />}
                          onClick={(event) => {
                            event.stopPropagation();
                            openEditGroup(item);
                          }}
                        />
                      </Tooltip>
                    </PermissionControl>
                    <PermissionControl permission="settings:tag-group:status">
                      <Switch
                        size="small"
                        checked={item.status === "ACTIVE"}
                        onClick={(_, event) => event.stopPropagation()}
                        onChange={() => void changeGroupStatus(item)}
                      />
                    </PermissionControl>
                  </span>
                </div>
              ))}
            </div>
          </aside>
          <main className="min-w-0 p-4">
            {selectedGroup ? (
              <>
                <div className="mb-5 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
                  <div>
                    <div className="text-xl font-semibold text-slate-900">{selectedGroup.groupName}</div>
                    <div className="mt-2 text-sm text-slate-500">
                      标签数量：{tags.length} 适用对象：{selectedGroup.moduleLabel || selectedGroup.module}
                    </div>
                  </div>
                  <Space wrap>
                    <Input
                      allowClear
                      className="w-[240px]"
                      placeholder="请输入标签名称"
                      prefix={<Search size={15} className="text-slate-400" />}
                      value={tagKeyword}
                      onChange={(event) => setTagKeyword(event.target.value)}
                      onPressEnter={() => void loadTags()}
                    />
                    <Button onClick={() => void loadTags()}>查询</Button>
                    <PermissionControl permission="settings:tag:create">
                      <Button onClick={openCreateTag}>新增标签</Button>
                    </PermissionControl>
                  </Space>
                </div>
                <DataTable<SystemTag>
                  rowKey="id"
                  columns={tagColumns}
                  dataSource={tags}
                  loading={loadingTags}
                  pagination={false}
                  scroll={{ x: 720 }}
                />
              </>
            ) : (
              <div className="flex min-h-[260px] items-center justify-center text-sm text-slate-400">暂无标签分组</div>
            )}
          </main>
        </div>
      </div>
      <Modal
        destroyOnHidden
        open={groupModalOpen}
        title={editingGroup ? "编辑分组" : "新增分组"}
        onCancel={() => setGroupModalOpen(false)}
        onOk={submitGroup}
      >
        <Form form={groupForm} layout="vertical" onKeyDown={submitOnEnter(submitGroup)}>
          <Form.Item name="groupName" label="分组名称" rules={[{ required: true, message: "请输入分组名称" }, { max: 128, message: "分组名称不能超过128个字符" }]}>
            <Input placeholder="请输入分组名称" />
          </Form.Item>
          <Form.Item
            name="module"
            label="适用对象"
            rules={[
              {
                validator: (_, value?: string[]) =>
                  value?.length ? Promise.resolve() : Promise.reject(new Error("请选择适用对象")),
              },
            ]}
          >
            <Select<string[]>
              mode="multiple"
              searchMode="off"
              options={TAG_MODULE_OPTIONS}
              onChange={(value) => {
                groupForm.setFieldValue(
                  "module",
                  normalizeTagModuleSelection(value, groupForm.getFieldValue("module"))
                );
              }}
            />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
            <InputNumber min={0} max={9999} className="w-full" />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        destroyOnHidden
        open={tagModalOpen}
        title={editingTag ? "编辑标签" : "新增标签"}
        onCancel={() => setTagModalOpen(false)}
        onOk={submitTag}
      >
        <Form form={tagForm} layout="vertical" onKeyDown={submitOnEnter(submitTag)}>
          <Form.Item name="tagName" label="标签名称" rules={[{ required: true, message: "请输入标签名称" }, { max: 128, message: "标签名称不能超过128个字符" }]}>
            <Input placeholder="请输入标签名称" />
          </Form.Item>
          <Form.Item name="color" label="标签颜色" rules={[{ required: true, message: "请选择标签颜色" }]}>
            <ColorPicker showText format="hex" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
            <InputNumber min={0} max={9999} className="w-full" />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

type CourseNameFormValues = WorkTypeCourseNameFormPayload;

function CourseNameManagementPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<CourseNameFormValues>();
  const [workTypes, setWorkTypes] = useState<WorkTypeItem[]>([]);
  const [courseNames, setCourseNames] = useState<WorkTypeCourseNameItem[]>([]);
  const [workTypeKeyword, setWorkTypeKeyword] = useState("");
  const [courseKeyword, setCourseKeyword] = useState("");
  const [selectedWorkTypeId, setSelectedWorkTypeId] = useState<number>();
  const [loadingWorkTypes, setLoadingWorkTypes] = useState(false);
  const [loadingCourseNames, setLoadingCourseNames] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<WorkTypeCourseNameItem | null>(null);

  const selectedWorkType = workTypes.find((item) => item.id === selectedWorkTypeId);
  const workTypeOptions = useMemo(
    () => workTypes.map((item) => ({ label: item.name, value: item.id })),
    [workTypes],
  );

  async function loadWorkTypes(nextSelectedId?: number) {
    setLoadingWorkTypes(true);
    try {
      const data = await fetchWorkTypes({ keyword: workTypeKeyword || undefined, status: "ACTIVE" });
      setWorkTypes(data);
      const preferredId = nextSelectedId || selectedWorkTypeId;
      const fallbackId = data.find((item) => item.name.includes("消防设施操作员"))?.id || data[0]?.id;
      setSelectedWorkTypeId(data.some((item) => item.id === preferredId) ? preferredId : fallbackId);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载工种失败");
    } finally {
      setLoadingWorkTypes(false);
    }
  }

  async function loadCourseNames() {
    if (!selectedWorkTypeId) {
      setCourseNames([]);
      return;
    }
    setLoadingCourseNames(true);
    try {
      const data = await fetchWorkTypeCourseNames({
        workTypeId: selectedWorkTypeId,
        keyword: courseKeyword || undefined,
      });
      setCourseNames(data);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载课程名称失败");
    } finally {
      setLoadingCourseNames(false);
    }
  }

  useEffect(() => {
    void loadWorkTypes();
  }, []);

  useEffect(() => {
    void loadCourseNames();
  }, [selectedWorkTypeId]);

  function openCreate() {
    if (!selectedWorkTypeId) {
      messageApi.warning("请先选择工种");
      return;
    }
    setEditingItem(null);
    form.setFieldsValue({
      workTypeId: selectedWorkTypeId,
      courseName: "",
      sort: courseNames.length,
      status: "ACTIVE",
      remark: undefined,
    });
    setModalOpen(true);
  }

  function openEdit(record: WorkTypeCourseNameItem) {
    setEditingItem(record);
    form.setFieldsValue({
      workTypeId: record.workTypeId,
      courseName: record.courseName,
      sort: record.sort,
      status: record.status,
      remark: record.remark,
    });
    setModalOpen(true);
  }

  async function submitCourseName() {
    const values = await form.validateFields();
    const payload: WorkTypeCourseNameFormPayload = {
      ...values,
      courseName: values.courseName.trim(),
      remark: values.remark?.trim() || undefined,
    };
    try {
      const saved = editingItem
        ? await updateWorkTypeCourseName(editingItem.id, payload)
        : await createWorkTypeCourseName(payload);
      messageApi.success(editingItem ? "课程名称已更新" : "课程名称已新增");
      setModalOpen(false);
      if (saved.workTypeId !== selectedWorkTypeId) {
        setSelectedWorkTypeId(saved.workTypeId);
      } else {
        await loadCourseNames();
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存课程名称失败");
    }
  }

  async function changeStatus(record: WorkTypeCourseNameItem) {
    const nextStatus: StatusValue = record.status === "ACTIVE" ? "DISABLED" : "ACTIVE";
    try {
      await updateWorkTypeCourseNameStatus(record.id, nextStatus);
      messageApi.success(nextStatus === "ACTIVE" ? "课程名称已启用" : "课程名称已停用");
      await loadCourseNames();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新课程名称状态失败");
    }
  }

  async function removeCourseName(record: WorkTypeCourseNameItem) {
    try {
      await deleteWorkTypeCourseName(record.id);
      messageApi.success("课程名称已删除");
      await loadCourseNames();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "删除课程名称失败");
    }
  }

  const columns: TableColumnsType<WorkTypeCourseNameItem> = [
    { title: "排序", dataIndex: "sort", width: 80 },
    { title: "课程名称", dataIndex: "courseName", width: 260, fixed: "left" },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: StatusValue) => <Tag color={value === "ACTIVE" ? "green" : "default"}>{statusLabel(value)}</Tag>,
    },
    { title: "备注", dataIndex: "remark", width: 220, render: (value?: string) => value || "-" },
    { title: "更新时间", dataIndex: "updatedAt", width: 180, render: formatDateTime },
    {
      title: "操作",
      key: "actions",
      width: 210,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="settings:course-name:update">
            <Button size="small" color="default" variant="filled" onClick={() => openEdit(record)}>
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="settings:course-name:status">
            <Button size="small" color={record.status === "ACTIVE" ? "danger" : "default"} variant="filled" onClick={() => changeStatus(record)}>
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
          <PermissionControl permission="settings:course-name:delete">
            <Popconfirm title="确认删除该课程名称？" onConfirm={() => removeCourseName(record)}>
              <Button size="small" color="danger" variant="filled">
                删除
              </Button>
            </Popconfirm>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      {contextHolder}
      <div className="rounded-[8px] border border-slate-100 bg-white shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        <div className="grid grid-cols-1 lg:grid-cols-[320px_minmax(0,1fr)]">
          <aside className="border-b border-slate-100 lg:border-b-0 lg:border-r">
            <div className="flex gap-3 p-4">
              <Input
                allowClear
                placeholder="搜索工种"
                prefix={<Search size={15} className="text-slate-400" />}
                value={workTypeKeyword}
                onChange={(event) => setWorkTypeKeyword(event.target.value)}
                onPressEnter={() => void loadWorkTypes()}
              />
              <Button onClick={() => void loadWorkTypes()}>查询</Button>
            </div>
            <div className="max-h-[600px] overflow-auto px-2 pb-4">
              {loadingWorkTypes ? <div className="p-4 text-sm text-slate-400">加载中</div> : null}
              {workTypes.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`mb-1 flex w-full items-center justify-between gap-3 rounded-[6px] px-3 py-3 text-left text-sm transition ${
                    selectedWorkTypeId === item.id ? "bg-blue-50 text-[#2F66FF]" : "text-slate-600 hover:bg-slate-50"
                  }`}
                  onClick={() => setSelectedWorkTypeId(item.id)}
                >
                  <span className="truncate">{item.name}</span>
                  <Tag color={item.status === "ACTIVE" ? "green" : "default"}>{statusLabel(item.status)}</Tag>
                </button>
              ))}
            </div>
          </aside>
          <main className="min-w-0 p-4">
            {selectedWorkType ? (
              <>
                <div className="mb-5 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
                  <div>
                    <div className="text-xl font-semibold text-slate-900">{selectedWorkType.name}</div>
                    <div className="mt-2 text-sm text-slate-500">维护该工种在排课管理中可选的课程名称</div>
                  </div>
                  <Space wrap>
                    <Input
                      allowClear
                      className="w-[240px]"
                      placeholder="搜索课程名称"
                      value={courseKeyword}
                      onChange={(event) => setCourseKeyword(event.target.value)}
                      onPressEnter={() => void loadCourseNames()}
                    />
                    <Button onClick={() => void loadCourseNames()}>查询</Button>
                    <PermissionControl permission="settings:course-name:create">
                      <Button type="primary" onClick={openCreate}>
                        新增课程名称
                      </Button>
                    </PermissionControl>
                  </Space>
                </div>
                <DataTable<WorkTypeCourseNameItem>
                  rowKey="id"
                  columns={columns}
                  dataSource={courseNames}
                  loading={loadingCourseNames}
                  pagination={false}
                  scroll={{ x: 980 }}
                />
              </>
            ) : (
              <div className="flex min-h-[260px] items-center justify-center text-sm text-slate-400">暂无工种</div>
            )}
          </main>
        </div>
      </div>
      <Modal
        destroyOnHidden
        open={modalOpen}
        title={editingItem ? "编辑课程名称" : "新增课程名称"}
        onCancel={() => setModalOpen(false)}
        onOk={submitCourseName}
      >
        <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submitCourseName)}>
          <Form.Item name="workTypeId" label="工种" rules={[{ required: true, message: "请选择工种" }]}>
            <Select showSearch options={workTypeOptions} placeholder="请选择工种" />
          </Form.Item>
          <Form.Item name="courseName" label="课程名称" rules={[{ required: true, message: "请输入课程名称" }, { max: 128, message: "课程名称不能超过128个字符" }]}>
            <Input allowClear placeholder="请输入课程名称" />
          </Form.Item>
          <Form.Item name="sort" label="排序" rules={[{ required: true, message: "请输入排序" }]}>
            <InputNumber min={0} max={9999} className="w-full" />
          </Form.Item>
          <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
            <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
          </Form.Item>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过1000个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

/**
 * Unified system settings page, matching the settings prototype tabs.
 */
function SystemSettingsPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<SystemSettingsFormValues>();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user } = useAuth();
  const [loading, setLoading] = useState(false);
  const [currentRule, setCurrentRule] = useState<CrmLeadRule | null>(null);

  const canViewRule = hasPermission(user, "settings:crm-lead-rule");
  const canUpdateRule = hasPermission(user, "settings:crm-lead-rule:update");
  const visibleTabs = useMemo(
    () => SETTINGS_TABS.filter((item) => hasPermission(user, item.permission)),
    [user]
  );
  const requestedTab = searchParams.get("tab") as SettingsTabKey | null;
  const activeTab = visibleTabs.some((item) => item.key === requestedTab)
    ? requestedTab!
    : visibleTabs[0]?.key || "basic";

  const loadRule = async () => {
    if (!canViewRule) {
      return;
    }
    setLoading(true);
    try {
      const rule = await fetchCrmLeadRule();
      const extraSettings = selectExtraSettings(rule.settings);
      setCurrentRule(rule);
      form.setFieldsValue({ ...rule, ...extraSettings });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载系统设置失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadRule();
  }, [canViewRule]);

  useEffect(() => {
    if (requestedTab !== activeTab) {
      setSearchParams({ tab: activeTab }, { replace: true });
    }
  }, [activeTab, requestedTab, setSearchParams]);

  const submit = async () => {
    if (!canUpdateRule) {
      return;
    }
    setLoading(true);
    try {
      const values = await form.validateFields();
      const nextRule = await updateCrmLeadRule(
        buildPayload(values, currentRule)
      );
      setCurrentRule(nextRule);
      messageApi.success("系统设置已保存");
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "保存系统设置失败"
      );
    } finally {
      setLoading(false);
    }
  };

  const renderBasicSettings = () => (
    <SettingsCard title="基础信息">
      <SettingsRow label="公司名称" description="显示在系统标题和合同中">
        <Form.Item
          name="companyName"
          rules={[
            { required: true, message: "请输入公司名称" },
            { max: 100, message: "公司名称不能超过100个字符" },
          ]}
          className="mb-0 max-w-[360px]"
        >
          <Input placeholder="请输入公司名称" />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="系统Logo" description="建议尺寸 200x60 像素">
        <Form.Item name="logoFiles" className="mb-0">
          <FileUploader
            bizType="system-logo"
            buttonText="上传Logo"
            maxCount={1}
            visibility="PUBLIC"
            showFileList
          />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="联系电话" description="显示在合同和通知中">
        <Form.Item
          name="companyPhone"
          rules={[{ max: 30, message: "联系电话不能超过30个字符" }]}
          className="mb-0 max-w-[360px]"
        >
          <Input placeholder="请输入联系电话" />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="公司地址">
        <Form.Item
          name="companyAddress"
          rules={[{ max: 200, message: "公司地址不能超过200个字符" }]}
          className="mb-0 max-w-[520px]"
        >
          <Input placeholder="请输入公司地址" />
        </Form.Item>
      </SettingsRow>
    </SettingsCard>
  );

  const renderLeadRules = () => (
    <SettingsCard title="线索分配规则">
      <RulePanel title="自动分配规则" switchName="autoAssignEnabled">
        <Form.Item
          label="分配方式"
          name="autoAssignStrategy"
          rules={[{ required: true, message: "请选择分配方式" }]}
          className="mb-0"
        >
          <Select
            searchMode="off"
            options={[
              { label: "轮流分配", value: "ROUND_ROBIN" },
              { label: "按容量分配", value: "LOAD_BALANCE" },
            ]}
          />
        </Form.Item>
        <Form.Item
          label="销售容量上限"
          name="maxOwnedLeads"
          rules={[{ required: true, message: "请输入销售容量上限" }]}
          className="mb-0"
        >
          <InputNumber min={0} max={10000} className="w-full" />
        </Form.Item>
        <Form.Item
          label="自动分配延迟（小时）"
          name="assignDelayHours"
          rules={[{ required: true, message: "请输入自动分配延迟" }]}
          className="mb-0"
        >
          <InputNumber min={0} max={240} className="w-full" />
        </Form.Item>
      </RulePanel>
      <RulePanel title="线索回收规则" switchName="recycleEnabled">
        <Form.Item
          label="首次联系超时（小时）"
          name="firstContactTimeoutHours"
          rules={[{ required: true, message: "请输入首次联系超时" }]}
          className="mb-0"
        >
          <InputNumber min={0} max={720} className="w-full" />
        </Form.Item>
        <Form.Item
          label="无跟进回收（天）"
          name="noFollowRecycleDays"
          rules={[{ required: true, message: "请输入无跟进回收天数" }]}
          className="mb-0"
        >
          <InputNumber min={0} max={365} className="w-full" />
        </Form.Item>
        <Form.Item
          label="未成交回收（天）"
          name="noDealRecycleDays"
          rules={[{ required: true, message: "请输入未成交回收天数" }]}
          className="mb-0"
        >
          <InputNumber min={0} max={3650} className="w-full" />
        </Form.Item>
      </RulePanel>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Form.Item
          label="每日领取上限"
          name="maxClaimPerDay"
          rules={[{ required: true, message: "请输入每日领取上限" }]}
        >
          <InputNumber min={0} max={1000} className="w-full" />
        </Form.Item>
        <Form.Item
          label="领取冷却分钟"
          name="claimCooldownMinutes"
          rules={[{ required: true, message: "请输入领取冷却分钟" }]}
        >
          <InputNumber min={0} max={10080} className="w-full" />
        </Form.Item>
        <Form.Item
          label="回收原因"
          name="noFollowRecycleReason"
          rules={[{ max: 128, message: "回收原因不能超过128个字符" }]}
        >
          <Input placeholder="例如 超期未跟进自动回收" />
        </Form.Item>
      </div>
    </SettingsCard>
  );

  const renderRebateRules = () => (
    <SettingsCard title="返利规则">
      <SettingsRow label="启用返利">
        <Form.Item
          name="rebateEnabled"
          valuePropName="checked"
          className="mb-0"
        >
          <Switch />
        </Form.Item>
      </SettingsRow>
      <SettingsRow
        label="默认返利比例"
        description="用于后续合伙人返利模块的默认值"
      >
        <Form.Item name="rebateRatio" className="mb-0 max-w-[240px]">
          <InputNumber
            min={0}
            max={100}
            precision={2}
            addonAfter="%"
            className="w-full"
          />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="结算周期" description="成交后默认可结算天数">
        <Form.Item name="rebateSettleDays" className="mb-0 max-w-[240px]">
          <InputNumber min={0} max={365} addonAfter="天" className="w-full" />
        </Form.Item>
      </SettingsRow>
    </SettingsCard>
  );

  const renderNotifications = () => (
    <SettingsCard title="通知设置">
      <SettingsRow label="线索分配通知" description="线索分配给销售时发送通知">
        <Form.Item
          name="assignNoticeEnabled"
          valuePropName="checked"
          className="mb-0"
        >
          <Switch />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="跟进提醒通知" description="到达跟进时间时发送提醒">
        <Form.Item
          name="notifyEnabled"
          valuePropName="checked"
          className="mb-0"
        >
          <Switch />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="提前提醒分钟">
        <Form.Item
          name="notifyBeforeMinutes"
          rules={[{ required: true, message: "请输入提前提醒分钟" }]}
          className="mb-0 max-w-[240px]"
        >
          <InputNumber min={0} max={10080} className="w-full" />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="超时预警通知" description="线索超时未跟进时通知主管">
        <Form.Item
          name="timeoutNoticeEnabled"
          valuePropName="checked"
          className="mb-0"
        >
          <Switch />
        </Form.Item>
      </SettingsRow>
      <SettingsRow label="成交通知" description="新成交时通知相关人员">
        <Form.Item
          name="dealNoticeEnabled"
          valuePropName="checked"
          className="mb-0"
        >
          <Switch />
        </Form.Item>
      </SettingsRow>
    </SettingsCard>
  );

  const renderActiveTab = () => {
    if (activeTab === "dictionary") {
      return <FieldManagementPage embedded />;
    }
    if (activeTab === "site") {
      return <SiteManagementPage />;
    }
    if (activeTab === "student-material") {
      return <StudentMaterialPage embedded />;
    }
    if (activeTab === "exam-rule") {
      return <ExamRuleSettingsPanel />;
    }
    if (activeTab === "receipt-account") {
      return <ReceiptAccountPanel />;
    }
    if (activeTab === "tag") {
      return <TagManagementPanel />;
    }
    if (activeTab === "business-subject") {
      return <BusinessSubjectPanel />;
    }
    if (activeTab === "payment-channel-config") {
      return <PaymentChannelConfigPanel />;
    }
    if (activeTab === "course-name") {
      return <CourseNameManagementPanel />;
    }
    if (activeTab === "lead-rule") {
      return renderLeadRules();
    }
    if (activeTab === "rebate") {
      return renderRebateRules();
    }
    if (activeTab === "notification") {
      return renderNotifications();
    }
    return renderBasicSettings();
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="系统设置"
        actions={
          !["dictionary", "site", "student-material", "exam-rule", "receipt-account", "tag", "business-subject", "payment-channel-config", "course-name"].includes(activeTab) ? (
            <PermissionControl permission="settings:crm-lead-rule:update">
              <Button type="primary" loading={loading} onClick={submit}>
                保存设置
              </Button>
            </PermissionControl>
          ) : null
        }
      />
      <div className="mb-5 flex flex-wrap gap-2 rounded-[8px] bg-white p-2 shadow-[0_2px_12px_rgba(0,0,0,0.04)]">
        {visibleTabs.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`rounded-[8px] px-5 py-2.5 text-sm transition ${
              activeTab === item.key
                ? "bg-[#4A90E2] text-white"
                : "text-slate-500 hover:bg-slate-50 hover:text-[#4A90E2]"
            }`}
            onClick={() => setSearchParams({ tab: item.key })}
          >
            {item.label}
          </button>
        ))}
      </div>
      {["dictionary", "site", "student-material", "exam-rule", "receipt-account", "tag", "business-subject", "payment-channel-config", "course-name"].includes(activeTab) ? (
        renderActiveTab()
      ) : (
        <Form
          form={form}
          layout="vertical"
          disabled={!canUpdateRule}
          onKeyDown={canUpdateRule ? submitOnEnter(submit) : undefined}
        >
          {renderActiveTab()}
        </Form>
      )}
    </div>
  );
}

export default SystemSettingsPage;
