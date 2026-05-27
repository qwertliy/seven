import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, Card, Form, Input, InputNumber, Modal, Space, Spin, Switch, Tabs, Tag, Tooltip, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { fetchUsers, type UserListItem } from "@/api/auth";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import type { OptionItem } from "@/api/crm";
import {
  createSystemSupplierPaymentAccount,
  deleteSystemSupplierPaymentAccount,
  fetchSystemSupplierDetail,
  fetchSystemSupplierOrders,
  saveSystemSupplierPrices,
  setSystemSupplierEnabled,
  setSystemSupplierPaymentAccountDefault,
  updateSystemSupplier,
  updateSystemSupplierPaymentAccount,
  type SystemSupplier,
  type SystemSupplierOrder,
  type SystemSupplierPaymentAccount,
  type SystemSupplierPaymentAccountPayload,
  type SystemSupplierPayload,
} from "@/api/system";
import { dateTimeOrDash, enumLabel, textOrDash, userOptions } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import "./index.css";

type SupplierBaseFormValues = Omit<SystemSupplierPayload, "productPrices">;
type SupplierPriceFormValues = Pick<SystemSupplierPayload, "productPrices">;
type AccountFormValues = SystemSupplierPaymentAccountPayload;
type SupplierPriceField = {
  key: number;
  name: number;
  fieldKey?: number;
};

const supplierTypeOptions = [
  { label: "外培机构", value: "OUTSOURCED_TRAINING" },
  { label: "实操场地", value: "PRACTICE_SITE" },
  { label: "鉴定机构", value: "APPRAISAL_ORG" },
  { label: "服务商", value: "SERVICE_PROVIDER" },
  { label: "其他", value: "OTHER" },
];

const statusOptions = [
  { label: "待完善", value: "DRAFT" },
  { label: "合作中", value: "ACTIVE" },
  { label: "已停用", value: "DISABLED" },
];

const accountStatusOptions = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

const priceStatusOptions = [
  { label: "生效中", value: "ACTIVE" },
  { label: "已停用", value: "DISABLED" },
];

function supplierStatusVariant(value?: string) {
  if (value === "ACTIVE") return "success";
  if (value === "DISABLED") return "danger";
  return "warning";
}

function expenseStatusVariant(value?: string) {
  if (value === "PAID" || value === "APPROVED") return "success";
  if (value === "PAY_FAILED" || value === "APPROVAL_REJECTED") return "danger";
  if (value) return "warning";
  return "info";
}

function toProductPricePayload(prices: SystemSupplier["productPrices"]): SystemSupplierPayload["productPrices"] {
  return prices.map((price) => ({
    productId: price.productId,
    supplyPrice: Number(price.supplyPrice || 0),
    priceUnit: price.priceUnit || "人",
    effectiveStartAt: price.effectiveStartAt,
    effectiveEndAt: price.effectiveEndAt,
    status: price.status || "ACTIVE",
    remark: price.remark,
  }));
}

function buildBasePayload(values: SupplierBaseFormValues, detail: SystemSupplier): SystemSupplierPayload {
  return {
    ...values,
    paymentAccountSnapshot: detail.paymentAccountSnapshot || {},
    qualificationFiles: detail.qualificationFiles || [],
    productPrices: toProductPricePayload(detail.productPrices || []),
  };
}

function SystemSupplierDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const supplierId = Number(params.id);
  const [messageApi, contextHolder] = message.useMessage();
  const [detail, setDetail] = useState<SystemSupplier | null>(null);
  const [loading, setLoading] = useState(false);
  const [baseSaving, setBaseSaving] = useState(false);
  const [priceSaving, setPriceSaving] = useState(false);
  const [products, setProducts] = useState<CourseProductOption[]>([]);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [accountModalOpen, setAccountModalOpen] = useState(false);
  const [accountEditing, setAccountEditing] = useState<SystemSupplierPaymentAccount | null>(null);
  const [accountSaving, setAccountSaving] = useState(false);
  const [orders, setOrders] = useState<SystemSupplierOrder[]>([]);
  const [orderLoading, setOrderLoading] = useState(false);
  const [orderKeyword, setOrderKeyword] = useState("");
  const [orderPage, setOrderPage] = useState(1);
  const [orderPageSize, setOrderPageSize] = useState(10);
  const [orderTotal, setOrderTotal] = useState(0);
  const [orderQueryKey, setOrderQueryKey] = useState(0);
  const [baseForm] = Form.useForm<SupplierBaseFormValues>();
  const [priceForm] = Form.useForm<SupplierPriceFormValues>();
  const [accountForm] = Form.useForm<AccountFormValues>();

  const ownerOptions = useMemo(
    () => userOptions(users.map<OptionItem>((item) => ({ id: item.id, name: item.realName || item.username }))),
    [users],
  );

  const productOptions = useMemo(
    () =>
      products.map((item) => ({
        value: item.id,
        title: `${item.productName}（${item.productCode}）`,
        salePrice: item.salePrice,
        isAgreementPrice: item.isAgreementPrice,
        label: (
          <div className="min-w-0 py-1">
            <div className="whitespace-normal break-words text-sm leading-5 text-slate-800">{item.productName}</div>
            <div className="mt-0.5 text-xs leading-4 text-slate-500">
              {item.productCode} · {item.isAgreementPrice ? "协议价" : formatCurrency(item.salePrice)}
            </div>
          </div>
        ),
      })),
    [products],
  );

  const applyDetailForms = (next: SystemSupplier) => {
    baseForm.setFieldsValue({
      supplierName: next.supplierName,
      supplierType: next.supplierType,
      unifiedSocialCreditCode: next.unifiedSocialCreditCode,
      contactName: next.contactName,
      contactPhone: next.contactPhone,
      address: next.address,
      settlementCycle: next.settlementCycle,
      ownerId: next.ownerId,
      status: next.status,
      remark: next.remark,
    });
    priceForm.setFieldsValue({ productPrices: toProductPricePayload(next.productPrices || []) });
  };

  const loadDetail = async () => {
    if (!supplierId) return;
    setLoading(true);
    try {
      const next = await fetchSystemSupplierDetail(supplierId);
      setDetail(next);
      applyDetailForms(next);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商详情失败");
    } finally {
      setLoading(false);
    }
  };

  const loadStaticOptions = async () => {
    try {
      const [productResult, userResult] = await Promise.all([
        fetchCourseProductOptions({ status: "ON_SHELF", page: 1, pageSize: 100 }),
        fetchUsers(),
      ]);
      setProducts(productResult.items);
      setUsers(userResult.items);
    } catch {
      setProducts([]);
      setUsers([]);
    }
  };

  const loadOrders = async () => {
    if (!supplierId) return;
    setOrderLoading(true);
    try {
      const response = await fetchSystemSupplierOrders(supplierId, {
        keyword: orderKeyword || undefined,
        page: orderPage,
        pageSize: orderPageSize,
      });
      setOrders(response.items);
      setOrderTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载关联订单失败");
    } finally {
      setOrderLoading(false);
    }
  };

  useEffect(() => {
    void loadDetail();
    void loadStaticOptions();
  }, [supplierId]);

  useEffect(() => {
    void loadOrders();
  }, [supplierId, orderPage, orderPageSize, orderQueryKey]);

  const submitBase = async () => {
    if (!detail) return;
    const values = await baseForm.validateFields();
    setBaseSaving(true);
    try {
      const next = await updateSystemSupplier(detail.id, buildBasePayload(values, detail));
      setDetail(next);
      applyDetailForms(next);
      messageApi.success("基础信息已保存");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存基础信息失败");
    } finally {
      setBaseSaving(false);
    }
  };

  const submitPrices = async () => {
    if (!detail) return;
    const values = await priceForm.validateFields();
    setPriceSaving(true);
    try {
      const next = await saveSystemSupplierPrices(detail.id, values.productPrices || []);
      setDetail(next);
      applyDetailForms(next);
      messageApi.success("供应产品已保存");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存供应产品失败");
    } finally {
      setPriceSaving(false);
    }
  };

  const toggleStatus = async () => {
    if (!detail) return;
    try {
      const next = await setSystemSupplierEnabled(detail.id, detail.status !== "ACTIVE");
      setDetail(next);
      applyDetailForms(next);
      messageApi.success(detail.status === "ACTIVE" ? "供应商已停用" : "供应商已启用");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新供应商状态失败");
    }
  };

  const openCreateAccount = () => {
    if (!detail) return;
    setAccountEditing(null);
    accountForm.resetFields();
    accountForm.setFieldsValue({ status: "ACTIVE", isDefault: (detail.paymentAccounts || []).length === 0 });
    setAccountModalOpen(true);
  };

  const openEditAccount = (record: SystemSupplierPaymentAccount) => {
    setAccountEditing(record);
    accountForm.setFieldsValue({
      accountName: record.accountName,
      taxpayerNo: record.taxpayerNo,
      accountNo: record.accountNo,
      bankName: record.bankName,
      isDefault: record.isDefault,
      status: record.status,
      remark: record.remark,
    });
    setAccountModalOpen(true);
  };

  const submitAccount = async () => {
    if (!detail) return;
    const values = await accountForm.validateFields();
    setAccountSaving(true);
    try {
      if (accountEditing) {
        await updateSystemSupplierPaymentAccount(detail.id, accountEditing.id, values);
        messageApi.success("收款账户已更新");
      } else {
        await createSystemSupplierPaymentAccount(detail.id, values);
        messageApi.success("收款账户已新增");
      }
      setAccountModalOpen(false);
      await loadDetail();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存收款账户失败");
    } finally {
      setAccountSaving(false);
    }
  };

  const removeAccount = async (record: SystemSupplierPaymentAccount) => {
    if (!detail) return;
    Modal.confirm({
      title: "删除收款账户",
      content: `确认删除收款账户「${record.accountName}」吗？`,
      okText: "删除",
      okButtonProps: { danger: true },
      cancelText: "取消",
      onOk: async () => {
        await deleteSystemSupplierPaymentAccount(detail.id, record.id);
        messageApi.success("收款账户已删除");
        await loadDetail();
      },
    });
  };

  const setDefaultAccount = async (record: SystemSupplierPaymentAccount) => {
    if (!detail) return;
    try {
      await setSystemSupplierPaymentAccountDefault(detail.id, record.id);
      messageApi.success("默认账户已更新");
      await loadDetail();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "设置默认账户失败");
    }
  };

  const submitOrderSearch = () => {
    setOrderPage(1);
    setOrderQueryKey((value) => value + 1);
  };

  const priceColumns = (remove: (index: number | number[]) => void): TableColumnsType<SupplierPriceField> => [
    {
      title: "产品",
      dataIndex: "productId",
      fixed: "left",
      width: 320,
      render: (_, field) => (
        <Form.Item name={[field.name, "productId"]} className="mb-0" rules={[{ required: true, message: "请选择产品" }]}>
          <Select
            showSearch
            popupMatchSelectWidth={620}
            optionLabelProp="title"
            placeholder="请选择产品"
            options={productOptions}
            onChange={() => {
              priceForm.validateFields([["productPrices", field.name, "supplyPrice"]]).catch(() => undefined);
            }}
          />
        </Form.Item>
      ),
    },
    {
      title: "供应价格",
      dataIndex: "supplyPrice",
      width: 150,
      render: (_, field) => (
        <Form.Item
          name={[field.name, "supplyPrice"]}
          className="mb-0"
          rules={[
            { required: true, message: "请输入供应价格" },
            {
              validator: async (_, value) => {
                const productId = priceForm.getFieldValue(["productPrices", field.name, "productId"]);
                const product = productOptions.find((item) => item.value === productId);
                if (!product || product.isAgreementPrice || product.salePrice === undefined || product.salePrice === null || value === undefined || value === null) return;
                if (Number(value) > Number(product.salePrice)) {
                  throw new Error("供应价格不能高于产品销售价");
                }
              },
            },
          ]}
        >
          <InputNumber className="w-full" min={0} precision={2} />
        </Form.Item>
      ),
    },
    {
      title: "计价单位",
      dataIndex: "priceUnit",
      width: 130,
      render: (_, field) => (
        <Form.Item name={[field.name, "priceUnit"]} className="mb-0" rules={[{ max: 32, message: "计价单位不能超过 32 个字符" }]}>
          <Input placeholder="人" />
        </Form.Item>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 140,
      render: (_, field) => (
        <Form.Item name={[field.name, "status"]} className="mb-0" initialValue="ACTIVE" rules={[{ required: true, message: "请选择状态" }]}>
          <Select searchMode="off" options={priceStatusOptions} />
        </Form.Item>
      ),
    },
    {
      title: "备注",
      dataIndex: "remark",
      width: 260,
      render: (_, field) => (
        <Form.Item name={[field.name, "remark"]} className="mb-0" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
          <Input placeholder="请输入备注" />
        </Form.Item>
      ),
    },
    {
      title: "操作",
      width: 90,
      fixed: "right",
      render: (_, field) => (
        <PermissionControl permission="system:supplier-product:manage">
          <Button size="small" onClick={() => remove(field.name)}>
            移除
          </Button>
        </PermissionControl>
      ),
    },
  ];

  const accountColumns: TableColumnsType<SystemSupplierPaymentAccount> = [
    { title: "户名", dataIndex: "accountName", fixed: "left", width: 170 },
    { title: "纳税人识别号", dataIndex: "taxpayerNo", width: 180, render: textOrDash },
    { title: "账户", dataIndex: "accountNo", width: 210 },
    { title: "开户行", dataIndex: "bankName", width: 210 },
    {
      title: "默认",
      dataIndex: "isDefault",
      width: 90,
      render: (value: boolean) => (value ? <Tag color="green">默认</Tag> : "-"),
    },
    { title: "状态", dataIndex: "statusLabel", width: 100 },
    { title: "备注", dataIndex: "remark", width: 180, render: textOrDash },
    {
      title: "操作",
      key: "actions",
      width: 220,
      fixed: "right",
      render: (_, record) => (
        <PermissionControl permission="system:supplier:payment-account:manage">
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => openEditAccount(record)}>
              编辑
            </Button>
            {!record.isDefault && record.status === "ACTIVE" ? (
              <Button size="small" color="default" variant="filled" onClick={() => void setDefaultAccount(record)}>
                设默认
              </Button>
            ) : null}
            <Button size="small" color="danger" variant="filled" onClick={() => void removeAccount(record)}>
              删除
            </Button>
          </div>
        </PermissionControl>
      ),
    },
  ];

  const orderColumns: TableColumnsType<SystemSupplierOrder> = [
    { title: "订单编号", dataIndex: "orderNo", fixed: "left", width: 200, render: textOrDash },
    {
      title: "学员",
      dataIndex: "customerName",
      width: 160,
      render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.customerName} phone={record.phone} />,
    },
    { title: "手机号", dataIndex: "phone", width: 140, render: textOrDash },
    {
      title: "产品",
      dataIndex: "productName",
      width: 240,
      ellipsis: { showTitle: false },
      render: (value?: string, record?: SystemSupplierOrder) => (
        <Tooltip title={record?.productName || value || "-"}>
          <span>{value || "-"}</span>
        </Tooltip>
      ),
    },
    { title: "成交金额", dataIndex: "amount", width: 120, render: (value?: number) => formatCurrency(value) },
    { title: "已收金额", dataIndex: "paidAmount", width: 120, render: (value?: number) => formatCurrency(value) },
    { title: "订单状态", dataIndex: "status", width: 120, render: (value?: string) => enumLabel({}, "C_ORDER_STATUS", value) },
    { title: "支付状态", dataIndex: "paymentStatus", width: 120, render: (value?: string) => enumLabel({}, "C_PAYMENT_STATUS", value) },
    { title: "供应产品", dataIndex: "supplierProductNameSnapshot", width: 180, render: textOrDash },
    { title: "供应价格", dataIndex: "supplierPriceSnapshot", width: 120, render: (value?: number) => formatCurrency(value) },
    {
      title: "供应商支出",
      dataIndex: "supplierExpensePaymentStatus",
      width: 150,
      render: (value?: string, record?: SystemSupplierOrder) => {
        if (record?.supplierExpenseNo) {
          return <StatusTag variant={expenseStatusVariant(value)} label={`${record.supplierExpenseNo} ${value ? enumLabel({}, "SUPPLIER_EXPENSE_PAYMENT_STATUS", value) : ""}`} />;
        }
        if (record?.supplierExpenseApplicationNo) {
          return <StatusTag variant={expenseStatusVariant(record.supplierExpenseApprovalStatus)} label={`${record.supplierExpenseApplicationNo} ${enumLabel({}, "REFUND_APPROVAL_STATUS", record.supplierExpenseApprovalStatus)}`} />;
        }
        return <StatusTag variant="info" label="未支出" />;
      },
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} />,
    },
    { title: "成交时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];

  if (!supplierId) {
    return <div className="p-6 text-slate-500">供应商参数不正确</div>;
  }

  return (
    <div>
      {contextHolder}
      <PageHeader
        title={(
          <Space>
            <Button className="supplier-detail-back-btn" onClick={() => navigate("/system/suppliers")}>
              <i className="bi bi-arrow-left" />
            </Button>
            供应商配置
          </Space>
        )}
        actions={(
          <Space wrap>
            {detail ? <StatusTag variant={supplierStatusVariant(detail.status)} label={detail.statusLabel || detail.status} /> : null}
            {detail ? (
              <PermissionControl permission={detail.status === "ACTIVE" ? "system:supplier:disable" : "system:supplier:enable"}>
                <Button color={detail.status === "ACTIVE" ? "danger" : "default"} variant="filled" onClick={() => void toggleStatus()}>
                  {detail.status === "ACTIVE" ? "停用" : "启用"}
                </Button>
              </PermissionControl>
            ) : null}
          </Space>
        )}
      />
      <Spin spinning={loading}>
        {detail ? (
          <Card className="supplier-summary-card mb-4">
            <div className="supplier-summary-title-row">
              <span className="supplier-summary-icon"><i className="bi bi-building" /></span>
              <span className="text-lg font-semibold">{detail.supplierName}</span>
              <StatusTag variant={supplierStatusVariant(detail.status)} label={detail.statusLabel || detail.status} />
            </div>
            <div className="supplier-summary-meta">
              <span><i className="bi bi-upc-scan mr-1" />{detail.supplierCode}</span>
              <span><i className="bi bi-tags mr-1" />{detail.supplierTypeLabel || detail.supplierType}</span>
              <span><i className="bi bi-person mr-1" />{detail.contactName || "-"}</span>
              <span><i className="bi bi-telephone mr-1" />{detail.contactPhone || "-"}</span>
              <span><i className="bi bi-boxes mr-1" />{detail.productPrices?.length || 0} 个供应产品</span>
            </div>
          </Card>
        ) : null}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div className="min-w-0">
            <Tabs
              className="supplier-detail-tabs"
              items={[
                {
                  key: "base",
                  label: <span><i className="bi bi-info-circle mr-1" />基础信息</span>,
                  children: (
                    <Card>
                      <Form form={baseForm} layout="vertical">
                        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
                          <Form.Item name="supplierName" label="供应商名称" rules={[{ required: true, message: "请输入供应商名称" }, { max: 200, message: "供应商名称不能超过 200 个字符" }]}>
                            <Input placeholder="请输入供应商名称" />
                          </Form.Item>
                          <Form.Item name="supplierType" label="供应商类型" rules={[{ required: true, message: "请选择供应商类型" }]}>
                            <Select searchMode="off" options={supplierTypeOptions} />
                          </Form.Item>
                          <Form.Item name="status" label="合作状态" rules={[{ required: true, message: "请选择合作状态" }]}>
                            <Select searchMode="off" options={statusOptions} />
                          </Form.Item>
                          <Form.Item name="ownerId" label="负责人">
                            <Select allowClear showSearch placeholder="请选择负责人" options={ownerOptions} />
                          </Form.Item>
                          <Form.Item name="unifiedSocialCreditCode" label="统一社会信用代码" rules={[{ max: 64, message: "统一社会信用代码不能超过 64 个字符" }]}>
                            <Input placeholder="请输入统一社会信用代码" />
                          </Form.Item>
                          <Form.Item name="settlementCycle" label="结算周期" rules={[{ max: 32, message: "结算周期不能超过 32 个字符" }]}>
                            <Input placeholder="例如：月结 / 次月10日前" />
                          </Form.Item>
                          <Form.Item name="contactName" label="联系人" rules={[{ max: 64, message: "联系人不能超过 64 个字符" }]}>
                            <Input placeholder="请输入联系人" />
                          </Form.Item>
                          <Form.Item name="contactPhone" label="联系电话" rules={[{ max: 32, message: "联系电话不能超过 32 个字符" }]}>
                            <Input placeholder="请输入联系电话" />
                          </Form.Item>
                          <Form.Item className="md:col-span-2" name="address" label="地址" rules={[{ max: 500, message: "地址不能超过 500 个字符" }]}>
                            <Input placeholder="请输入地址" />
                          </Form.Item>
                          <Form.Item className="md:col-span-2" name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
                            <Input.TextArea rows={4} placeholder="请输入备注" />
                          </Form.Item>
                        </div>
                        <div className="flex justify-end gap-3">
                          <Button onClick={() => detail && applyDetailForms(detail)}>重置</Button>
                          <PermissionControl permission="system:supplier:update">
                            <Button type="primary" loading={baseSaving} onClick={() => void submitBase()}>
                              保存基础信息
                            </Button>
                          </PermissionControl>
                        </div>
                      </Form>
                    </Card>
                  ),
                },
                {
                  key: "products",
                  label: <span><i className="bi bi-boxes mr-1" />供应产品</span>,
                  children: (
                    <Card
                      title="供应产品"
                      extra={(
                        <PermissionControl permission="system:supplier-product:manage">
                          <Button type="primary" onClick={() => priceForm.setFieldValue("productPrices", [...(priceForm.getFieldValue("productPrices") || []), { priceUnit: "人", status: "ACTIVE" }])}>
                            <i className="bi bi-plus mr-1" />添加产品
                          </Button>
                        </PermissionControl>
                      )}
                    >
                      <Form form={priceForm} layout="vertical">
                        <Form.List name="productPrices">
                          {(fields, { remove }) => (
                            <>
                              <DataTable<SupplierPriceField>
                                rowKey="key"
                                columns={priceColumns(remove)}
                                dataSource={fields}
                                pagination={false}
                                scroll={{ x: 1120 }}
                              />
                              <div className="mt-4 flex justify-end">
                                <PermissionControl permission="system:supplier-product:manage">
                                  <Button type="primary" loading={priceSaving} onClick={() => void submitPrices()}>
                                    保存供应产品
                                  </Button>
                                </PermissionControl>
                              </div>
                            </>
                          )}
                        </Form.List>
                      </Form>
                    </Card>
                  ),
                },
                {
                  key: "accounts",
                  label: <span><i className="bi bi-bank mr-1" />收款账户</span>,
                  children: (
                    <Card
                      title="收款账户"
                      extra={(
                        <PermissionControl permission="system:supplier:payment-account:manage">
                          <Button type="primary" onClick={openCreateAccount}><i className="bi bi-plus mr-1" />新增账户</Button>
                        </PermissionControl>
                      )}
                    >
                      <DataTable<SystemSupplierPaymentAccount>
                        rowKey="id"
                        columns={accountColumns}
                        dataSource={detail?.paymentAccounts || []}
                        pagination={false}
                        scroll={{ x: 1320 }}
                      />
                    </Card>
                  ),
                },
                {
                  key: "orders",
                  label: <span><i className="bi bi-receipt mr-1" />关联订单</span>,
                  children: (
                    <Card title="关联订单">
                      <div className="mb-4" onKeyDown={submitOnEnter(submitOrderSearch)}>
                        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,320px)_auto]">
                          <Input allowClear placeholder="订单编号 / 学员 / 手机号 / 产品" value={orderKeyword} onChange={(event) => setOrderKeyword(event.target.value)} />
                          <Space>
                            <Button type="primary" onClick={submitOrderSearch}>查询</Button>
                            <Button onClick={() => { setOrderKeyword(""); setOrderPage(1); setOrderQueryKey((value) => value + 1); }}>重置</Button>
                          </Space>
                        </div>
                      </div>
                      <DataTable<SystemSupplierOrder>
                        rowKey="id"
                        columns={orderColumns}
                        dataSource={orders}
                        loading={orderLoading}
                        pagination={{ current: orderPage, pageSize: orderPageSize, total: orderTotal, showSizeChanger: true }}
                        scroll={{ x: 2180 }}
                        onChange={(pagination) => {
                          setOrderPage(pagination.current || 1);
                          setOrderPageSize(pagination.pageSize || 10);
                        }}
                      />
                    </Card>
                  ),
                },
              ]}
            />
          </div>

          <div className="min-w-0 space-y-4">
            <Card title={<span><i className="bi bi-person-badge mr-1" />负责人</span>} size="small">
              <UserProfilePopover userId={detail?.ownerId} name={detail?.ownerName} />
            </Card>
            <Card title={<span><i className="bi bi-bank mr-1" />默认账户</span>} size="small">
              {detail?.paymentAccounts?.find((item) => item.isDefault) ? (
                <div className="text-sm leading-6 text-slate-600">
                  <div className="font-semibold text-slate-800">{detail.paymentAccounts.find((item) => item.isDefault)?.accountName}</div>
                  <div>{detail.paymentAccounts.find((item) => item.isDefault)?.bankName}</div>
                  <div>{detail.paymentAccounts.find((item) => item.isDefault)?.accountNo}</div>
                </div>
              ) : (
                <div className="py-2 text-sm text-slate-500">暂无默认账户</div>
              )}
            </Card>
            <Card title={<span><i className="bi bi-clock-history mr-1" />维护信息</span>} size="small">
              <div className="text-xs leading-6 text-slate-500">
                <div>创建时间：{dateTimeOrDash(detail?.createdAt)}</div>
                <div>更新时间：{dateTimeOrDash(detail?.updatedAt)}</div>
              </div>
            </Card>
          </div>
        </div>
      </Spin>
      <Modal
        open={accountModalOpen}
        title={accountEditing ? "编辑收款账户" : "新增收款账户"}
        okText="保存"
        confirmLoading={accountSaving}
        onCancel={() => setAccountModalOpen(false)}
        onOk={() => void submitAccount()}
      >
        <Form form={accountForm} layout="vertical">
          <Form.Item name="accountName" label="户名" rules={[{ required: true, message: "请输入户名" }, { max: 128, message: "户名不能超过 128 个字符" }]}>
            <Input placeholder="请输入户名" />
          </Form.Item>
          <Form.Item name="taxpayerNo" label="纳税人识别号" rules={[{ required: true, message: "请输入纳税人识别号" }, { max: 64, message: "纳税人识别号不能超过 64 个字符" }]}>
            <Input placeholder="请输入纳税人识别号" />
          </Form.Item>
          <Form.Item name="accountNo" label="账户" rules={[{ required: true, message: "请输入账户" }, { max: 128, message: "账户不能超过 128 个字符" }]}>
            <Input placeholder="请输入银行账户" />
          </Form.Item>
          <Form.Item name="bankName" label="开户行" rules={[{ required: true, message: "请输入开户行" }, { max: 200, message: "开户行不能超过 200 个字符" }]}>
            <Input placeholder="请输入开户行" />
          </Form.Item>
          <div className="grid grid-cols-2 gap-4">
            <Form.Item name="status" label="状态" rules={[{ required: true, message: "请选择状态" }]}>
              <Select searchMode="off" options={accountStatusOptions} />
            </Form.Item>
            <Form.Item name="isDefault" label="默认账户" valuePropName="checked">
              <Switch checkedChildren="是" unCheckedChildren="否" />
            </Form.Item>
          </div>
          <Form.Item name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default SystemSupplierDetailPage;
