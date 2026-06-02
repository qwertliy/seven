import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Alert, Button, Collapse, Form, Input, InputNumber, Modal, Space, Switch, Tag, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import { useSearchParams } from "react-router-dom";
import {
  createReceiptAccount,
  fetchInvoiceSubjects,
  fetchCrmLeadRule,
  fetchReceiptAccounts,
  updateInvoiceSubjects,
  updateCrmLeadRule,
  updateReceiptAccount,
  updateReceiptAccountStatus,
  type CrmLeadRule,
  type LeadRulePayload,
  type InvoiceSubjectItem,
  type ReceiptAccountItem,
  type ReceiptAccountPayload,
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

type SettingsTabKey =
  | "basic"
  | "lead-rule"
  | "rebate"
  | "notification"
  | "receipt-account"
  | "invoice-subject"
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
  { key: "invoice-subject", label: "开票主体", permission: "settings:invoice-subject" },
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

function createEmptyInvoiceSubject(): InvoiceSubjectItem {
  return {
    subjectName: "",
    sellerTaxNo: "",
    normalInvoiceTypeCode: "02",
    specialInvoiceTypeCode: "01",
    defaultTaxRate: 0,
    goodsCode: "",
    paperInvoiceFlag: "N",
    autoSendPdfToStudent: false,
    isDefault: false,
    sortOrder: 0,
    status: "ACTIVE",
  };
}

function ReceiptAccountPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<ReceiptAccountPayload>();
  const [items, setItems] = useState<ReceiptAccountItem[]>([]);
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

  const openCreate = () => {
    setEditing(null);
    form.setFieldsValue({ accountType: "BANK", status: "ACTIVE", isDefault: false });
    setModalOpen(true);
  };

  const openEdit = (record: ReceiptAccountItem) => {
    setEditing(record);
    form.setFieldsValue({
      accountName: record.accountName,
      bankName: record.bankName,
      accountNo: "",
      accountType: record.accountType || "BANK",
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
        await updateReceiptAccount(editing.id, values);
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
    { title: "开户行", dataIndex: "bankName", width: 180, render: (value?: string) => value || "-" },
    { title: "账号", dataIndex: "accountNoMasked", width: 180, render: (value?: string) => value || "-" },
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
              { required: true, message: editing ? "请重新输入账号后保存" : "请输入账号" },
              { min: 4, message: "账号至少4位" },
              { max: 128, message: "账号不能超过128个字符" },
            ]}
          >
            <Input placeholder={editing ? "为安全起见，编辑时请重新输入账号" : "请输入账号"} />
          </Form.Item>
          <Form.Item name="accountType" label="账户类型" rules={[{ required: true, message: "请选择账户类型" }]}>
            <Select searchMode="off" options={[{ label: "银行账户", value: "BANK" }]} />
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

function InvoiceSubjectPanel() {
  const [messageApi, contextHolder] = message.useMessage();
  const [form] = Form.useForm<{ subjects: InvoiceSubjectItem[] }>();
  const [loading, setLoading] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const data = await fetchInvoiceSubjects();
      form.setFieldsValue({ subjects: data.items.length ? data.items : [createEmptyInvoiceSubject()] });
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票主体失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const submitSubjects = async () => {
    const values = await form.validateFields();
    const subjects = values.subjects || [];
    if (!subjects.length) {
      messageApi.warning("请至少填写一个开票主体");
      return;
    }
    setLoading(true);
    try {
      const result = await updateInvoiceSubjects(subjects);
      form.setFieldsValue({ subjects: result.items });
      messageApi.success("开票主体已保存");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存开票主体失败");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      {contextHolder}
      <SettingsCard title="开票主体">
        <Alert
          className="mb-4"
          type="info"
          showIcon
          message="自动开票按主体读取税号、税率和税收分类编码。未配置完整时审批仍可提交，但自动开票会进入异常队列。"
        />
        <Form form={form} layout="vertical" disabled={loading}>
          <Form.List name="subjects">
            {(fields, { add, remove }) => (
              <div className="space-y-3">
                {fields.map((field) => (
                  <div key={field.key} className="rounded-[8px] border border-slate-200 bg-slate-50 p-4">
                    <div className="mb-3 flex items-center justify-between gap-3">
                      <div className="text-sm font-semibold text-slate-900">开票主体 {field.name + 1}</div>
                      <Button danger size="small" onClick={() => remove(field.name)} disabled={fields.length <= 1}>
                        删除
                      </Button>
                    </div>
                    <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2 xl:grid-cols-4">
                      <Form.Item name={[field.name, "subjectName"]} label="主体名称" rules={[{ required: true, message: "请输入主体名称" }]}>
                        <Input maxLength={128} />
                      </Form.Item>
                      <Form.Item name={[field.name, "sellerTaxNo"]} label="纳税人识别号">
                        <Input maxLength={64} />
                      </Form.Item>
                      <Form.Item name={[field.name, "defaultTaxRate"]} label="税率" rules={[{ required: true, message: "请输入税率" }]}>
                        <InputNumber min={0} max={1} precision={4} step={0.01} className="w-full" />
                      </Form.Item>
                      <Form.Item name={[field.name, "goodsCode"]} label="税收分类编码">
                        <Input maxLength={64} />
                      </Form.Item>
                      <Form.Item name={[field.name, "normalInvoiceTypeCode"]} label="普票代码" rules={[{ required: true, message: "请输入普票代码" }]}>
                        <Input maxLength={8} />
                      </Form.Item>
                      <Form.Item name={[field.name, "specialInvoiceTypeCode"]} label="专票代码" rules={[{ required: true, message: "请输入专票代码" }]}>
                        <Input maxLength={8} />
                      </Form.Item>
                      <Form.Item name={[field.name, "status"]} label="状态" rules={[{ required: true, message: "请选择状态" }]}>
                        <Select searchMode="off" options={[{ label: "启用", value: "ACTIVE" }, { label: "停用", value: "DISABLED" }]} />
                      </Form.Item>
                      <div className="flex items-center gap-6 pb-6 pt-7">
                        <Form.Item name={[field.name, "isDefault"]} valuePropName="checked" noStyle>
                          <Switch checkedChildren="默认" unCheckedChildren="非默认" />
                        </Form.Item>
                        <Form.Item name={[field.name, "autoSendPdfToStudent"]} valuePropName="checked" noStyle>
                          <Switch checkedChildren="PDF发送" unCheckedChildren="暂不发送" />
                        </Form.Item>
                      </div>
                    </div>
                    <Collapse
                      ghost
                      size="small"
                      items={[{
                        key: "advanced",
                        label: "百望高级配置",
                        children: (
                          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2 xl:grid-cols-4">
                            <Form.Item name={[field.name, "taxUserName"]} label="数电账号"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "orgCode"]} label="组织机构编码"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "businessCode"]} label="业务单元编码"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "invoiceTerminalCode"]} label="开票终端代码"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "taxDiskNo"]} label="税控设备编号"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "drawer"]} label="开票人"><Input maxLength={128} /></Form.Item>
                            <Form.Item name={[field.name, "checker"]} label="复核人"><Input maxLength={128} /></Form.Item>
                            <Form.Item name={[field.name, "payee"]} label="收款人"><Input maxLength={128} /></Form.Item>
                            <Form.Item name={[field.name, "sellerAddress"]} label="销方地址"><Input maxLength={300} /></Form.Item>
                            <Form.Item name={[field.name, "sellerPhone"]} label="销方电话"><Input maxLength={64} /></Form.Item>
                            <Form.Item name={[field.name, "sellerBankName"]} label="销方开户行"><Input maxLength={200} /></Form.Item>
                            <Form.Item name={[field.name, "sellerBankAccount"]} label="销方账号"><Input maxLength={128} /></Form.Item>
                          </div>
                        ),
                      }]}
                    />
                  </div>
                ))}
                <div className="flex gap-2">
                  <Button onClick={() => add(createEmptyInvoiceSubject())}>新增主体</Button>
                  <PermissionControl permission="settings:invoice-subject:update">
                    <Button type="primary" loading={loading} onClick={submitSubjects}>
                      保存配置
                    </Button>
                  </PermissionControl>
                </div>
              </div>
            )}
          </Form.List>
        </Form>
      </SettingsCard>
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
    if (activeTab === "invoice-subject") {
      return <InvoiceSubjectPanel />;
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
          !["dictionary", "site", "student-material", "exam-rule", "receipt-account", "invoice-subject"].includes(activeTab) ? (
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
      {["dictionary", "site", "student-material", "exam-rule", "receipt-account", "invoice-subject"].includes(activeTab) ? (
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
