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
  Pagination,
  Space,
  Spin,
  Switch,
  Tabs,
  Tag,
  message,
  type TableColumnsType,
} from "antd";
import {
  copyCourseProduct,
  fetchCourseProduct,
  onShelfCourseProduct,
  previewCourseProductDelivery,
  replaceCourseProductFeeComponents,
  replaceCourseProductSkus,
  updateCourseProduct,
  type CourseProductFeeComponent,
  type CourseProductItem,
  type CourseProductSkuItem,
  type DeliveryPreviewResponse,
} from "@/api/courseProduct";
import { fetchCertificateOptions, type CertificateOptionItem } from "@/api/certificates";
import { fetchTargetOperationLogs, type OperationLogItem } from "@/api/operationLogs";
import { fetchProductSkuOptions, type ProductSkuOption } from "@/api/productSku";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import QuestionBankEntitlementPanel from "./QuestionBankEntitlementPanel";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  formatDateTimeSecond,
} from "@/utils/date";
import {
  DELIVERY_TEMPLATE_LABELS,
  DELIVERY_TRIGGER_RULE_LABELS,
  FEE_COMPONENT_TYPE_OPTIONS,
  FEE_PRICING_MODE_OPTIONS,
  FEE_STATUS_OPTIONS,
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
  certificateId: number;
  productType: string;
  classTag?: string;
  salesChannel: string;
  remark?: string;
  basePrice?: number;
  originalPrice?: number;
  isAgreementPrice?: boolean;
  validityType?: string;
  validityDays?: number;
  saleScope?: string[];
  deliverySummary?: string;
};

type FeeComponentRow = CourseProductFeeComponent & {
  rowKey: string;
  amountNumber?: number;
};

function createFeeRow(partial?: Partial<FeeComponentRow>): FeeComponentRow {
  return {
    rowKey: partial?.rowKey ?? `fee-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    componentCode: partial?.componentCode,
    componentName: partial?.componentName ?? "培训费",
    componentType: partial?.componentType ?? "COURSE_FEE",
    amount: partial?.amount,
    amountNumber: partial?.amountNumber,
    pricingMode: partial?.pricingMode ?? "MANUAL",
    revenueIncluded: partial?.revenueIncluded ?? true,
    commissionIncluded: partial?.commissionIncluded ?? true,
    refundable: partial?.refundable ?? true,
    payableRequired: partial?.payableRequired ?? false,
    payableType: partial?.payableType ?? "NONE",
    payoutLimit: partial?.payoutLimit ?? 1,
    payeeType: partial?.payeeType,
    payeeId: partial?.payeeId,
    payeeName: partial?.payeeName,
    payeeSnapshot: partial?.payeeSnapshot ?? {},
    sort: partial?.sort ?? 0,
    status: partial?.status ?? "ACTIVE",
    remark: partial?.remark,
    id: partial?.id,
    productId: partial?.productId,
  };
}

function toFeeRows(items: CourseProductFeeComponent[]): FeeComponentRow[] {
  const rows = items.map((item, index) =>
    createFeeRow({
      ...item,
      ...(item.componentType === "COURSE_FEE"
        ? {
            componentName: "培训费",
            pricingMode: "FIXED",
            revenueIncluded: true,
            commissionIncluded: true,
            payableRequired: false,
            payableType: "NONE",
            status: "ACTIVE",
          }
        : {}),
      rowKey: String(item.id ?? `${item.componentCode}-${index}`),
      amountNumber: item.amount !== undefined ? Number(item.amount) : undefined,
    }),
  );
  if (!rows.some((item) => item.componentType === "COURSE_FEE" && item.status === "ACTIVE")) {
    rows.unshift(
      createFeeRow({
        rowKey: `training-required-${Date.now()}`,
        componentName: "培训费",
        componentType: "COURSE_FEE",
        pricingMode: "FIXED",
        revenueIncluded: true,
        commissionIncluded: true,
        refundable: true,
        payableRequired: false,
        payableType: "NONE",
        status: "ACTIVE",
      }),
    );
  }
  return rows.sort((first, second) => {
    if (first.componentType === "COURSE_FEE") return -1;
    if (second.componentType === "COURSE_FEE") return 1;
    return (first.sort ?? 0) - (second.sort ?? 0);
  });
}

function formatMoney(value: number) {
  return value.toFixed(2);
}

function resolvePayableType(componentType: string, payableRequired: boolean) {
  if (!payableRequired) return "NONE";
  return componentType === "APPRAISAL_FEE" ? "APPRAISAL_FEE" : "SUPPLIER_EXPENSE";
}

function productStatusTag(status: string) {
  if (status === "ON_SHELF") return <StatusTag variant="success" label="已上架" />;
  if (status === "OFF_SHELF") return <StatusTag variant="danger" label="已下架" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function formatDeliveryTriggerRule(triggerRule?: string) {
  if (!triggerRule) return "-";
  return DELIVERY_TRIGGER_RULE_LABELS[triggerRule as keyof typeof DELIVERY_TRIGGER_RULE_LABELS] ?? triggerRule;
}

function OperationLogList({ loading, records }: { loading: boolean; records: OperationLogItem[] }) {
  if (loading) {
    return (
      <div className="flex justify-center py-8">
        <Spin />
      </div>
    );
  }
  if (!records.length) {
    return <div className="rounded-md bg-slate-50 py-8 text-center text-sm text-slate-500">暂无修改记录</div>;
  }
  return (
    <div className="product-operation-log-list">
      {records.map((record) => (
        <div key={record.id} className="product-operation-log-item">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-semibold text-slate-900">{record.content || "操作记录"}</div>
            <Tag color={record.success === false ? "red" : "green"}>{record.success === false ? "失败" : "成功"}</Tag>
          </div>
          <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-2">
            <span>操作人：{record.operatorName || "系统"}</span>
            <span>操作时间：{formatDateTimeSecond(record.createdAt, "")}</span>
            <span>操作类型：{record.operationType || "-"}</span>
            <span>请求：{record.requestMethod || ""} {record.requestPath || ""}</span>
          </div>
        </div>
      ))}
    </div>
  );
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
  const [feeComponents, setFeeComponents] = useState<FeeComponentRow[]>([]);
  const [deliveryPreview, setDeliveryPreview] = useState<DeliveryPreviewResponse | null>(null);
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [addSkuOpen, setAddSkuOpen] = useState(false);
  const [operationLogs, setOperationLogs] = useState<OperationLogItem[]>([]);
  const [operationLogsLoading, setOperationLogsLoading] = useState(false);
  const [operationLogsPage, setOperationLogsPage] = useState(1);
  const [operationLogsTotal, setOperationLogsTotal] = useState(0);

  async function loadOperationLogs(nextPage = 1) {
    if (!productId) return;
    setOperationLogsLoading(true);
    try {
      const data = await fetchTargetOperationLogs({
        targetType: "education_course_product",
        targetId: productId,
        page: nextPage,
        pageSize: 10,
      });
      setOperationLogs(data.items);
      setOperationLogsPage(data.page);
      setOperationLogsTotal(data.total);
    } catch (error) {
      setOperationLogs([]);
      message.warning(error instanceof Error ? error.message : "修改记录加载失败");
    } finally {
      setOperationLogsLoading(false);
    }
  }

  async function loadData() {
    if (!productId) return;
    setLoading(true);
    try {
      const [detail, certificateOptions] = await Promise.all([
        fetchCourseProduct(productId),
        fetchCertificateOptions(),
      ]);
      const [previewResult] = await Promise.all([
        previewCourseProductDelivery(productId),
        loadOperationLogs(1),
      ]);
      setProduct(detail);
      setCertificates(certificateOptions);
      setSkuItems(detail.skuItems ?? []);
      setFeeComponents(toFeeRows(detail.feeComponents ?? []));
      setDeliveryPreview(previewResult);
      form.setFieldsValue({
        productName: detail.productName,
        certificateId: detail.certificateId,
        productType: detail.productType,
        classTag: detail.classTag,
        salesChannel: detail.salesChannel,
        remark: detail.remark,
        basePrice: detail.basePrice ? Number(detail.basePrice) : undefined,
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
  const currentTrainingFeeAmount = useMemo(
    () =>
      feeComponents
        .filter((item) => item.componentType === "COURSE_FEE" && item.status === "ACTIVE")
        .reduce((total, item) => total + Number(item.amountNumber ?? 0), 0),
    [feeComponents],
  );

  async function saveBase() {
    if (!product) return;
    const values = await form.validateFields();
    const nextBasePrice = values.basePrice ?? (product.basePrice ? Number(product.basePrice) : undefined);
    if (nextBasePrice !== undefined && currentTrainingFeeAmount > 0 && nextBasePrice > currentTrainingFeeAmount) {
      message.warning("培训费底价不能大于培训费");
      return;
    }
    setSaving(true);
    try {
      const saved = await updateCourseProduct(product.id, {
        productName: values.productName.trim(),
        certificateId: values.certificateId,
        productType: values.productType,
        classTag: values.classTag,
        salesChannel: values.salesChannel,
        salePrice: product.salePrice ? Number(product.salePrice) : undefined,
        basePrice: nextBasePrice,
        originalPrice: values.originalPrice ?? (product.originalPrice ? Number(product.originalPrice) : undefined),
        isAgreementPrice: values.isAgreementPrice ?? product.isAgreementPrice,
        validityType: values.validityType ?? product.validityType,
        validityDays: values.validityDays ?? product.validityDays,
        saleScope: values.saleScope ?? product.saleScope,
        deliverySummary: values.deliverySummary ?? product.deliverySummary,
        status: product.status,
        sortOrder: product.sortOrder,
        remark: values.remark,
      });
      setProduct(saved);
      setSkuItems(saved.skuItems ?? []);
      setFeeComponents(toFeeRows(saved.feeComponents ?? feeComponents));
      loadOperationLogs(operationLogsPage);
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
      setFeeComponents(toFeeRows(saved.feeComponents ?? feeComponents));
      setDeliveryPreview(await previewCourseProductDelivery(product.id));
      loadOperationLogs(operationLogsPage);
      message.success("SKU组合已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "SKU组合保存失败");
    } finally {
      setSaving(false);
    }
  }

  function updateFeeRow(index: number, patch: Partial<FeeComponentRow>) {
    setFeeComponents((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], ...patch };
      return next;
    });
  }

  function addAppraisalFee() {
    setFeeComponents((prev) => [
      ...prev,
      createFeeRow({
        rowKey: `appraisal-${Date.now()}`,
        componentName: "鉴定费",
        componentType: "APPRAISAL_FEE",
        pricingMode: "FIXED",
        revenueIncluded: false,
        commissionIncluded: false,
        refundable: true,
        payableRequired: true,
        payableType: "APPRAISAL_FEE",
        payoutLimit: 1,
        sort: prev.length,
      }),
    ]);
  }

  async function saveFeeComponents() {
    if (!product) return;
    if (feeComponents.some((item) => !item.componentName?.trim())) {
      message.warning("请填写费用项名称");
      return;
    }
    const trainingFees = feeComponents.filter((item) => item.componentType === "COURSE_FEE" && item.status === "ACTIVE");
    if (trainingFees.length !== 1) {
      message.warning("培训费为基础费用，必须保留一项");
      return;
    }
    const trainingFeeAmount = Number(trainingFees[0].amountNumber ?? 0);
    if (trainingFeeAmount <= 0) {
      message.warning("请填写大于0的培训费");
      return;
    }
    const productPriceTotal = feeComponents.reduce(
      (total, item) => total + (item.status === "ACTIVE" ? Number(item.amountNumber ?? 0) : 0),
      0,
    );
    if (productPriceTotal <= 0) {
      message.warning("产品价格必须大于0");
      return;
    }
    setSaving(true);
    try {
      const result = await replaceCourseProductFeeComponents(
        product.id,
        feeComponents.map((item, index) => ({
          ...item,
          componentName: item.componentType === "COURSE_FEE" ? "培训费" : item.componentName.trim(),
          pricingMode: item.componentType === "COURSE_FEE" ? "FIXED" : item.pricingMode,
          revenueIncluded: item.componentType === "COURSE_FEE" ? true : item.revenueIncluded,
          commissionIncluded: item.componentType === "COURSE_FEE" ? true : item.commissionIncluded,
          payableRequired: item.componentType === "COURSE_FEE" ? false : item.payableRequired,
          amount: item.amountNumber === undefined ? undefined : String(item.amountNumber),
          sort: index,
          payableType: item.componentType === "COURSE_FEE" ? "NONE" : resolvePayableType(item.componentType, item.payableRequired),
          payoutLimit: item.componentType === "APPRAISAL_FEE" ? item.payoutLimit ?? 1 : 1,
          payeeName: item.payeeName?.trim() || undefined,
          remark: item.remark?.trim() || undefined,
        })),
      );
      setFeeComponents(toFeeRows(result.items));
      setProduct({ ...product, feeComponents: result.items, salePrice: result.salePrice });
      form.setFieldsValue({
        basePrice: product.basePrice ? Number(product.basePrice) : undefined,
        originalPrice: product.originalPrice ? Number(product.originalPrice) : undefined,
      });
      loadOperationLogs(operationLogsPage);
      message.success("费用构成已保存");
    } catch (error) {
      message.error(error instanceof Error ? error.message : "费用构成保存失败");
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
        <PermissionControl permission="product:package:update">
          <Button size="small" onClick={() => setSkuItems((prev) => prev.filter((item) => item.skuId !== record.skuId))}>
            移除
          </Button>
        </PermissionControl>
      ),
    },
  ];

  const otherFeeTotal = feeComponents.reduce(
    (total, item) => total + (item.status === "ACTIVE" && item.componentType !== "COURSE_FEE" ? Number(item.amountNumber ?? 0) : 0),
    0,
  );
  const trainingFeeTotal = feeComponents.reduce(
    (total, item) => total + (item.status === "ACTIVE" && item.componentType === "COURSE_FEE" ? Number(item.amountNumber ?? 0) : 0),
    0,
  );
  const productPriceTotal = trainingFeeTotal + otherFeeTotal;
  const revenueTotal = feeComponents.reduce(
    (total, item) =>
      total +
      (item.status === "ACTIVE" && item.revenueIncluded ? Number(item.amountNumber ?? 0) : 0),
    0,
  );
  const commissionTotal = feeComponents.reduce(
    (total, item) =>
      total +
      (item.status === "ACTIVE" && item.commissionIncluded ? Number(item.amountNumber ?? 0) : 0),
    0,
  );

  const feeColumns: TableColumnsType<FeeComponentRow> = [
    {
      title: "费用项",
      width: 180,
      fixed: "left",
      render: (_, record, index) => (
        record.componentType === "COURSE_FEE" ? (
          <div className="flex items-center gap-2">
            <span className="font-semibold text-slate-900">培训费</span>
            <Tag color="green">基础必填</Tag>
          </div>
        ) : (
          <Input
            className="fee-editor-control"
            value={record.componentName}
            maxLength={100}
            placeholder="费用项名称"
            onChange={(event) => updateFeeRow(index, { componentName: event.target.value })}
          />
        )
      ),
    },
    {
      title: "编码",
      width: 130,
      render: (_, record) => <span className="text-xs text-slate-500">{record.componentCode || "保存后生成"}</span>,
    },
    {
      title: "类型",
      width: 140,
      render: (_, record, index) => (
        <Select
          className="fee-editor-control"
          disabled={record.componentType === "COURSE_FEE"}
          value={record.componentType}
          options={record.componentType === "COURSE_FEE" ? FEE_COMPONENT_TYPE_OPTIONS : FEE_COMPONENT_TYPE_OPTIONS.filter((item) => item.value !== "COURSE_FEE")}
          onChange={(value) => updateFeeRow(index, { componentType: value })}
        />
      ),
    },
    {
      title: "金额",
      width: 140,
      render: (_, record, index) => (
        <InputNumber
          className="fee-editor-control"
          min={0}
          precision={2}
          value={record.amountNumber}
          addonBefore="¥"
          onChange={(value) => updateFeeRow(index, { amountNumber: value === null ? undefined : Number(value) })}
        />
      ),
    },
    {
      title: "定价",
      width: 130,
      render: (_, record, index) => (
        <Select
          className="fee-editor-control"
          disabled={record.componentType === "COURSE_FEE"}
          value={record.pricingMode}
          options={FEE_PRICING_MODE_OPTIONS}
          onChange={(value) => updateFeeRow(index, { pricingMode: value })}
        />
      ),
    },
    {
      title: "收入",
      width: 90,
      render: (_, record, index) => (
        <Switch
          className="fee-editor-switch"
          disabled={record.componentType === "COURSE_FEE"}
          checked={record.revenueIncluded}
          checkedChildren="计"
          unCheckedChildren="否"
          onChange={(value) => updateFeeRow(index, { revenueIncluded: value })}
        />
      ),
    },
    {
      title: "提成",
      width: 90,
      render: (_, record, index) => (
        <Switch
          className="fee-editor-switch"
          disabled={record.componentType === "COURSE_FEE"}
          checked={record.commissionIncluded}
          checkedChildren="计"
          unCheckedChildren="否"
          onChange={(value) => updateFeeRow(index, { commissionIncluded: value })}
        />
      ),
    },
    {
      title: "应付",
      width: 130,
      render: (_, record, index) => (
        record.componentType === "APPRAISAL_FEE" ? (
          <InputNumber
            className="fee-editor-control"
            min={1}
            max={100}
            precision={0}
            addonAfter="次"
            value={record.payoutLimit ?? 1}
            onChange={(value) => updateFeeRow(index, { payoutLimit: value === null ? 1 : Number(value) })}
          />
        ) : (
          <Switch
            className="fee-editor-switch"
            disabled={record.componentType === "COURSE_FEE"}
            checked={record.payableRequired}
            checkedChildren="生成"
            unCheckedChildren="不生成"
            onChange={(value) =>
              updateFeeRow(index, {
                payableRequired: value,
                payableType: resolvePayableType(record.componentType, value),
              })
            }
          />
        )
      ),
    },
    {
      title: "收款方",
      width: 180,
      render: (_, record, index) => (
        <Input
          className="fee-editor-control"
          value={record.payeeName}
          maxLength={200}
          placeholder={record.payableRequired ? "鉴定站/供应商名称" : "可选"}
          onChange={(event) => updateFeeRow(index, { payeeName: event.target.value })}
        />
      ),
    },
    {
      title: "状态",
      width: 120,
      render: (_, record, index) => (
        <Select
          className="fee-editor-control"
          disabled={record.componentType === "COURSE_FEE"}
          value={record.status}
          options={FEE_STATUS_OPTIONS}
          onChange={(value) => updateFeeRow(index, { status: value })}
        />
      ),
    },
    {
      title: "操作",
      width: 90,
      fixed: "right",
      render: (_, record) => (
        record.componentType === "COURSE_FEE" ? (
          <span className="text-xs text-slate-400">不可移除</span>
        ) : (
          <PermissionControl permission="product:fee-component:update">
            <Button
              size="small"
              color="danger"
              variant="filled"
              onClick={() => setFeeComponents((prev) => prev.filter((item) => item.rowKey !== record.rowKey))}
            >
              移除
            </Button>
          </PermissionControl>
        )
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
                loadOperationLogs(operationLogsPage);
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
          <span><i className="bi bi-currency-yen mr-1" />{product.isAgreementPrice ? "协议价" : product.salePrice ?? "0.00"}</span>
          <span><i className="bi bi-graph-down mr-1" />培训费底价 ¥{product.basePrice ?? "0.00"}</span>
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
                      <div className="grid grid-cols-1 gap-x-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                        <Form.Item name="productName" label="产品名称" rules={[{ required: true, message: "请输入产品名称" }]}>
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
                        <Form.Item label="售价">
                          <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2 font-semibold text-emerald-700">
                            ¥{product.salePrice ?? "0.00"}
                          </div>
                        </Form.Item>
                        <Form.Item name="basePrice" label="培训费底价" rules={[{ required: true, message: "请输入培训费底价" }]}>
                          <InputNumber min={0} precision={2} className="w-full" addonBefore="¥" />
                        </Form.Item>
                        <Form.Item className="md:col-span-2" name="remark" label="产品备注">
                          <Input.TextArea rows={4} maxLength={500} />
                        </Form.Item>
                      </div>
                      <div className="flex justify-end">
                        <PermissionControl permission="product:package:update">
                          <Button type="primary" loading={saving} onClick={saveBase}>保存基本信息</Button>
                        </PermissionControl>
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
                    extra={
                      <PermissionControl permission="product:package:update">
                        <Button type="primary" onClick={() => setAddSkuOpen(true)}><i className="bi bi-plus mr-1" />添加SKU</Button>
                      </PermissionControl>
                    }
                  >
                    <DataTable rowKey="skuId" columns={skuColumns} dataSource={skuItems} pagination={false} scroll={{ x: 1100 }} />
                    <div className="mt-4 flex justify-end">
                      <PermissionControl permission="product:package:update">
                        <Button type="primary" loading={saving} onClick={() => saveSkuItems()}>保存SKU组合</Button>
                      </PermissionControl>
                    </div>
                  </Card>
                ),
              },
              {
                key: "question-bank",
                label: <span><i className="bi bi-book mr-1" />题库权益</span>,
                children: <QuestionBankEntitlementPanel product={product} skuItems={skuItems} />,
              },
              {
                key: "fee",
                label: <span><i className="bi bi-receipt mr-1" />费用构成</span>,
                children: (
                  <Card
                    title="费用构成"
                    extra={
                      <Space wrap>
                        <PermissionControl permission="product:fee-component:update">
                          <Button onClick={addAppraisalFee}>
                            <i className="bi bi-plus mr-1" />
                            鉴定费
                          </Button>
                        </PermissionControl>
                        <PermissionControl permission="product:fee-component:update">
                          <Button type="primary" loading={saving} onClick={saveFeeComponents}>
                            保存费用构成
                          </Button>
                        </PermissionControl>
                      </Space>
                    }
                  >
                    <div className="mb-3 grid grid-cols-1 gap-3 md:grid-cols-4">
                      <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
                        <div className="text-xs text-slate-500">产品价格</div>
                        <div className="mt-1 text-lg font-semibold text-emerald-700">¥{formatMoney(productPriceTotal)}</div>
                      </div>
                      <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
                        <div className="text-xs text-slate-500">培训费</div>
                        <div className={`mt-1 text-lg font-semibold ${trainingFeeTotal > 0 ? "text-slate-900" : "text-red-600"}`}>
                          ¥{formatMoney(trainingFeeTotal)}
                        </div>
                      </div>
                      <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
                        <div className="text-xs text-slate-500">其他费用</div>
                        <div className="mt-1 text-lg font-semibold text-slate-900">¥{formatMoney(otherFeeTotal)}</div>
                      </div>
                      <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2">
                        <div className="text-xs text-slate-500">计收入/提成基数</div>
                        <div className="mt-1 text-lg font-semibold text-emerald-700">¥{formatMoney(revenueTotal)}</div>
                      </div>
                    </div>
                    <DataTable
                      className="fee-components-table"
                      rowKey="rowKey"
                      columns={feeColumns}
                      dataSource={feeComponents}
                      pagination={false}
                      scroll={{ x: 1500 }}
                    />
                    {feeComponents.length === 0 ? (
                      <div className="py-6 text-center text-sm text-slate-500">
                        暂无费用构成，请先填写培训费。
                      </div>
                    ) : null}
                  </Card>
                ),
              },
              {
                key: "delivery",
                label: <span><i className="bi bi-truck mr-1" />交付预览</span>,
                children: (
                  <Card
                    title="交付预览"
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
                        <Form.Item label="产品价格">
                          <div className="rounded-md border border-slate-100 bg-slate-50 px-3 py-2 font-semibold text-emerald-700">
                            ¥{product.salePrice ?? "0.00"}
                          </div>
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
                        <PermissionControl permission="product:package:update">
                          <Button type="primary" loading={saving} onClick={saveBase}>保存销售设置</Button>
                        </PermissionControl>
                      </div>
                    </Form>
                  </Card>
                ),
              },
              {
                key: "logs",
                label: <span><i className="bi bi-clock-history mr-1" />修改记录</span>,
                children: (
                  <Card
                    title="修改记录"
                    extra={
                      <Button loading={operationLogsLoading} onClick={() => loadOperationLogs(operationLogsPage)}>
                        刷新
                      </Button>
                    }
                  >
                    <OperationLogList loading={operationLogsLoading} records={operationLogs} />
                    {operationLogsTotal > 10 ? (
                      <div className="mt-4 flex justify-end">
                        <Pagination
                          size="small"
                          current={operationLogsPage}
                          pageSize={10}
                          total={operationLogsTotal}
                          showSizeChanger={false}
                          showTotal={(total) => `共 ${total} 条`}
                          onChange={(nextPage) => loadOperationLogs(nextPage)}
                        />
                      </div>
                    ) : null}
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
          <Card title={<span><i className="bi bi-receipt mr-1" />财务口径</span>} size="small">
            <div className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-500">费用项</span>
                <span>{feeComponents.length} 项</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">计收入</span>
                <span>¥{formatMoney(revenueTotal)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">提成基数</span>
                <span>¥{formatMoney(commissionTotal)}</span>
              </div>
              <div className="border-t border-slate-100 pt-2 text-xs text-slate-500">
                鉴定费可配置为不计收入、不计提成，并生成鉴定费应付来源。
              </div>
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
