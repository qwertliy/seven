import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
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
  createProductSku,
  fetchProductSkuStats,
  fetchProductSkus,
  updateProductSku,
  updateProductSkuStatus,
  type ProductSkuItem,
  type ProductSkuPayload,
  type ProductSkuStats,
  type SkuStatus,
} from "@/api/productSku";
import {
  fetchCertificateOptions,
  type CertificateOptionItem,
} from "@/api/certificates";
import {
  fetchEducationCourses,
  type EducationCourseItem,
} from "@/api/educationCourses";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import {
  DELIVERY_TEMPLATE_LABELS,
  DELIVERY_TEMPLATE_OPTIONS,
  SALE_MODE_LABELS,
  SALE_MODE_OPTIONS,
  SKU_CATEGORY_LABELS,
  SKU_CATEGORY_OPTIONS,
  SKU_STATUS_OPTIONS,
} from "@/constants/product";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

type FilterValues = {
  keyword?: string;
  category?: string;
  certificateId?: number;
  deliveryTemplate?: string;
  saleMode?: string;
  status?: SkuStatus;
};

type SkuFormValues = {
  skuName: string;
  skuCode: string;
  category: string;
  certificateIds: number[];
  deliveryTemplate: string;
  saleMode: string;
  basePrice?: number;
  status: SkuStatus;
  validityDays?: number;
  beforeExamDays?: number;
  bookingLimitType?: string;
  bookingLimitCount?: number;
  materialItems?: string;
  slaHours?: number;
  courseIds?: number[];
  resourceSummary?: string;
  remark?: string;
};

type ModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; record: ProductSkuItem };

const defaultStats: ProductSkuStats = {
  total: 0,
  certService: 0,
  courseAndQuestionBank: 0,
  singleSale: 0,
  categoryCounts: {},
};

const SKU_CATEGORY_PREFIX: Record<string, string> = {
  CERT_SERVICE: "CERT",
  ONLINE_COURSE: "ONLINE",
  QUESTION_BANK: "QB",
  OFFLINE_PRACTICE: "OFFLINE",
  MOCK_EXAM: "EXAM",
  ENTERPRISE_CUSTOM: "CUSTOM",
};

const DELIVERY_TEMPLATE_PREFIX: Record<string, string> = {
  IMMEDIATE_OPEN: "NOW",
  BEFORE_EXAM_OPEN: "BEFORE",
  OFFLINE_BOOKING: "BOOK",
  MATERIAL_SERVICE: "MATERIAL",
  MANUAL_SERVICE: "MANUAL",
};

function buildSkuCode(
  values: Pick<SkuFormValues, "skuName" | "category" | "deliveryTemplate">
) {
  const rawName = values.skuName?.trim();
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
    .slice(0, 14);
  const categoryPrefix = SKU_CATEGORY_PREFIX[values.category] ?? "GEN";
  const templatePrefix =
    DELIVERY_TEMPLATE_PREFIX[values.deliveryTemplate] ?? "RULE";
  return ["SKU", categoryPrefix, nameCode || "ITEM", templatePrefix].join("");
}

function statusTag(status: SkuStatus) {
  if (status === "ACTIVE") return <StatusTag variant="success" label="启用" />;
  if (status === "DISABLED") return <StatusTag variant="danger" label="停用" />;
  return <StatusTag variant="warning" label="草稿" />;
}

function buildRuleConfig(values: SkuFormValues) {
  if (values.deliveryTemplate === "IMMEDIATE_OPEN") {
    return { validityDays: values.validityDays ?? 365 };
  }
  if (values.deliveryTemplate === "BEFORE_EXAM_OPEN") {
    return {
      beforeExamDays: values.beforeExamDays ?? 10,
      closeAfterExam: true,
    };
  }
  if (values.deliveryTemplate === "OFFLINE_BOOKING") {
    return {
      bookingLimitType: values.bookingLimitType ?? "LIMITED",
      bookingLimitCount:
        values.bookingLimitType === "UNLIMITED"
          ? undefined
          : values.bookingLimitCount ?? 1,
    };
  }
  if (values.deliveryTemplate === "MATERIAL_SERVICE") {
    return {
      materialItems: (values.materialItems ?? "")
        .split(/[，,\n]/)
        .map((item) => item.trim())
        .filter(Boolean),
      manualReview: true,
      allowResubmit: true,
    };
  }
  if (values.deliveryTemplate === "MANUAL_SERVICE") {
    return {
      handlerRole: "SERVICE_STAFF",
      slaHours: values.slaHours ?? 48,
      finishCondition: "MANUAL_CONFIRM",
    };
  }
  return {};
}

function ruleText(record: ProductSkuItem) {
  const config = record.activationRuleConfig ?? {};
  if (record.deliveryTemplate === "BEFORE_EXAM_OPEN")
    return `考前${config.beforeExamDays ?? 10}天开通`;
  if (record.deliveryTemplate === "OFFLINE_BOOKING") {
    return config.bookingLimitType === "UNLIMITED"
      ? "不限次约课"
      : `可预约${config.bookingLimitCount ?? 1}次`;
  }
  if (record.deliveryTemplate === "MATERIAL_SERVICE") return "生成资料任务";
  if (record.deliveryTemplate === "MANUAL_SERVICE") return "人工处理服务";
  return "支付成功立即开通";
}

async function fetchCourseOptionsByCertificate(certificateId: number) {
  const pageSize = 100;
  const firstPage = await fetchEducationCourses({ certificateId, page: 1, pageSize });
  const items = [...firstPage.items];
  const totalPages = Math.ceil(firstPage.total / pageSize);
  for (let page = 2; page <= totalPages; page += 1) {
    const pageData = await fetchEducationCourses({ certificateId, page, pageSize });
    items.push(...pageData.items);
  }
  return items;
}

function SkuConfigModal({
  mode,
  record,
  certificates,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  record?: ProductSkuItem;
  certificates: CertificateOptionItem[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<SkuFormValues>();
  const [saving, setSaving] = useState(false);
  const [courseOptions, setCourseOptions] = useState<EducationCourseItem[]>([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const category = Form.useWatch("category", form);
  const deliveryTemplate = Form.useWatch("deliveryTemplate", form);
  const certificateIds = Form.useWatch("certificateIds", form);

  const courseSelectOptions = useMemo(
    () => courseOptions.map((item) => ({ value: item.id, label: item.courseName })),
    [courseOptions],
  );

  function handleGenerateSkuCode() {
    const values = form.getFieldsValue([
      "skuName",
      "category",
      "deliveryTemplate",
    ]);
    const nextCode = buildSkuCode({
      skuName: values.skuName,
      category: values.category,
      deliveryTemplate: values.deliveryTemplate,
    });
    if (!nextCode) {
      message.warning("请先填写SKU名称");
      return;
    }
    const currentCode = form.getFieldValue("skuCode");
    if (currentCode && currentCode !== nextCode) {
      Modal.confirm({
        title: "覆盖当前SKU编码？",
        content: `将使用 ${nextCode} 替换当前编码。`,
        okText: "覆盖",
        cancelText: "取消",
        onOk: () => form.setFieldValue("skuCode", nextCode),
      });
      return;
    }
    form.setFieldValue("skuCode", nextCode);
  }

  useEffect(() => {
    if (!record) return;
    const config = record.activationRuleConfig ?? {};
    const onlineCourseIds = (record.resourceRefs || [])
      .filter((item) => item.resourceType === "ONLINE_COURSE" && typeof item.resourceId === "number")
      .map((item) => Number(item.resourceId));
    form.setFieldsValue({
      skuName: record.skuName,
      skuCode: record.skuCode,
      category: record.category,
      certificateIds: record.certificates.map((item) => item.id),
      deliveryTemplate: record.deliveryTemplate,
      saleMode: record.saleMode,
      basePrice: record.basePrice ? Number(record.basePrice) : undefined,
      status: record.status,
      validityDays: Number(config.validityDays ?? 365),
      beforeExamDays: Number(config.beforeExamDays ?? 10),
      bookingLimitType: String(config.bookingLimitType ?? "LIMITED"),
      bookingLimitCount: Number(config.bookingLimitCount ?? 1),
      materialItems: Array.isArray(config.materialItems)
        ? config.materialItems.join("，")
        : "",
      slaHours: Number(config.slaHours ?? 48),
      courseIds: onlineCourseIds,
      resourceSummary: record.resourceRefs?.[0]?.summary as string | undefined,
      remark: record.remark,
    });
  }, [form, record]);

  useEffect(() => {
    if (category !== "ONLINE_COURSE") {
      setCourseOptions([]);
      return;
    }
    const selectedCertificateIds = Array.isArray(certificateIds) ? certificateIds : [];
    if (!selectedCertificateIds.length) {
      setCourseOptions([]);
      return;
    }
    let cancelled = false;
    setCoursesLoading(true);
    Promise.all(
      selectedCertificateIds.map((certificateId) =>
        fetchCourseOptionsByCertificate(certificateId),
      ),
    )
      .then((results) => {
        if (cancelled) return;
        const merged = new Map<number, EducationCourseItem>();
        results.forEach((result) => {
          result.forEach((item) => merged.set(item.id, item));
        });
        setCourseOptions(Array.from(merged.values()).sort((a, b) => a.courseName.localeCompare(b.courseName, "zh-CN")));
      })
      .catch(() => {
        if (!cancelled) {
          message.error("加载课程资源失败");
          setCourseOptions([]);
        }
      })
      .finally(() => {
        if (!cancelled) setCoursesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [category, certificateIds]);

  function buildResourceRefs(values: SkuFormValues) {
    if (values.category === "ONLINE_COURSE") {
      const courseMap = new Map(courseOptions.map((item) => [item.id, item.courseName]));
      return (values.courseIds || []).map((courseId) => {
        const courseName = courseMap.get(courseId) || `课程${courseId}`;
        return {
          resourceType: "ONLINE_COURSE",
          resourceId: courseId,
          resourceName: courseName,
          summary: courseName,
        };
      });
    }
    if (!values.resourceSummary) {
      return [];
    }
    const resourceType = values.category === "QUESTION_BANK" ? "QUESTION_BANK" : undefined;
    return [
      {
        resourceType,
        resourceName: values.resourceSummary,
        summary: values.resourceSummary,
      },
    ].filter((item) => item.resourceType);
  }

  async function handleSubmit() {
    const values = await form.validateFields();
    setSaving(true);
    try {
      const payload: ProductSkuPayload = {
        skuName: values.skuName.trim(),
        skuCode: values.skuCode.trim(),
        category: values.category,
        certificateIds: values.certificateIds,
        deliveryTemplate: values.deliveryTemplate,
        activationRuleType: values.deliveryTemplate,
        activationRuleConfig: buildRuleConfig(values),
        resourceRefs: buildResourceRefs(values),
        saleMode: values.saleMode,
        basePrice: values.basePrice,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      if (mode === "create") {
        await createProductSku(payload);
      } else {
        await updateProductSku(record!.id, payload);
      }
      message.success("SKU保存成功");
      onSaved();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "SKU保存失败");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      open
      width={820}
      title={mode === "create" ? "新增SKU" : "SKU服务项配置"}
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "product:sku:create" : "product:sku:update"}>
            <Button type="primary" loading={saving} onClick={handleSubmit}>
              保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          category: "CERT_SERVICE",
          deliveryTemplate: "IMMEDIATE_OPEN",
          saleMode: "BUNDLE_ONLY",
          status: "DRAFT",
          validityDays: 365,
          beforeExamDays: 10,
          bookingLimitType: "LIMITED",
          bookingLimitCount: 1,
          slaHours: 48,
        }}
      >
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            name="skuName"
            label="SKU名称"
            rules={[{ required: true, message: "请输入SKU名称" }, { max: 100 }]}
          >
            <Input placeholder="例如：考前冲刺题库" />
          </Form.Item>
          <Form.Item
            name="skuCode"
            label={
              <Space size={8}>
                <span>SKU编码</span>
                <PermissionControl permission={mode === "create" ? "product:sku:create" : "product:sku:update"}>
                  <Button
                    size="small"
                    type="link"
                    className="h-auto p-0"
                    onClick={handleGenerateSkuCode}
                  >
                    一键生成
                  </Button>
                </PermissionControl>
              </Space>
            }
            rules={[{ required: true, message: "请输入SKU编码" }, { max: 64 }]}
          >
            <Input placeholder="例如：SKUQBXFZCCJNOW" />
          </Form.Item>
          <Form.Item
            name="category"
            label="SKU品类"
            rules={[{ required: true, message: "请选择SKU品类" }]}
          >
            <Select options={SKU_CATEGORY_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="certificateIds"
            label="适用证书"
            rules={[{ required: true, message: "请选择适用证书" }]}
          >
            <Select
              mode="multiple"
              options={certificates.map((item) => ({
                value: item.id,
                label: item.certificateName,
              }))}
              placeholder="可选择多个证书"
            />
          </Form.Item>
          <Form.Item
            name="deliveryTemplate"
            label="交付模板"
            rules={[{ required: true, message: "请选择交付模板" }]}
          >
            <Select options={DELIVERY_TEMPLATE_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="saleMode"
            label="售卖方式"
            rules={[{ required: true, message: "请选择售卖方式" }]}
          >
            <Select options={SALE_MODE_OPTIONS} />
          </Form.Item>
          <Form.Item
            name="basePrice"
            label="基础价格"
            rules={[{ type: "number", min: 0, message: "基础价格不能小于0" }]}
          >
            <InputNumber
              className="w-full"
              min={0}
              precision={2}
              addonBefore="¥"
            />
          </Form.Item>
          <Form.Item
            name="status"
            label="状态"
            rules={[{ required: true, message: "请选择状态" }]}
          >
            <Select options={SKU_STATUS_OPTIONS} />
          </Form.Item>
          {deliveryTemplate === "IMMEDIATE_OPEN" ? (
            <Form.Item
              name="validityDays"
              label="有效期天数"
              rules={[{ required: true, message: "请输入有效期" }]}
            >
              <InputNumber className="w-full" min={1} />
            </Form.Item>
          ) : null}
          {deliveryTemplate === "BEFORE_EXAM_OPEN" ? (
            <Form.Item
              name="beforeExamDays"
              label="考前开通天数"
              rules={[{ required: true, message: "请输入考前开通天数" }]}
            >
              <InputNumber className="w-full" min={0} />
            </Form.Item>
          ) : null}
          {deliveryTemplate === "OFFLINE_BOOKING" ? (
            <>
              <Form.Item name="bookingLimitType" label="约课限制">
                <Select
                  options={[
                    { value: "LIMITED", label: "限制次数" },
                    { value: "UNLIMITED", label: "不限次" },
                  ]}
                />
              </Form.Item>
              <Form.Item name="bookingLimitCount" label="可预约次数">
                <InputNumber className="w-full" min={1} />
              </Form.Item>
            </>
          ) : null}
          {deliveryTemplate === "MATERIAL_SERVICE" ? (
            <Form.Item
              className="md:col-span-2"
              name="materialItems"
              label="资料项"
              rules={[{ required: true, message: "请输入资料项" }]}
            >
              <Input placeholder="身份证，学历证明，工作证明" />
            </Form.Item>
          ) : null}
          {deliveryTemplate === "MANUAL_SERVICE" ? (
            <Form.Item name="slaHours" label="SLA小时">
              <InputNumber className="w-full" min={1} />
            </Form.Item>
          ) : null}
          {category === "ONLINE_COURSE" ? (
            <Form.Item
              className="md:col-span-2"
              name="courseIds"
              label="绑定课程资源"
              rules={[{ required: true, message: "请选择课程资源" }]}
            >
              <Select
                mode="multiple"
                showSearch
                loading={coursesLoading}
                options={courseSelectOptions}
                placeholder="请选择线上课程资源"
              />
            </Form.Item>
          ) : (
            <Form.Item
              className="md:col-span-2"
              name="resourceSummary"
              label="绑定资源摘要"
            >
              <Input placeholder="例如：消操冲刺题库2026版 / 重庆校区" />
            </Form.Item>
          )}
          <Form.Item className="md:col-span-2" name="remark" label="备注">
            <Input.TextArea rows={3} maxLength={500} />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}

function ProductSkuPage() {
  const [filterForm] = Form.useForm<FilterValues>();
  const [filters, setFilters] = useState<FilterValues>({});
  const [records, setRecords] = useState<ProductSkuItem[]>([]);
  const [stats, setStats] = useState(defaultStats);
  const [certificates, setCertificates] = useState<CertificateOptionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [modal, setModal] = useState<ModalState>({ type: "none" });

  async function loadData(
    nextPage = page,
    nextPageSize = pageSize,
    nextFilters = filters
  ) {
    setLoading(true);
    try {
      const [list, stat] = await Promise.all([
        fetchProductSkus({
          ...nextFilters,
          page: nextPage,
          pageSize: nextPageSize,
        }),
        fetchProductSkuStats(),
      ]);
      setRecords(list.items);
      setTotal(list.total);
      setStats(stat);
      setPage(list.page);
      setPageSize(list.pageSize);
    } catch (error) {
      message.error(
        error instanceof Error ? error.message : "加载SKU服务项失败"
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

  const categoryItems = useMemo(
    () => [
      { label: "全部SKU", value: undefined, count: stats.total },
      ...SKU_CATEGORY_OPTIONS.map((item) => ({
        label: item.label,
        value: item.value,
        count: stats.categoryCounts[item.value] ?? 0,
      })),
    ],
    [stats]
  );

  const columns: TableColumnsType<ProductSkuItem> = [
    {
      title: "SKU服务项",
      dataIndex: "skuName",
      width: 210,
      fixed: "left",
      render: (_, record) => (
        <div>
          <div className="font-semibold text-slate-900">{record.skuName}</div>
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
        <Tag color="blue">
          {SKU_CATEGORY_LABELS[value as keyof typeof SKU_CATEGORY_LABELS] ??
            value}
        </Tag>
      ),
    },
    {
      title: "适用证书",
      dataIndex: "certificates",
      width: 190,
      render: (items: ProductSkuItem["certificates"]) => (
        <Space size={[4, 4]} wrap>
          {items.slice(0, 2).map((item) => (
            <Tag key={item.id}>{item.certificateName}</Tag>
          ))}
          {items.length > 2 ? <Tag>+{items.length - 2}</Tag> : null}
        </Space>
      ),
    },
    {
      title: "资源/属性",
      dataIndex: "resourceRefs",
      render: (items: ProductSkuItem["resourceRefs"]) =>
        items?.length ? (
          <Space size={[4, 4]} wrap>
            {items.slice(0, 3).map((item, index) => (
              <Tag key={index}>
                {String(item.summary || item.resourceName || "-")}
              </Tag>
            ))}
          </Space>
        ) : (
          "-"
        ),
    },
    {
      title: "交付规则",
      width: 170,
      render: (_, record) => (
        <div className="text-xs leading-6">
          <div>
            {DELIVERY_TEMPLATE_LABELS[
              record.deliveryTemplate as keyof typeof DELIVERY_TEMPLATE_LABELS
            ] ?? record.deliveryTemplate}
          </div>
          <div className="text-slate-500">{ruleText(record)}</div>
        </div>
      ),
    },
    {
      title: "售卖",
      dataIndex: "saleMode",
      width: 110,
      render: (value: string) => (
        <Tag>
          {SALE_MODE_LABELS[value as keyof typeof SALE_MODE_LABELS] ?? value}
        </Tag>
      ),
    },
    { title: "状态", dataIndex: "status", width: 90, render: statusTag },
    {
      title: "更新时间",
      dataIndex: "updatedAt",
      width: 160,
      render: formatDateTime,
    },
    {
      title: "操作",
      width: 150,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="product:sku:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setModal({ type: "edit", record })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="product:sku:disable">
            <Button
              size="small"
              color={record.status === "ACTIVE" ? "danger" : "default"}
              variant="filled"
              onClick={async () => {
                await updateProductSkuStatus(
                  record.id,
                  record.status === "ACTIVE" ? "DISABLED" : "ACTIVE"
                );
                message.success("状态已更新");
                loadData();
              }}
            >
              {record.status === "ACTIVE" ? "停用" : "启用"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        title="SKU服务项"
        actions={
          <PermissionControl permission="product:sku:create">
            <Button type="primary" onClick={() => setModal({ type: "create" })}>
              新增SKU
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ["SKU总数", stats.total],
          ["证书服务", stats.certService],
          ["课程/题库资源", stats.courseAndQuestionBank],
          ["可单独售卖", stats.singleSale],
        ].map(([label, value]) => (
          <Card key={label} size="small">
            <div className="text-2xl font-semibold text-slate-900">{value}</div>
            <div className="mt-1 text-sm text-slate-500">{label}</div>
          </Card>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
        <Card size="small" className="h-fit">
          <div className="space-y-1">
            {categoryItems.map((item) => (
              <button
                key={item.value ?? "all"}
                className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm ${
                  (filters.category ?? undefined) === item.value
                    ? "bg-blue-50 text-blue-600"
                    : "hover:bg-slate-50"
                }`}
                onClick={() =>
                  setFilters((prev) => ({ ...prev, category: item.value }))
                }
              >
                <span>{item.label}</span>
                <span className="rounded-full bg-slate-100 px-2 text-xs text-slate-500">
                  {item.count}
                </span>
              </button>
            ))}
          </div>
        </Card>

        <div className="min-w-0">
          <Card className="mb-4" size="small">
            <Form
              form={filterForm}
              layout="vertical"
              onFinish={(values) => {
                setPage(1);
                setFilters((prev) => ({ ...prev, ...values }));
              }}
            >
              <div className="grid grid-cols-1 gap-x-3 md:grid-cols-3 xl:grid-cols-5">
                <Form.Item name="keyword" label="关键词">
                  <Input allowClear placeholder="SKU名称/编码" />
                </Form.Item>
                <Form.Item name="certificateId" label="适用证书">
                  <Select
                    allowClear
                    options={certificates.map((item) => ({
                      value: item.id,
                      label: item.certificateName,
                    }))}
                  />
                </Form.Item>
                <Form.Item name="deliveryTemplate" label="交付模板">
                  <Select allowClear options={DELIVERY_TEMPLATE_OPTIONS} />
                </Form.Item>
                <Form.Item name="saleMode" label="售卖方式">
                  <Select allowClear options={SALE_MODE_OPTIONS} />
                </Form.Item>
                <Form.Item name="status" label="状态">
                  <Select allowClear options={SKU_STATUS_OPTIONS} />
                </Form.Item>
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  onClick={() => {
                    filterForm.resetFields();
                    setFilters((prev) => ({ category: prev.category }));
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
              scroll={{ x: 1400 }}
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
        </div>
      </div>

      {modal.type !== "none" ? (
        <SkuConfigModal
          mode={modal.type}
          record={modal.type === "edit" ? modal.record : undefined}
          certificates={certificates}
          onClose={() => setModal({ type: "none" })}
          onSaved={() => {
            setModal({ type: "none" });
            loadData();
          }}
        />
      ) : null}
    </div>
  );
}

export default ProductSkuPage;
