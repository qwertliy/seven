import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Button,
  Card,
  Checkbox,
  Form,
  Input,
  InputNumber,
  Modal,
  Space,
  Tabs,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import { pinyin } from "pinyin-pro";
import {
  copyCourseProduct,
  fetchCourseProduct,
  onShelfCourseProduct,
  previewCourseProductDelivery,
  replaceCourseProductSkus,
  updateCourseProduct,
  type CourseProductItem,
  type CourseProductSkuItem,
  type DeliveryPreviewResponse,
} from "@/api/courseProduct";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import { fetchProductSkuOptions, type ProductSkuOption } from "@/api/productSku";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  DELIVERY_TEMPLATE_LABELS,
  DELIVERY_TRIGGER_RULE_LABELS,
  PRODUCT_STATUS_LABELS,
  PRODUCT_TYPE_LABELS,
  PRODUCT_TYPE_OPTIONS,
  SALES_CHANNEL_OPTIONS,
  SKU_CATEGORY_LABELS,
  SKU_ITEM_TYPE_OPTIONS,
} from "@/constants/product";
import "@/styles/common.css";
import "./index.css";

type ProductFormValues = {
  productName: string;
  productCode: string;
  certificateId: number;
  productType: string;
  classTag?: string;
  salesChannel: string;
  remark?: string;
  salePrice?: number;
  originalPrice?: number;
  isAgreementPrice?: boolean;
  validityType?: string;
  validityDays?: number;
  saleScope?: string[];
  deliverySummary?: string;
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

function productStatusTag(status: string) {
  if (status === "ON_SHELF") return <StatusTag variant="success" label="已上架" />;
  if (status === "OFF_SHELF") return <StatusTag variant="danger" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function buildProductCode(values: Pick<ProductFormValues, "productName" | "productType" | "salesChannel">) {
  const rawName = values.productName?.trim();
  if (!rawName) return "";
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
  return [
    "P",
    PRODUCT_TYPE_PREFIX[values.productType] ?? "PROD",
    nameCode || "ITEM",
    SALES_CHANNEL_PREFIX[values.salesChannel] ?? "ALL",
  ].join("-");
}

function formatDeliveryTriggerRule(triggerRule?: string) {
  if (!triggerRule) return "-";
  return DELIVERY_TRIGGER_RULE_LABELS[triggerRule as keyof typeof DELIVERY_TRIGGER_RULE_LABELS] ?? triggerRule;
}

function AddSkuModal({
  certificateId,
  selectedIds,
  onClose,
  onAdd,
}: {
  certificateId: number;
  selectedIds: number[];
  onClose: () => void;
  onAdd: (items: CourseProductSkuItem[]) => void;
}) {
  const [options, setOptions] = useState<ProductSkuOption[]>([]);
  const [selected, setSelected] = useState<number[]>([]);

  useEffect(() => {
    fetchProductSkuOptions({ certificateId }).then(setOptions).catch(() => setOptions([]));
  }, [certificateId]);

  const availableOptions = options.filter((item) => !selectedIds.includes(item.id));

  return (
    <Modal
      open
      title="添加SKU"
      onCancel={onClose}
      okText="添加"
      cancelText="取消"
      onOk={() => {
        onAdd(
          selected.map((skuId, index) => {
            const sku = options.find((item) => item.id === skuId);
            return {
              skuId,
              skuCode: sku?.skuCode,
              skuName: sku?.skuName,
              category: sku?.category,
              deliveryTemplate: sku?.deliveryTemplate,
              sort: selectedIds.length + index,
              quantity: 1,
              skuItemType: "STANDARD",
              isRequired: true,
            };
          }),
        );
      }}
    >
      <Select
        mode="multiple"
        className="w-full"
        value={selected}
        onChange={setSelected}
        options={availableOptions.map((item) => ({
          value: item.id,
          label: `${item.skuName}（${item.skuCode}）`,
        }))}
        placeholder="请选择当前证书下的SKU"
      />
    </Modal>
  );
}

function CourseProductDetailPage() {
  const params = useParams();
  const navigate = useNavigate();
  const productId = Number(params.id);
  const [form] = Form.useForm<ProductFormValues>();
  const [product, setProduct] = useState<CourseProductItem | null>(null);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [skuItems, setSkuItems] = useState<CourseProductSkuItem[]>([]);
  const [deliveryPreview, setDeliveryPreview] = useState<DeliveryPreviewResponse | null>(null);
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [addSkuOpen, setAddSkuOpen] = useState(false);

  async function loadData() {
    if (!productId) return;
    setLoading(true);
    try {
      const [detail, certificateOptions] = await Promise.all([
        fetchCourseProduct(productId),
        fetchCertificateOptions(),
      ]);
      const previewResult = await previewCourseProductDelivery(productId);
      setProduct(detail);
      setCertificates(certificateOptions);
      setSkuItems(detail.skuItems ?? []);
      setDeliveryPreview(previewResult);
      form.setFieldsValue({
        productName: detail.productName,
        productCode: detail.productCode,
        certificateId: detail.certificateId,
        productType: detail.productType,
        classTag: detail.classTag,
        salesChannel: detail.salesChannel,
        remark: detail.remark,
        salePrice: detail.salePrice ? Number(detail.salePrice) : undefined,
        originalPrice: detail.originalPrice ? Number(detail.originalPrice) : undefined,
        isAgreementPrice: detail.isAgreementPrice,
        validityType: detail.validityType ?? "DAYS",
        validityDays: detail.validityDays ?? 365,
        saleScope: detail.saleScope?.length ? detail.saleScope : ["ADMIN"],
        deliverySummary: detail.deliverySummary,
      });
    } catch (error) {
      message.error(error instanceof Error ? error.message : "加载产品详情失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId]);

  const certificateName = useMemo(
    () => certificates.find((item) => item.id === product?.certificateId)?.certificateName ?? product?.certificateName,
    [certificates, product],
  );

  function handleGenerateProductCode() {
    const values = form.getFieldsValue(["productName", "productType", "salesChannel"]);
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

  async function saveBase() {
    if (!product) return;
    const values = await form.validateFields();
    setSaving(true);
    try {
      const saved = await updateCourseProduct(product.id, {
        productName: values.productName.trim(),
        productCode: values.productCode.trim(),
        certificateId: values.certificateId,
        productType: values.productType,
        classTag: values.classTag,
        salesChannel: values.salesChannel,
        salePrice: values.salePrice ?? (product.salePrice ? Number(product.salePrice) : undefined),
        originalPrice: values.originalPrice ?? (product.originalPrice ? Number(product.originalPrice) : undefined),
        isAgreementPrice: values.isAgreementPrice ?? product.isAgreementPrice,
        validityType: values.validityType ?? product.validityType,
        validityDays: values.validityDays ?? product.validityDays,
        saleScope: values.saleScope ?? product.saleScope,
        deliverySummary: values.deliverySummary ?? product.deliverySummary,
        status: product.status,
        remark: values.remark,
      });
      setProduct(saved);
      setSkuItems(saved.skuItems ?? []);
      message.success("产品信息已保存");
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function saveSkuItems(nextItems = skuItems) {
    if (!product) return;
    setSaving(true);
    try {
      const saved = await replaceCourseProductSkus(
        product.id,
        nextItems.map((item, index) => ({ ...item, sort: index })),
      );
      setProduct(saved);
      setSkuItems(saved.skuItems ?? []);
      setDeliveryPreview(await previewCourseProductDelivery(product.id));
      message.success("SKU组合已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "SKU组合保存失败");
    } finally {
      setSaving(false);
    }
  }

  const skuColumns: TableColumnsType<CourseProductSkuItem> = [
    {
      title: "SKU服务项",
      width: 220,
      fixed: "left",
      render: (_, record) => (
        <div>
          <div className="font-semibold">{record.skuName}</div>
          <div className="text-xs text-slate-500">{record.skuCode}</div>
        </div>
      ),
    },
    {
      title: "品类",
      dataIndex: "category",
      width: 120,
      fixed: "left",
      render: (value: string) => (
        <Tag>{SKU_CATEGORY_LABELS[value as keyof typeof SKU_CATEGORY_LABELS] ?? value}</Tag>
      ),
    },
    {
      title: "规则",
      dataIndex: "deliveryTemplate",
      width: 160,
      render: (value: string) => DELIVERY_TEMPLATE_LABELS[value as keyof typeof DELIVERY_TEMPLATE_LABELS] ?? value,
    },
    {
      title: "权益类型",
      dataIndex: "skuItemType",
      width: 150,
      render: (_, record, index) => (
        <Select
          value={record.skuItemType}
          options={SKU_ITEM_TYPE_OPTIONS}
          onChange={(value) => {
            const next = [...skuItems];
            next[index] = { ...record, skuItemType: value };
            setSkuItems(next);
          }}
        />
      ),
    },
    {
      title: "展示名称",
      dataIndex: "displayName",
      width: 180,
      render: (_, record, index) => (
        <Input
          value={record.displayName}
          placeholder={record.skuName}
          onChange={(event) => {
            const next = [...skuItems];
            next[index] = { ...record, displayName: event.target.value };
            setSkuItems(next);
          }}
        />
      ),
    },
    {
      title: "操作",
      width: 90,
      fixed: "right",
      render: (_, record) => (
        <Button size="small" onClick={() => setSkuItems((prev) => prev.filter((item) => item.skuId !== record.skuId))}>
          移除
        </Button>
      ),
    },
  ];

  if (!product) return <Card loading={loading}>加载中</Card>;

  const previewRows = deliveryPreview?.steps ?? [];

  return (
    <div>
      <PageHeader
        title={
          <Space>
            <Button className="product-detail-back-btn" onClick={() => navigate("/education/course-products")}>
              <i className="bi bi-arrow-left" />
            </Button>
            产品配置
          </Space>
        }
        actions={
          <Space wrap>
            <PermissionControl permission="product:package:copy">
              <Button onClick={async () => {
                const copied = await copyCourseProduct(product.id);
                navigate(`/education/course-products/${copied.id}`);
              }}>
                <i className="bi bi-files mr-1" />
                复制产品
              </Button>
            </PermissionControl>
            <PermissionControl permission="product:package:preview">
              <Button
                onClick={async () => {
                  setDeliveryPreview(await previewCourseProductDelivery(product.id));
                  setPreviewModalOpen(true);
                }}
              >
                <i className="bi bi-eye mr-1" />
                交付预览
              </Button>
            </PermissionControl>
            <PermissionControl permission="product:package:on-shelf">
              <Button type="primary" loading={saving} onClick={async () => {
                await saveBase();
                await saveSkuItems();
                const saved = await onShelfCourseProduct(product.id);
                setProduct(saved);
                message.success("已保存并上架");
              }}>
                <i className="bi bi-check2 mr-1" />
                保存并上架
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      <Card className="product-summary-card mb-4">
        <div className="product-summary-title-row">
          <span className="product-summary-icon"><i className="bi bi-box-seam" /></span>
          <span className="text-lg font-semibold">{product.productName}</span>
          {productStatusTag(product.status)}
        </div>
        <div className="product-summary-meta">
          <span><i className="bi bi-award mr-1" />{certificateName ?? "-"}</span>
          <span>
            <i className="bi bi-tags mr-1" />
            {PRODUCT_TYPE_LABELS[product.productType as keyof typeof PRODUCT_TYPE_LABELS] ?? product.productType}
          </span>
          <span><i className="bi bi-currency-yen mr-1" />{product.isAgreementPrice ? "协议价" : `¥${product.salePrice ?? "0.00"}`}</span>
          <span><i className="bi bi-boxes mr-1" />{skuItems.length} 个 SKU</span>
          <span>状态：{PRODUCT_STATUS_LABELS[product.status]}</span>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_320px]">
        <div>
          <Tabs
            className="product-detail-tabs"
            items={[
              {
                key: "base",
                label: <span><i className="bi bi-info-circle mr-1" />基本信息</span>,
                children: (
                  <Card>
                    <Form
                      form={form}
                      layout="vertical"
                      preserve
                      onValuesChange={(changed) => {
                        if ("certificateId" in changed && changed.certificateId !== product.certificateId) {
                          setSkuItems([]);
                        }
                      }}
                    >
                      <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
                        <Form.Item name="productName" label="产品名称" rules={[{ required: true, message: "请输入产品名称" }]}>
                          <Input />
                        </Form.Item>
                        <Form.Item
                          name="productCode"
                          label={
                            <Space size={8}>
                              <span>产品编码</span>
                              <Button size="small" type="link" className="h-auto p-0" onClick={handleGenerateProductCode}>
                                一键生成
                              </Button>
                            </Space>
                          }
                          rules={[{ required: true, message: "请输入产品编码" }]}
                        >
                          <Input />
                        </Form.Item>
                        <Form.Item name="certificateId" label="主证书" rules={[{ required: true, message: "请选择主证书" }]}>
                          <Select options={certificates.map((item) => ({ value: item.id, label: item.certificateName }))} />
                        </Form.Item>
                        <Form.Item name="productType" label="产品类型" rules={[{ required: true, message: "请选择产品类型" }]}>
                          <Select options={PRODUCT_TYPE_OPTIONS} />
                        </Form.Item>
                        <Form.Item name="classTag" label="班型标签">
                          <Select allowClear options={[
                            { value: "基础班", label: "基础班" },
                            { value: "冲刺班", label: "冲刺班" },
                            { value: "强化班", label: "强化班" },
                            { value: "企业专班", label: "企业专班" },
                          ]} />
                        </Form.Item>
                        <Form.Item name="salesChannel" label="销售渠道" rules={[{ required: true, message: "请选择销售渠道" }]}>
                          <Select options={SALES_CHANNEL_OPTIONS} />
                        </Form.Item>
                        <Form.Item className="md:col-span-2" name="remark" label="产品备注">
                          <Input.TextArea rows={4} maxLength={500} />
                        </Form.Item>
                      </div>
                      <div className="flex justify-end">
                        <Button type="primary" loading={saving} onClick={saveBase}>保存基本信息</Button>
                      </div>
                    </Form>
                  </Card>
                ),
              },
              {
                key: "sku",
                label: <span><i className="bi bi-boxes mr-1" />SKU组合</span>,
                children: (
                  <Card
                    title="SKU组合"
                    extra={<Button type="primary" onClick={() => setAddSkuOpen(true)}><i className="bi bi-plus mr-1" />添加SKU</Button>}
                  >
                    <DataTable rowKey="skuId" columns={skuColumns} dataSource={skuItems} pagination={false} scroll={{ x: 1100 }} />
                    <div className="mt-4 flex justify-end">
                      <Button type="primary" loading={saving} onClick={() => saveSkuItems()}>保存SKU组合</Button>
                    </div>
                  </Card>
                ),
              },
              {
                key: "delivery",
                label: <span><i className="bi bi-truck mr-1" />交付预览</span>,
                children: (
                  <Card
                    title="交付预览"
                    extra={
                      <Button size="small" disabled title="服务交付页面待接入">
                        <i className="bi bi-box-arrow-up-right mr-1" />
                        服务交付
                      </Button>
                    }
                  >
                    <div className="delivery-preview-list">
                      {previewRows.map((item) => (
                        <div className="delivery-preview-step" key={`${item.step}-${item.title}`}>
                          <div className="delivery-preview-num">{item.step}</div>
                          <div>
                            <div className="font-semibold">{item.title}</div>
                            <div className="mt-1 text-xs text-slate-500">
                              {item.description}
                              {item.triggerRule ? (
                                <span className="ml-2 text-slate-400">触发：{formatDeliveryTriggerRule(item.triggerRule)}</span>
                              ) : null}
                            </div>
                          </div>
                        </div>
                      ))}
                      {previewRows.length === 0 ? (
                        <div className="py-6 text-center text-sm text-slate-500">暂无SKU交付项，请先配置SKU组合。</div>
                      ) : null}
                    </div>
                  </Card>
                ),
              },
              {
                key: "sale",
                label: <span><i className="bi bi-currency-yen mr-1" />销售设置</span>,
                children: (
                  <Card>
                    <Form form={form} layout="vertical" preserve>
                      <div className="grid grid-cols-1 gap-x-4 md:grid-cols-3">
                        <Form.Item name="salePrice" label="销售价">
                          <InputNumber className="w-full" min={0} precision={2} addonBefore="¥" />
                        </Form.Item>
                        <Form.Item name="originalPrice" label="划线价">
                          <InputNumber className="w-full" min={0} precision={2} addonBefore="¥" />
                        </Form.Item>
                        <Form.Item name="validityDays" label="有效期天数">
                          <InputNumber className="w-full" min={1} />
                        </Form.Item>
                        <Form.Item className="md:col-span-3" name="saleScope" label="可售范围">
                          <Checkbox.Group options={[
                            { value: "ADMIN", label: "销售后台" },
                            { value: "MINI_APP", label: "小程序" },
                            { value: "ENTERPRISE", label: "企业项目" },
                          ]} />
                        </Form.Item>
                        <Form.Item className="md:col-span-3" name="deliverySummary" label="交付摘要">
                          <Input placeholder="例如：开通课程 · 生成约课权益" />
                        </Form.Item>
                      </div>
                      <div className="flex justify-end">
                        <Button type="primary" loading={saving} onClick={saveBase}>保存销售设置</Button>
                      </div>
                    </Form>
                  </Card>
                ),
              },
            ]}
          />
        </div>

        <div className="space-y-4">
          <Card title={<span><i className="bi bi-box-seam mr-1" />可选SKU</span>} size="small">
            <div className="text-xs leading-6 text-slate-500">
              当前主证书：{certificateName ?? "-"}。在“SKU组合”页签中添加，只展示该证书下启用的 SKU。
            </div>
          </Card>
          <Card title={<span><i className="bi bi-phone mr-1" />学员端展示</span>} size="small">
            <div className="rounded-md border border-slate-100">
              <div className="bg-slate-50 px-3 py-2 font-semibold">{product.productName}</div>
              {skuItems.map((item) => (
                <div key={item.skuId} className="border-t border-slate-100 px-3 py-2">
                  <div className="text-sm font-semibold">{item.displayName || item.skuName}</div>
                  <div className="mt-1 text-xs text-slate-500">
                    {item.displayDescription || DELIVERY_TEMPLATE_LABELS[item.deliveryTemplate as keyof typeof DELIVERY_TEMPLATE_LABELS] || "按规则交付"}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>

      {addSkuOpen ? (
        <AddSkuModal
          certificateId={form.getFieldValue("certificateId") || product.certificateId}
          selectedIds={skuItems.map((item) => item.skuId)}
          onClose={() => setAddSkuOpen(false)}
          onAdd={(items) => {
            setSkuItems((prev) => [...prev, ...items]);
            setAddSkuOpen(false);
          }}
        />
      ) : null}

      <Modal
        open={previewModalOpen}
        title="交付清单预览"
        onCancel={() => setPreviewModalOpen(false)}
        footer={<Button onClick={() => setPreviewModalOpen(false)}>关闭</Button>}
        width={760}
      >
        <DataTable
          rowKey="step"
          size="small"
          pagination={false}
          dataSource={previewRows}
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

export default CourseProductDetailPage;
