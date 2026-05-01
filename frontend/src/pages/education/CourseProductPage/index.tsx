import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { useNavigate } from "react-router-dom";
import {
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { pinyin } from "pinyin-pro";
import {
  createCourseProduct,
  fetchCourseProductStats,
  fetchCourseProducts,
  offShelfCourseProduct,
  onShelfCourseProduct,
  previewCourseProductDelivery,
  type CourseProductItem,
  type CourseProductStats,
  type DeliveryPreviewResponse,
  type ProductStatus,
} from "@/api/courseProduct";
import {
  fetchCertificateOptions,
  type CertificateOptionItem,
} from "@/api/certificates";
import {
  fetchProductSkuOptions,
  type ProductSkuOption,
} from "@/api/productSku";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  DELIVERY_TRIGGER_RULE_LABELS,
  PRODUCT_STATUS_OPTIONS,
  PRODUCT_TYPE_LABELS,
  PRODUCT_TYPE_OPTIONS,
  SALES_CHANNEL_LABELS,
  SALES_CHANNEL_OPTIONS,
} from "@/constants/product";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  certificateId?: number;
  productType?: string;
  salesChannel?: string;
  status?: ProductStatus;
};

type ProductFormValues = {
  productName: string;
  productCode: string;
  productType: string;
  certificateId: number;
  salesChannel: string;
  salePrice?: number;
  isAgreementPrice?: boolean;
  skuIds?: number[];
};

const defaultStats: CourseProductStats = {
  total: 0,
  onShelf: 0,
  availableSku: 0,
  incompleteDeliveryRule: 0,
};

const PRODUCT_TYPE_PREFIX: Record<string, string> = {
  STANDARD_CLASS: "STD",
  SINGLE_SERVICE: "SINGLE",
  ENTERPRISE_CLASS: "ENT",
  BUNDLE: "BUNDLE",
};

const SALES_CHANNEL_PREFIX: Record<string, string> = {
  TO_C: "TOC",
  TO_B: "TOB",
  P_ENTERPRISE: "PENT",
};

function buildProductCode(
  values: Pick<
    ProductFormValues,
    "productName" | "productType" | "salesChannel"
  >
) {
  const rawName = values.productName?.trim();
  if (!rawName) {
    return "";
  }
  const nameCode = pinyin(rawName, {
    toneType: "none",
    pattern: "first",
    type: "array",
    nonZh: "consecutive",
    v: true,
  })
    .join("")
    .normalize("NFKC")
    .replace(/[^a-zA-Z0-9]+/g, "")
    .toUpperCase()
    .slice(0, 16);
  const typePrefix = PRODUCT_TYPE_PREFIX[values.productType] ?? "PROD";
  const channelPrefix = SALES_CHANNEL_PREFIX[values.salesChannel] ?? "ALL";
  return ["P", typePrefix, nameCode || "ITEM", channelPrefix].join("-");
}

function formatDeliveryTriggerRule(triggerRule?: string) {
  if (!triggerRule) return "-";
  return DELIVERY_TRIGGER_RULE_LABELS[triggerRule as keyof typeof DELIVERY_TRIGGER_RULE_LABELS] ?? triggerRule;
}

function statusTag(status: ProductStatus) {
  if (status === "ON_SHELF")
    return <StatusTag variant="success" label="已上架" />;
  if (status === "OFF_SHELF")
    return <StatusTag variant="danger" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function ProductCreateModal({
  certificates,
  onClose,
  onSaved,
}: {
  certificates: CertificateOptionItem[];
  onClose: () => void;
  onSaved: (id: number) => void;
}) {
  const [form] = Form.useForm<ProductFormValues>();
  const [saving, setSaving] = useState(false);
  const [skuOptions, setSkuOptions] = useState<ProductSkuOption[]>([]);
  const certificateId = Form.useWatch("certificateId", form);

  function handleGenerateProductCode() {
    const values = form.getFieldsValue([
      "productName",
      "productType",
      "salesChannel",
    ]);
    const nextCode = buildProductCode({
      productName: values.productName,
      productType: values.productType,
      salesChannel: values.salesChannel,
    });
    if (!nextCode) {
      message.warning("请先填写产品名称");
      return;
    }
    const currentCode = form.getFieldValue("productCode");
    if (currentCode && currentCode !== nextCode) {
      Modal.confirm({
        title: "覆盖当前产品编码？",
        content: `将使用 ${nextCode} 替换当前编码。`,
        okText: "覆盖",
        cancelText: "取消",
        onOk: () => form.setFieldValue("productCode", nextCode),
      });
      return;
    }
    form.setFieldValue("productCode", nextCode);
  }

  useEffect(() => {
    if (!certificateId) {
      setSkuOptions([]);
      form.setFieldValue("skuIds", []);
      return;
    }
    fetchProductSkuOptions({ certificateId })
      .then(setSkuOptions)
      .catch(() => setSkuOptions([]));
  }, [certificateId, form]);

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const saved = await createCourseProduct({
        productName: values.productName.trim(),
        productCode: values.productCode.trim(),
        certificateId: values.certificateId,
        productType: values.productType,
        salesChannel: values.salesChannel,
        salePrice: values.salePrice,
        isAgreementPrice: values.isAgreementPrice ?? false,
        saleScope: ["ADMIN"],
        status: "DRAFT",
        skuItems: (values.skuIds ?? []).map((skuId, index) => ({
          skuId,
          sort: index,
          quantity: 1,
          skuItemType: "STANDARD",
          isRequired: true,
        })),
      });
      message.success("产品创建成功");
      onSaved(saved.id);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "产品创建失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      width={760}
      title="新增产品"
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button type="primary" loading={saving} onClick={handleSubmit}>
            继续配置
          </Button>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          productType: "STANDARD_CLASS",
          salesChannel: "TO_C",
          isAgreementPrice: false,
        }}
      >
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            name="productName"
            label="产品名称"
            rules={[
              { required: true, message: "请输入产品名称" },
              { max: 100 },
            ]}
          >
            <Input placeholder="消防设施操作员冲刺班" />
          </Form.Item>
          <Form.Item
            name="productCode"
            label={
              <Space size={8}>
                <span>产品编码</span>
                <Button
                  size="small"
                  type="link"
                  className="h-auto p-0"
                  onClick={handleGenerateProductCode}
                >
                  一键生成
                </Button>
              </Space>
            }
            rules={[{ required: true, message: "请输入产品编码" }, { max: 64 }]}
          >
            <Input placeholder="P-XF-CJ-202605" />
          </Form.Item>
          <Form.Item
            name="productType"
            label="产品类型"
            rules={[{ required: true, message: "请选择产品类型" }]}
          >
            <Select options={PRODUCT_TYPE_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="certificateId"
            label="主证书"
            rules={[{ required: true, message: "请选择主证书" }]}
          >
            <Select
              options={certificates.map((item) => ({
                value: item.id,
                label: item.certificateName,
              }))}
            />
          </Form.Item>
          <Form.Item
            name="salesChannel"
            label="销售渠道"
            rules={[{ required: true, message: "请选择销售渠道" }]}
          >
            <Select options={SALES_CHANNEL_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="salePrice"
            label="销售价"
            rules={[{ type: "number", min: 0, message: "销售价不能小于0" }]}
          >
            <InputNumber
              className="w-full"
              min={0}
              precision={2}
              addonBefore="¥"
            />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            name="skuIds"
            label="默认SKU组合"
          >
            <Select
              mode="multiple"
              disabled={!certificateId}
              placeholder={
                certificateId ? "请选择当前证书下的SKU" : "请先选择主证书"
              }
              options={skuOptions.map((item) => ({
                value: item.id,
                label: item.skuName,
              }))}
            />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}

function CourseProductPage() {
  const navigate = useNavigate();
  const [filterForm] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({});
  const [records, setRecords] = useState<CourseProductItem[]>([]);
  const [stats, setStats] = useState(defaultStats);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [createOpen, setCreateOpen] = useState(false);
  const [preview, setPreview] = useState<DeliveryPreviewResponse | null>(null);

  async function loadData(
    nextPage = page,
    nextPageSize = pageSize,
    nextFilters = filters
  ) {
    setLoading(true);
    try {
      const [list, stat] = await Promise.all([
        fetchCourseProducts({
          ...nextFilters,
          page: nextPage,
          pageSize: nextPageSize,
        }),
        fetchCourseProductStats(),
      ]);
      setRecords(list.items);
      setTotal(list.total);
      setStats(stat);
      setPage(list.page);
      setPageSize(list.pageSize);
    } catch (error) {
      message.error(
        error instanceof Error ? error.message : "加载产品套餐失败"
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchCertificateOptions()
      .then(setCertificates)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    loadData(1, pageSize, filters);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters]);

  const columns: TableColumnsType<CourseProductItem> = [
    {
      title: "产品名称",
      dataIndex: "productName",
      width: 240,
      fixed: "left",
      render: (_, record) => (
        <button
          className="text-left"
          onClick={() => navigate(`/education/course-products/${record.id}`)}
        >
          <div className="font-semibold text-blue-600">
            {record.productName}
          </div>
          <div className="text-xs text-slate-500">
            {record.productCode} ·{" "}
            {SALES_CHANNEL_LABELS[
              record.salesChannel as keyof typeof SALES_CHANNEL_LABELS
            ] ?? record.salesChannel}
          </div>
        </button>
      ),
    },
    {
      title: "证书/方向",
      dataIndex: "certificateName",
      width: 150,
      fixed: "left",
    },
    {
      title: "产品类型",
      dataIndex: "productType",
      width: 120,
      render: (value: string) => (
        <Tag color="blue">
          {PRODUCT_TYPE_LABELS[value as keyof typeof PRODUCT_TYPE_LABELS] ??
            value}
        </Tag>
      ),
    },
    {
      title: "SKU组合",
      dataIndex: "skuItems",
      render: (items: CourseProductItem["skuItems"]) => (
        <Space size={[4, 4]} wrap>
          {items.slice(0, 6).map((item) => (
            <Tag key={item.skuId}>{item.skuName ?? item.skuId}</Tag>
          ))}
          {items.length > 6 ? <Tag>+{items.length - 6}</Tag> : null}
        </Space>
      ),
    },
    {
      title: "售价",
      width: 110,
      render: (_, record) => (
        <span className="font-semibold text-green-600">
          {record.isAgreementPrice
            ? "协议价"
            : `¥${record.salePrice ?? "0.00"}`}
        </span>
      ),
    },
    {
      title: "交付摘要",
      dataIndex: "deliverySummary",
      width: 170,
      render: (value: string, record) =>
        value ||
        record.skuItems
          .map((item) => item.skuName)
          .filter(Boolean)
          .slice(0, 2)
          .join(" · ") ||
        "-",
    },
    { title: "状态", dataIndex: "status", width: 100, render: statusTag },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 160,
      render: formatDateTime,
    },
    {
      title: "操作",
      width: 210,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="product:package:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() =>
                navigate(`/education/course-products/${record.id}`)
              }
            >
              配置
            </Button>
          </PermissionControl>
          <PermissionControl permission="product:package:preview">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={async () =>
                setPreview(await previewCourseProductDelivery(record.id))
              }
            >
              预览
            </Button>
          </PermissionControl>
          {record.status === "ON_SHELF" ? (
            <PermissionControl permission="product:package:off-shelf">
              <Button
                size="small"
                color="danger"
                variant="filled"
                onClick={async () => {
                  await offShelfCourseProduct(record.id);
                  message.success("已下架");
                  loadData();
                }}
              >
                下架
              </Button>
            </PermissionControl>
          ) : (
            <PermissionControl permission="product:package:on-shelf">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={async () => {
                  await onShelfCourseProduct(record.id);
                  message.success("已上架");
                  loadData();
                }}
              >
                上架
              </Button>
            </PermissionControl>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="产品套餐"
        actions={
          <PermissionControl permission="product:package:create">
            <Button type="primary" onClick={() => setCreateOpen(true)}>
              新增产品
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ["产品总数", stats.total],
          ["已上架", stats.onShelf],
          ["可用SKU", stats.availableSku],
          ["待完善交付规则", stats.incompleteDeliveryRule],
        ].map(([label, value]) => (
          <Card key={label} size="small">
            <div className="text-2xl font-semibold text-slate-900">{value}</div>
            <div className="mt-1 text-sm text-slate-500">{label}</div>
          </Card>
        ))}
      </div>

      <Card className="mb-4" size="small">
        <div className="mb-3 text-sm font-semibold text-slate-900">
          产品配置流程
        </div>
        <div className="flex gap-2 overflow-x-auto pb-1">
          {[
            ["证书", "选择主证书"],
            ["SKU", "资料、课程、题库、实操"],
            ["产品", "基础班、冲刺班、专班"],
            ["订单", "支付后固化权益快照"],
            ["交付", "按SKU品类生成任务"],
          ].map((item, index) => (
            <div key={item[0]} className="flex items-center gap-2">
              <div className="min-w-32 rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
                <div className="text-sm font-semibold">{item[0]}</div>
                <div className="mt-1 text-xs text-slate-500">{item[1]}</div>
              </div>
              {index < 4 ? <span className="text-slate-300">›</span> : null}
            </div>
          ))}
        </div>
      </Card>

      <Card className="mb-4" size="small">
        <Form
          form={filterForm}
          layout="vertical"
          onFinish={(values) => {
            setPage(1);
            setFilters(values);
          }}
        >
          <div className="grid grid-cols-1 gap-x-3 md:grid-cols-3 xl:grid-cols-5">
            <Form.Item name="keyword" label="关键词">
              <Input allowClear placeholder="产品名称/SKU" />
            </Form.Item>
            <Form.Item name="certificateId" label="证书">
              <Select
                allowClear
                options={certificates.map((item) => ({
                  value: item.id,
                  label: item.certificateName,
                }))}
              />
            </Form.Item>
            <Form.Item name="productType" label="产品类型">
              <Select allowClear options={PRODUCT_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item name="salesChannel" label="销售渠道">
              <Select allowClear options={SALES_CHANNEL_OPTIONS} />
            </Form.Item>
            <Form.Item name="status" label="状态">
              <Select allowClear options={PRODUCT_STATUS_OPTIONS} />
            </Form.Item>
          </div>
          <div className="flex justify-end gap-2">
            <Button
              onClick={() => {
                filterForm.resetFields();
                setFilters({});
              }}
            >
              重置
            </Button>
            <Button type="primary" htmlType="submit">
              查询
            </Button>
          </div>
        </Form>
      </Card>

      <div className="prototype-table-card min-w-0">
        <DataTable
        rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={records}
          scroll={{ x: 1500 }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            onChange: (nextPage, nextPageSize) =>
              loadData(nextPage, nextPageSize, filters),
          }}
        />
      </div>

      {createOpen ? (
        <ProductCreateModal
          certificates={certificates}
          onClose={() => setCreateOpen(false)}
          onSaved={(id) => {
            setCreateOpen(false);
            navigate(`/education/course-products/${id}`);
          }}
        />
      ) : null}

      <Modal
        open={!!preview}
        title="交付清单预览"
        onCancel={() => setPreview(null)}
        footer={<Button onClick={() => setPreview(null)}>关闭</Button>}
        width={760}
      >
        <DataTable
          rowKey="step"
          size="small"
          pagination={false}
          dataSource={preview?.steps ?? []}
          columns={[
            { title: "步骤", dataIndex: "step", width: 70 },
            { title: "交付项", dataIndex: "title" },
            { title: "触发规则", dataIndex: "triggerRule", render: (value?: string) => formatDeliveryTriggerRule(value) },
            { title: "说明", dataIndex: "description" },
          ]}
        />
      </Modal>
    </div>
  );
}

export default CourseProductPage;
