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
  type TableProps,
} from "antd";
import {
  createCourseProduct,
  type CourseProductFeeComponent,
  fetchCourseProductStats,
  fetchCourseProducts,
  offShelfCourseProduct,
  onShelfCourseProduct,
  type CourseProductItem,
  type CourseProductStats,
  type ProductStatus,
  updateCourseProduct,
  updateCourseProductSortOrder,
} from "@/api/courseProduct";
import {
  fetchCertificateOptions,
  type CertificateOptionItem,
} from "@/api/certificates";
import {
  fetchProductSkuOptions,
  type ProductSkuOption,
} from "@/api/productSku";
import CertificateDimensionCascader, {
  type CertificateDimensionPath,
} from "@/components/CertificateDimensionCascader";
import PermissionControl from "@/components/auth/PermissionControl";
import { hasPermission } from "@/components/auth/permission";
import useAuth from "@/components/auth/useAuth";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  FEE_COMPONENT_TYPE_OPTIONS,
  FEE_PRICING_MODE_OPTIONS,
  PRODUCT_STATUS_OPTIONS,
  PRODUCT_TYPE_LABELS,
  PRODUCT_TYPE_OPTIONS,
  SALES_CHANNEL_LABELS,
  SALES_CHANNEL_OPTIONS,
} from "@/constants/product";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";
import "./index.css";

type FilterValues = {
  keyword?: string;
  certificateDimension?: CertificateDimensionPath;
  productType?: string;
  salesChannel?: string;
  status?: ProductStatus;
};

type ProductSortField = "orderCount" | "sortOrder";
type ProductSortOrder = "ascend" | "descend";

type ProductFormValues = {
  productName: string;
  productType: string;
  certificateId: number;
  salesChannel: string;
  basePrice?: number;
  isAgreementPrice?: boolean;
  skuIds?: number[];
};

type ProductCreateFeeRow = {
  rowKey: string;
  componentName: string;
  componentType: string;
  amount?: number;
  pricingMode: string;
  revenueIncluded: boolean;
  commissionIncluded: boolean;
  refundable: boolean;
  payableRequired: boolean;
  payableType: string;
  payoutLimit?: number;
};

const defaultStats: CourseProductStats = {
  total: 0,
  onShelf: 0,
  availableSku: 0,
  incompleteDeliveryRule: 0,
};

function certificateDimensionParams(value?: CertificateDimensionPath) {
  const params: {
    workTypeId?: number;
    workLevelId?: number;
    workDirectionId?: number;
  } = {};
  value?.forEach((item) => {
    const [type, id] = item.split(":");
    const numericId = Number(id);
    if (!Number.isFinite(numericId)) return;
    if (type === "type") params.workTypeId = numericId;
    if (type === "level") params.workLevelId = numericId;
    if (type === "direction") params.workDirectionId = numericId;
  });
  return params;
}

function statusTag(status: ProductStatus) {
  if (status === "ON_SHELF")
    return <StatusTag variant="success" label="已上架" />;
  if (status === "OFF_SHELF")
    return <StatusTag variant="danger" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function createFeeRow(partial?: Partial<ProductCreateFeeRow>): ProductCreateFeeRow {
  return {
    rowKey: partial?.rowKey ?? `fee-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    componentName: partial?.componentName ?? "鉴定费",
    componentType: partial?.componentType ?? "APPRAISAL_FEE",
    amount: partial?.amount,
    pricingMode: partial?.pricingMode ?? "FIXED",
    revenueIncluded: partial?.revenueIncluded ?? false,
    commissionIncluded: partial?.commissionIncluded ?? false,
    refundable: partial?.refundable ?? true,
    payableRequired: partial?.payableRequired ?? true,
    payableType: partial?.payableType ?? "APPRAISAL_FEE",
    payoutLimit: partial?.payoutLimit ?? 1,
  };
}

function resolvePayableType(componentType: string, payableRequired: boolean) {
  if (!payableRequired) return "NONE";
  return componentType === "APPRAISAL_FEE" ? "APPRAISAL_FEE" : "SUPPLIER_EXPENSE";
}

function getTrainingFeeAmount(product: CourseProductItem) {
  return (product.feeComponents ?? [])
    .filter((item) => item.componentType === "COURSE_FEE" && item.status === "ACTIVE")
    .reduce((total, item) => total + Number(item.amount ?? 0), 0);
}

function ProductCreateModal({
  certificates,
  onClose,
  onSaved,
  onSavedAndOnShelf,
}: {
  certificates: CertificateOptionItem[];
  onClose: () => void;
  onSaved: (id: number) => void;
  onSavedAndOnShelf: () => void;
}) {
  const [form] = Form.useForm<ProductFormValues>();
  const [saving, setSaving] = useState(false);
  const [savingAndOnShelf, setSavingAndOnShelf] = useState(false);
  const [skuOptions, setSkuOptions] = useState<ProductSkuOption[]>([]);
  const [trainingFeeAmount, setTrainingFeeAmount] = useState<number>();
  const [extraFeeRows, setExtraFeeRows] = useState<ProductCreateFeeRow[]>([
    createFeeRow({ amount: 295 }),
  ]);
  const certificateId = Form.useWatch("certificateId", form);
  const extraFeeTotal = extraFeeRows.reduce((total, item) => total + Number(item.amount ?? 0), 0);
  const productPriceAmount = Number(trainingFeeAmount ?? 0) + extraFeeTotal;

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

  function updateFeeRow(index: number, patch: Partial<ProductCreateFeeRow>) {
    setExtraFeeRows((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], ...patch };
      return next;
    });
  }

  function addAppraisalFee() {
    setExtraFeeRows((prev) => [
      ...prev,
      createFeeRow({
        rowKey: `appraisal-${Date.now()}`,
        amount: 295,
      }),
    ]);
  }

  async function createProductFromForm() {
    const values = await form.validateFields();
    if (trainingFeeAmount === undefined || trainingFeeAmount <= 0) {
      message.warning("请填写大于0的培训费");
      return undefined;
    }
    if (values.basePrice === undefined || values.basePrice < 0) {
      message.warning("请填写培训费底价");
      return undefined;
    }
    if (values.basePrice > trainingFeeAmount) {
      message.warning("培训费底价不能大于培训费");
      return undefined;
    }
    if (extraFeeRows.some((item) => !item.componentName.trim())) {
      message.warning("请填写费用项名称");
      return undefined;
    }
    return createCourseProduct({
      productName: values.productName.trim(),
      certificateId: values.certificateId,
      productType: values.productType,
      salesChannel: values.salesChannel,
      salePrice: productPriceAmount,
      basePrice: values.basePrice,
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
      feeComponents: [
        {
          componentName: "培训费",
          componentType: "COURSE_FEE",
          amount: String(trainingFeeAmount),
          pricingMode: "FIXED",
          revenueIncluded: true,
          commissionIncluded: true,
          refundable: true,
          payableRequired: false,
          payableType: "NONE",
          payoutLimit: 1,
          sort: 0,
          status: "ACTIVE",
        },
        ...extraFeeRows.map<CourseProductFeeComponent>((item, index) => ({
          componentName: item.componentName.trim(),
          componentType: item.componentType,
          amount: String(item.amount ?? 0),
          pricingMode: item.pricingMode,
          revenueIncluded: item.revenueIncluded,
          commissionIncluded: item.commissionIncluded,
          refundable: item.refundable,
          payableRequired: item.payableRequired,
          payableType: resolvePayableType(item.componentType, item.payableRequired),
          payoutLimit: item.componentType === "APPRAISAL_FEE" ? item.payoutLimit ?? 1 : 1,
          sort: index + 1,
          status: "ACTIVE",
        })),
      ],
    });
  }

  async function handleSubmit() {
    setSaving(true);
    try {
      const saved = await createProductFromForm();
      if (!saved) return;
      message.success("产品创建成功");
      onSaved(saved.id);
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "产品创建失败");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveAndOnShelf() {
    setSavingAndOnShelf(true);
    try {
      const saved = await createProductFromForm();
      if (!saved) return;
      await onShelfCourseProduct(saved.id);
      message.success("产品已保存并上架");
      onSavedAndOnShelf();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存并上架失败");
    } finally {
      setSavingAndOnShelf(false);
    }
  }

  return (
    <Modal
      open
      width={920}
      title="新增产品"
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission="product:package:create">
            <Button type="primary" loading={saving} disabled={savingAndOnShelf} onClick={handleSubmit}>
              继续配置
            </Button>
          </PermissionControl>
          <PermissionControl permission="product:package:create">
            <PermissionControl permission="product:package:on-shelf">
              <Button
                type="primary"
                loading={savingAndOnShelf}
                disabled={saving}
                onClick={handleSaveAndOnShelf}
              >
                保存并上架
              </Button>
            </PermissionControl>
          </PermissionControl>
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
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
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
            name="basePrice"
            label="培训费底价"
            rules={[{ required: true, message: "请输入培训费底价" }]}
          >
            <InputNumber min={0} precision={2} className="w-full" addonBefore="¥" placeholder="请输入培训费底价" />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            name="skuIds"
            label="默认SKU组合"
          >
            <Select
              className="product-create-sku-select"
              mode="multiple"
              maxTagCount="responsive"
              disabled={!certificateId}
              size="large"
              placeholder={
                certificateId ? "请选择当前证书下的SKU" : "请先选择主证书"
              }
              options={skuOptions.map((item) => ({
                value: item.id,
                label: item.skuName,
              }))}
            />
          </Form.Item>
          <div className="md:col-span-2">
            <div className="mb-3 flex flex-col gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-4 py-3 md:flex-row md:items-center md:justify-between">
              <div>
                <div className="text-sm font-semibold text-slate-900">费用组成</div>
                <div className="mt-1 text-xs text-slate-600">填写培训费和其他费用后，系统自动合计产品价格。</div>
              </div>
              <div className="text-left md:text-right">
                <div className="text-xs text-emerald-700">产品价格</div>
                <div className={`text-2xl font-semibold ${productPriceAmount > 0 ? "text-emerald-700" : "text-red-600"}`}>
                  ¥{productPriceAmount.toFixed(2)}
                </div>
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-white p-4">
              <div className="mb-2 flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-900">培训费</div>
                  <div className="mt-1 text-xs text-slate-500">产品价格由培训费和其他有效费用合计生成。</div>
                </div>
                <Tag color="green">必填</Tag>
              </div>
              <InputNumber
                className="w-full"
                min={0.01}
                precision={2}
                addonBefore="¥"
                placeholder="请输入培训费"
                value={trainingFeeAmount}
                onChange={(value) => setTrainingFeeAmount(value === null ? undefined : Number(value))}
              />
              <div className="mt-3 grid grid-cols-1 gap-2 text-sm md:grid-cols-3">
                <div className="rounded-md bg-slate-50 px-3 py-2">
                  <div className="text-xs text-slate-500">产品价格</div>
                  <div className="mt-1 font-semibold text-emerald-700">¥{productPriceAmount.toFixed(2)}</div>
                </div>
                <div className="rounded-md bg-slate-50 px-3 py-2">
                  <div className="text-xs text-slate-500">培训费</div>
                  <div className={`mt-1 font-semibold ${Number(trainingFeeAmount ?? 0) > 0 ? "text-slate-900" : "text-red-600"}`}>
                    ¥{Number(trainingFeeAmount ?? 0).toFixed(2)}
                  </div>
                </div>
                <div className="rounded-md bg-slate-50 px-3 py-2">
                  <div className="text-xs text-slate-500">其他费用</div>
                  <div className="mt-1 font-semibold text-slate-900">¥{extraFeeTotal.toFixed(2)}</div>
                </div>
              </div>
            </div>

            <div className="mt-3 rounded-md border border-slate-200 bg-white p-4">
              <div className="mb-3 flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-900">其他费用</div>
                  <div className="mt-1 text-xs text-slate-500">鉴定费默认不计入提成，可生成后续支出申请。</div>
                </div>
                <PermissionControl permission="product:package:create">
                  <Button size="small" onClick={addAppraisalFee}>添加鉴定费</Button>
                </PermissionControl>
              </div>
              <div className="space-y-3">
                {extraFeeRows.map((row, index) => (
                  <div key={row.rowKey} className="product-create-fee-row">
                    <div className="product-create-fee-main">
                      <div className="product-create-fee-name">
                        <div className="mb-1 text-xs text-slate-500">费用名称</div>
                        <Input
                          value={row.componentName}
                          maxLength={24}
                          placeholder="费用名称"
                          onChange={(event) => updateFeeRow(index, { componentName: event.target.value })}
                        />
                      </div>
                      <div className="product-create-fee-type">
                        <div className="mb-1 text-xs text-slate-500">费用类型</div>
                        <Select
                          value={row.componentType}
                          options={FEE_COMPONENT_TYPE_OPTIONS.filter((item) => item.value !== "COURSE_FEE")}
                          onChange={(value) => updateFeeRow(index, { componentType: value })}
                        />
                      </div>
                      <div className="product-create-fee-amount">
                        <div className="mb-1 text-xs text-slate-500">费用金额</div>
                        <InputNumber
                          className="w-full"
                          min={0}
                          precision={2}
                          addonBefore="¥"
                          value={row.amount}
                          onChange={(value) => updateFeeRow(index, { amount: value === null ? undefined : Number(value) })}
                        />
                      </div>
                      <div className="product-create-fee-action">
                        <div className="mb-1 text-xs text-transparent">操作</div>
                        <PermissionControl permission="product:package:create">
                          <Button
                            className="w-full"
                            color="danger"
                            variant="filled"
                            onClick={() => setExtraFeeRows((prev) => prev.filter((item) => item.rowKey !== row.rowKey))}
                          >
                            移除
                          </Button>
                        </PermissionControl>
                      </div>
                    </div>
                    <div className="product-create-fee-secondary">
                      <div className="product-create-fee-mode">
                        <div className="mb-1 text-xs text-slate-500">计价方式</div>
                        <Select
                          value={row.pricingMode}
                          options={FEE_PRICING_MODE_OPTIONS}
                          onChange={(value) => updateFeeRow(index, { pricingMode: value })}
                        />
                      </div>
                      <div className="product-create-fee-commission">
                        <div className="mb-1 text-xs text-slate-500">提成口径</div>
                        <Select
                          value={row.commissionIncluded ? "YES" : "NO"}
                          options={[
                            { value: "NO", label: "不计提成" },
                            { value: "YES", label: "计提成" },
                          ]}
                          onChange={(value) => updateFeeRow(index, { commissionIncluded: value === "YES" })}
                        />
                      </div>
                      <div className="product-create-fee-payable">
                        <div className="mb-1 text-xs text-slate-500">应付设置</div>
                        {row.componentType === "APPRAISAL_FEE" ? (
                          <div className="product-create-fee-payout">
                            <span>可支出</span>
                            <InputNumber
                              min={1}
                              max={100}
                              precision={0}
                              controls={false}
                              value={row.payoutLimit ?? 1}
                              onChange={(value) => updateFeeRow(index, { payoutLimit: value === null ? 1 : Number(value) })}
                            />
                            <span>次</span>
                          </div>
                        ) : (
                          <Select
                            value={row.payableRequired ? "YES" : "NO"}
                            options={[
                              { value: "YES", label: "生成应付" },
                              { value: "NO", label: "不生成" },
                            ]}
                            onChange={(value) =>
                              updateFeeRow(index, {
                                payableRequired: value === "YES",
                                payableType: resolvePayableType(row.componentType, value === "YES"),
                              })
                            }
                          />
                        )}
                      </div>
                    </div>
                  </div>
                ))}
                {extraFeeRows.length === 0 ? (
                  <div className="rounded-md bg-slate-50 py-5 text-center text-sm text-slate-500">暂无其他费用</div>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      </Form>
    </Modal>
  );
}

function CourseProductPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [filterForm] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({});
  const [records, setRecords] = useState<CourseProductItem[]>([]);
  const [stats, setStats] = useState(defaultStats);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [sortField, setSortField] = useState<ProductSortField>();
  const [sortOrder, setSortOrder] = useState<ProductSortOrder>();
  const [createOpen, setCreateOpen] = useState(false);
  const [editingSortId, setEditingSortId] = useState<number | null>(null);
  const [editingSortValue, setEditingSortValue] = useState<number>(0);
  const [editingSortSavingId, setEditingSortSavingId] = useState<number | null>(null);
  const [editingBasePriceId, setEditingBasePriceId] = useState<number | null>(null);
  const [editingBasePriceValue, setEditingBasePriceValue] = useState<number>(0);
  const [editingBasePriceSavingId, setEditingBasePriceSavingId] = useState<number | null>(null);
  const canSortProduct = hasPermission(user, "product:package:sort");
  const canUpdateProduct = hasPermission(user, "product:package:update");
  const buildProductQueryFilters = (values: FilterValues) => {
    const { certificateDimension, ...rest } = values;
    return {
      ...rest,
      ...certificateDimensionParams(certificateDimension),
    };
  };

  async function loadData(
    nextPage = page,
    nextPageSize = pageSize,
    nextFilters = filters,
    nextSortField = sortField,
    nextSortOrder = sortOrder,
  ) {
    setLoading(true);
    try {
      const [list, stat] = await Promise.all([
        fetchCourseProducts({
          ...buildProductQueryFilters(nextFilters),
          sortBy: nextSortField,
          sortOrder: nextSortOrder,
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

  const handleTableChange: TableProps<CourseProductItem>["onChange"] = (
    _pagination,
    _filters,
    sorter,
    extra,
  ) => {
    if (extra.action !== "sort") return;
    const nextSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    const field = typeof nextSorter?.field === "string" ? nextSorter.field : undefined;
    const order =
      nextSorter?.order === "ascend" || nextSorter?.order === "descend"
        ? nextSorter.order
        : undefined;
    if ((field === "orderCount" || field === "sortOrder") && order) {
      setSortField(field);
      setSortOrder(order);
      loadData(1, pageSize, filters, field, order);
      return;
    }
    setSortField(undefined);
    setSortOrder(undefined);
    loadData(1, pageSize, filters, undefined, undefined);
  };

  async function handleSaveInlineSortOrder(record: CourseProductItem) {
    const normalizedSortValue = Number(editingSortValue ?? 0);
    if (Number.isNaN(normalizedSortValue) || normalizedSortValue < 0) {
      message.warning("请输入不小于0的排序值");
      return;
    }
    setEditingSortSavingId(record.id);
    try {
      await updateCourseProductSortOrder(record.id, normalizedSortValue);
      message.success("排序已更新");
      setEditingSortId(null);
      loadData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "排序更新失败");
    } finally {
      setEditingSortSavingId(null);
    }
  }

  async function handleSaveInlineBasePrice(record: CourseProductItem) {
    const normalizedBasePrice = Number(editingBasePriceValue ?? 0);
    if (Number.isNaN(normalizedBasePrice) || normalizedBasePrice < 0) {
      message.warning("请输入不小于0的培训费底价");
      return;
    }
    const trainingFeeAmount = getTrainingFeeAmount(record);
    if (trainingFeeAmount > 0 && normalizedBasePrice > trainingFeeAmount) {
      message.warning("培训费底价不能大于培训费");
      return;
    }
    setEditingBasePriceSavingId(record.id);
    try {
      await updateCourseProduct(record.id, {
        productName: record.productName,
        certificateId: record.certificateId,
        productType: record.productType,
        classTag: record.classTag,
        salesChannel: record.salesChannel,
        salePrice: record.salePrice === undefined ? undefined : Number(record.salePrice),
        basePrice: normalizedBasePrice,
        originalPrice: record.originalPrice === undefined ? undefined : Number(record.originalPrice),
        isAgreementPrice: record.isAgreementPrice,
        validityType: record.validityType,
        validityDays: record.validityDays,
        saleScope: record.saleScope?.length ? record.saleScope : ["ADMIN"],
        deliverySummary: record.deliverySummary,
        status: record.status,
        sortOrder: record.sortOrder,
        remark: record.remark,
      });
      message.success("培训费底价已更新");
      setEditingBasePriceId(null);
      loadData();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "培训费底价更新失败");
    } finally {
      setEditingBasePriceSavingId(null);
    }
  }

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
      title: "证书",
      dataIndex: "certificateName",
      width: 220,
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
      width: 240,
      render: (items: CourseProductItem["skuItems"] = []) =>
        items.length > 0 ? (
          <Space size={[4, 4]} wrap>
            {items.slice(0, 6).map((item) => (
              <Tag key={item.skuId}>{item.skuName ?? item.skuId}</Tag>
            ))}
            {items.length > 6 ? <Tag>+{items.length - 6}</Tag> : null}
          </Space>
        ) : (
          "-"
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
      title: "订单数量",
      dataIndex: "orderCount",
      width: 110,
      align: "right",
      sorter: true,
      sortOrder: sortField === "orderCount" ? sortOrder : null,
      render: (value: number) => <span className="font-semibold text-slate-900">{value ?? 0}</span>,
    },
    {
      title: "排序",
      dataIndex: "sortOrder",
      width: 90,
      align: "right",
      sorter: true,
      sortOrder: sortField === "sortOrder" ? sortOrder : null,
      render: (value: number, record) => {
        const displayValue = value ?? 0;
        if (editingSortId === record.id) {
          return (
            <InputNumber
              autoFocus
              className="w-20"
              min={0}
              max={999999}
              precision={0}
              controls={false}
              value={editingSortValue}
              disabled={editingSortSavingId === record.id}
              onClick={(event) => event.stopPropagation()}
              onChange={(nextValue) => setEditingSortValue(nextValue === null ? 0 : Number(nextValue))}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  handleSaveInlineSortOrder(record);
                }
                if (event.key === "Escape") {
                  setEditingSortId(null);
                }
              }}
              onBlur={() => {
                if (editingSortSavingId !== record.id) {
                  setEditingSortId(null);
                }
              }}
            />
          );
        }
        if (!canSortProduct) return displayValue;
        return (
          <button
            className="font-semibold text-blue-600 hover:text-blue-700"
            title="点击编辑排序，数值越大越靠前"
            onClick={() => {
              setEditingSortId(record.id);
              setEditingSortValue(displayValue);
            }}
          >
            {displayValue}
          </button>
        );
      },
    },
    {
      title: "培训费底价",
      width: 130,
      render: (_, record) => {
        const displayValue = record.basePrice === undefined ? 0 : Number(record.basePrice);
        if (editingBasePriceId === record.id) {
          return (
            <InputNumber
              autoFocus
              className="w-28"
              min={0}
              precision={2}
              controls={false}
              value={editingBasePriceValue}
              disabled={editingBasePriceSavingId === record.id}
              onClick={(event) => event.stopPropagation()}
              onChange={(nextValue) =>
                setEditingBasePriceValue(nextValue === null ? 0 : Number(nextValue))
              }
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  handleSaveInlineBasePrice(record);
                }
                if (event.key === "Escape") {
                  setEditingBasePriceId(null);
                }
              }}
              onBlur={() => {
                if (editingBasePriceSavingId !== record.id) {
                  setEditingBasePriceId(null);
                }
              }}
            />
          );
        }
        if (!canUpdateProduct) {
          return (
            <span className="font-semibold text-slate-700">
              ¥{record.basePrice ?? "0.00"}
            </span>
          );
        }
        return (
          <button
            className="font-semibold text-blue-600 hover:text-blue-700"
            title="点击编辑培训费底价"
            onClick={() => {
              setEditingBasePriceId(record.id);
              setEditingBasePriceValue(displayValue);
            }}
          >
            ¥{record.basePrice ?? "0.00"}
          </button>
        );
      },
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
      title: "创建时间",
      dataIndex: "createdAt",
      width: 160,
      render: formatDateTime,
    },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 160,
      render: formatDateTime,
    },
    {
      title: "操作",
      width: 170,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="product:package:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                window.open(`/education/course-products/${record.id}`, "_blank", "noopener,noreferrer");
              }}
            >
              配置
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
            <Form.Item name="certificateDimension" label="工种/等级/方向">
              <CertificateDimensionCascader placeholder="全部工种/等级/方向" />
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
          scroll={{ x: 1900 }}
          onChange={handleTableChange}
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
          onSavedAndOnShelf={() => {
            setCreateOpen(false);
            loadData(1, pageSize, filters);
          }}
        />
      ) : null}

    </div>
  );
}

export default CourseProductPage;
