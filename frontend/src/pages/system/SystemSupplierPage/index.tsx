import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Form, Input, InputNumber, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import PermissionControl from "@/components/auth/PermissionControl";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, textOrDash } from "@/pages/crm/cCrmShared";
import { fetchCourseProductOptions, type CourseProductOption } from "@/api/courseProduct";
import {
  createSystemSupplier,
  fetchSystemSupplierDetail,
  fetchSystemSuppliers,
  setSystemSupplierEnabled,
  updateSystemSupplier,
  type SystemSupplier,
  type SystemSupplierPayload,
} from "@/api/system";
import { submitOnEnter } from "@/utils/form";

type SupplierFormValues = SystemSupplierPayload;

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

function statusVariant(value?: string) {
  if (value === "ACTIVE") return "success";
  if (value === "DISABLED") return "danger";
  return "warning";
}

function SystemSupplierPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<SystemSupplier[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [supplierType, setSupplierType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [editing, setEditing] = useState<SystemSupplier | null>(null);
  const [detail, setDetail] = useState<SystemSupplier | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [products, setProducts] = useState<CourseProductOption[]>([]);
  const [form] = Form.useForm<SupplierFormValues>();

  const productOptions = useMemo(
    () =>
      products.map((item) => ({
        value: item.id,
        title: `${item.productName}（${item.productCode}）`,
        salePrice: item.salePrice,
        isAgreementPrice: item.isAgreementPrice,
        label: (
          <div className="min-w-0 py-1">
            <div className="whitespace-normal break-words text-sm leading-5 text-slate-800">
              {item.productName}
            </div>
            <div className="mt-0.5 text-xs leading-4 text-slate-500">
              {item.productCode} · {item.isAgreementPrice ? "协议价" : formatCurrency(item.salePrice)}
            </div>
          </div>
        ),
      })),
    [products],
  );

  const loadProducts = async () => {
    try {
      const response = await fetchCourseProductOptions({ status: "ON_SHELF", page: 1, pageSize: 100 });
      setProducts(response.items);
    } catch {
      setProducts([]);
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchSystemSuppliers({
        keyword: keyword || undefined,
        supplierType,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    void loadProducts();
  }, [page, pageSize, queryKey]);

  const submitSearch = () => {
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const openCreate = () => {
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({
      supplierType: "OUTSOURCED_TRAINING",
      status: "ACTIVE",
      productPrices: [],
    } as SupplierFormValues);
    setDrawerOpen(true);
  };

  const openEdit = async (record: SystemSupplier) => {
    try {
      const next = await fetchSystemSupplierDetail(record.id);
      setEditing(next);
      form.setFieldsValue({
        supplierName: next.supplierName,
        supplierType: next.supplierType,
        unifiedSocialCreditCode: next.unifiedSocialCreditCode,
        contactName: next.contactName,
        contactPhone: next.contactPhone,
        address: next.address,
        settlementCycle: next.settlementCycle,
        status: next.status,
        remark: next.remark,
        productPrices: next.productPrices.map((price) => ({
          productId: price.productId,
          supplyPrice: Number(price.supplyPrice || 0),
          priceUnit: price.priceUnit || "人",
          status: price.status || "ACTIVE",
          remark: price.remark,
        })),
      } as SupplierFormValues);
      setDrawerOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商详情失败");
    }
  };

  const openDetail = async (record: SystemSupplier) => {
    setDetail(record);
    try {
      setDetail(await fetchSystemSupplierDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商详情失败");
    }
  };

  const submitForm = async () => {
    const values = await form.validateFields();
    try {
      if (editing) {
        await updateSystemSupplier(editing.id, values);
        messageApi.success("供应商已更新");
      } else {
        await createSystemSupplier(values);
        messageApi.success("供应商已创建");
      }
      setDrawerOpen(false);
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "保存供应商失败");
    }
  };

  const toggleStatus = async (record: SystemSupplier) => {
    try {
      await setSystemSupplierEnabled(record.id, record.status !== "ACTIVE");
      messageApi.success(record.status === "ACTIVE" ? "供应商已停用" : "供应商已启用");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "更新供应商状态失败");
    }
  };

  const columns: TableColumnsType<SystemSupplier> = useMemo(
    () => [
      { title: "供应商编号", dataIndex: "supplierCode", width: 150, fixed: "left" },
      { title: "供应商名称", dataIndex: "supplierName", width: 220, fixed: "left" },
      { title: "类型", dataIndex: "supplierTypeLabel", width: 120, render: (_: unknown, record) => record.supplierTypeLabel || record.supplierType },
      { title: "联系人", dataIndex: "contactName", width: 140, render: textOrDash },
      { title: "联系电话", dataIndex: "contactPhone", width: 140, render: textOrDash },
      { title: "产品价格", dataIndex: "productPriceCount", width: 110 },
      { title: "结算周期", dataIndex: "settlementCycle", width: 120, render: textOrDash },
      {
        title: "状态",
        dataIndex: "status",
        width: 110,
        render: (value?: string, record?: SystemSupplier) => <StatusTag variant={statusVariant(value)} label={record?.statusLabel || value || "-"} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 130, render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 220,
        fixed: "right",
        render: (_: unknown, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
            <PermissionControl permission="system:supplier:update">
              <Button size="small" color="default" variant="filled" onClick={() => void openEdit(record)}>编辑</Button>
            </PermissionControl>
            <PermissionControl permission={record.status === "ACTIVE" ? "system:supplier:disable" : "system:supplier:enable"}>
              <Button size="small" color={record.status === "ACTIVE" ? "danger" : "default"} variant="filled" onClick={() => void toggleStatus(record)}>
                {record.status === "ACTIVE" ? "停用" : "启用"}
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
      {contextHolder}
      <PageHeader
        title="供应商管理"
        actions={(
          <PermissionControl permission="system:supplier:create">
            <Button type="primary" onClick={openCreate}>新增供应商</Button>
          </PermissionControl>
        )}
      />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(submitSearch)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="供应商名称 / 联系人 / 信用代码" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">供应商类型</label>
            <Select allowClear searchMode="off" placeholder="全部类型" value={supplierType} onChange={setSupplierType} options={supplierTypeOptions} />
          </div>
          <div>
            <label className="prototype-filter-label">合作状态</label>
            <Select allowClear searchMode="off" placeholder="全部状态" value={status} onChange={setStatus} options={statusOptions} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={submitSearch}>查询</Button>
          <Button onClick={() => { setKeyword(""); setSupplierType(undefined); setStatus(undefined); setPage(1); setQueryKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<SystemSupplier>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        open={drawerOpen}
        width={760}
        title={editing ? "编辑供应商" : "新增供应商"}
        onClose={() => setDrawerOpen(false)}
        extra={<Button type="primary" onClick={() => void submitForm()}>保存</Button>}
      >
        <Form form={form} layout="vertical">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Form.Item name="supplierName" label="供应商名称" rules={[{ required: true, message: "请输入供应商名称" }, { max: 200, message: "供应商名称不能超过 200 个字符" }]}>
              <Input placeholder="请输入供应商名称" />
            </Form.Item>
            <Form.Item name="supplierType" label="供应商类型" rules={[{ required: true, message: "请选择供应商类型" }]}>
              <Select searchMode="off" options={supplierTypeOptions} />
            </Form.Item>
            <Form.Item name="unifiedSocialCreditCode" label="统一社会信用代码" rules={[{ max: 64, message: "统一社会信用代码不能超过 64 个字符" }]}>
              <Input placeholder="请输入统一社会信用代码" />
            </Form.Item>
            <Form.Item name="status" label="合作状态" rules={[{ required: true, message: "请选择合作状态" }]}>
              <Select searchMode="off" options={statusOptions} />
            </Form.Item>
            <Form.Item name="contactName" label="联系人" rules={[{ max: 64, message: "联系人不能超过 64 个字符" }]}>
              <Input placeholder="请输入联系人" />
            </Form.Item>
            <Form.Item name="contactPhone" label="联系电话" rules={[{ max: 32, message: "联系电话不能超过 32 个字符" }]}>
              <Input placeholder="请输入联系电话" />
            </Form.Item>
            <Form.Item name="settlementCycle" label="结算周期" rules={[{ max: 32, message: "结算周期不能超过 32 个字符" }]}>
              <Input placeholder="例如：月结 / 次月10日前" />
            </Form.Item>
            <Form.Item className="md:col-span-2" name="address" label="地址" rules={[{ max: 500, message: "地址不能超过 500 个字符" }]}>
              <Input placeholder="请输入地址" />
            </Form.Item>
            <Form.Item className="md:col-span-2" name="remark" label="备注" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
              <Input.TextArea rows={3} placeholder="请输入备注" />
            </Form.Item>
          </div>
          <div className="mt-2 flex items-center justify-between">
            <div className="font-medium text-slate-700">供应产品价格</div>
          </div>
          <Form.List name="productPrices">
            {(fields, { add, remove }) => (
              <div className="mt-3 space-y-3">
                {fields.map((field) => (
                  <div key={field.key} className="rounded border border-slate-200 bg-slate-50 p-3">
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,0.8fr)_minmax(0,0.9fr)]">
                      <Form.Item name={[field.name, "productId"]} label="产品" rules={[{ required: true, message: "请选择产品" }]}>
                        <Select
                          showSearch
                          popupMatchSelectWidth={620}
                          optionLabelProp="title"
                          placeholder="请选择产品"
                          options={productOptions}
                          onChange={() => {
                            form.validateFields([["productPrices", field.name, "supplyPrice"]]).catch(() => undefined);
                          }}
                        />
                      </Form.Item>
                      <Form.Item
                        name={[field.name, "supplyPrice"]}
                        label="供应价格"
                        rules={[
                          { required: true, message: "请输入供应价格" },
                          {
                            validator: async (_, value) => {
                              const productId = form.getFieldValue(["productPrices", field.name, "productId"]);
                              const product = productOptions.find((item) => item.value === productId);
                              if (
                                !product ||
                                product.isAgreementPrice ||
                                product.salePrice === undefined ||
                                product.salePrice === null ||
                                value === undefined ||
                                value === null
                              ) {
                                return;
                              }
                              if (Number(value) > Number(product.salePrice)) {
                                throw new Error("供应价格不能高于产品销售价");
                              }
                            },
                          },
                        ]}
                      >
                        <InputNumber className="w-full" min={0} precision={2} />
                      </Form.Item>
                      <Form.Item name={[field.name, "priceUnit"]} label="计价单位">
                        <Input placeholder="人" />
                      </Form.Item>
                      <Form.Item name={[field.name, "status"]} label="状态" initialValue="ACTIVE">
                        <Select searchMode="off" options={[{ label: "生效中", value: "ACTIVE" }, { label: "已停用", value: "DISABLED" }]} />
                      </Form.Item>
                    </div>
                    <div className="flex justify-end">
                      <Button danger onClick={() => remove(field.name)}>删除价格</Button>
                    </div>
                  </div>
                ))}
                <Button onClick={() => add({ priceUnit: "人", status: "ACTIVE" })}>添加供应产品价格</Button>
              </div>
            )}
          </Form.List>
        </Form>
      </Drawer>
      <Drawer open={Boolean(detail)} width={760} title="供应商详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-5 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="供应商编号" value={detail.supplierCode} />
              <Info label="供应商名称" value={detail.supplierName} />
              <Info label="供应商类型" value={detail.supplierTypeLabel || detail.supplierType} />
              <Info label="状态" value={detail.statusLabel || detail.status} />
              <Info label="联系人" value={detail.contactName} />
              <Info label="联系电话" value={detail.contactPhone} />
              <Info label="结算周期" value={detail.settlementCycle} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="地址" value={detail.address} />
              <Info label="创建时间" value={dateTimeOrDash(detail.createdAt)} />
            </div>
            <DataTable
              rowKey="id"
              size="small"
              pagination={false}
              columns={[
                { title: "产品", dataIndex: "productNameSnapshot" },
                { title: "供应价格", dataIndex: "supplyPrice", render: (value?: number) => formatCurrency(value) },
                { title: "单位", dataIndex: "priceUnit" },
                { title: "状态", dataIndex: "statusLabel" },
              ]}
              dataSource={detail.productPrices}
            />
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

function Info({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 font-medium text-slate-800">{value ?? "-"}</div>
    </div>
  );
}

export default SystemSupplierPage;
