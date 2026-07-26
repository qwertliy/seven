export const SKU_CATEGORY_LABELS = {
  CERT_SERVICE: "证书服务",
  ONLINE_COURSE: "线上课程",
  QUESTION_BANK: "题库权限",
  OFFLINE_PRACTICE: "线下实操",
  MOCK_EXAM: "模拟考试",
  ENTERPRISE_CUSTOM: "企业定制",
} as const;

export const DELIVERY_TEMPLATE_LABELS = {
  IMMEDIATE_OPEN: "支付后立即开通",
  BEFORE_EXAM_OPEN: "考前定时开通",
  OFFLINE_BOOKING: "线下约课",
  MATERIAL_SERVICE: "资料服务",
  MANUAL_SERVICE: "人工服务",
} as const;

export const DELIVERY_TRIGGER_RULE_LABELS = {
  PAY_SUCCESS: "支付成功后触发",
  IMMEDIATE_OPEN: "支付成功立即开通",
  BEFORE_EXAM_OPEN: "按考试日期倒推开通",
  OFFLINE_BOOKING: "支付成功生成约课权益",
  MATERIAL_SERVICE: "支付成功生成资料任务",
  MANUAL_SERVICE: "支付成功生成人工服务任务",
} as const;

export const SALE_MODE_LABELS = {
  SINGLE_AND_BUNDLE: "可单独售卖",
  BUNDLE_ONLY: "仅组合售卖",
} as const;

export const SKU_STATUS_LABELS = {
  DRAFT: "草稿",
  ACTIVE: "启用",
  DISABLED: "停用",
} as const;

export const PRODUCT_TYPE_LABELS = {
  STANDARD_CLASS: "标准班型",
  SINGLE_SERVICE: "单项服务",
  ENTERPRISE_CLASS: "企业专班",
  BUNDLE: "组合产品",
} as const;

export const SALES_CHANNEL_LABELS = {
  TO_C: "ToC",
  TO_B: "ToB",
  P_ENTERPRISE: "P端企业",
} as const;

export const PRODUCT_STATUS_LABELS = {
  DRAFT: "草稿",
  ON_SHELF: "已上架",
  OFF_SHELF: "已下架",
} as const;

export const SKU_ITEM_TYPE_LABELS = {
  STANDARD: "标准权益",
  GIFT: "赠送权益",
} as const;

export const FEE_COMPONENT_TYPE_LABELS = {
  COURSE_FEE: "培训费",
  APPRAISAL_FEE: "鉴定费",
  MATERIAL_FEE: "资料费",
  SERVICE_FEE: "服务费",
  OTHER: "其他费用",
} as const;

export const FEE_PRICING_MODE_LABELS = {
  FIXED: "固定金额",
  MANUAL: "成交可改",
  INCLUDED: "已包含",
} as const;

export const FEE_PAYABLE_TYPE_LABELS = {
  NONE: "不生成应付",
  APPRAISAL_FEE: "鉴定费应付",
  SUPPLIER_EXPENSE: "供应商支出",
} as const;

export const FEE_STATUS_LABELS = {
  ACTIVE: "启用",
  DISABLED: "停用",
} as const;

function toOptions<T extends Record<string, string>>(labels: T) {
  return Object.entries(labels).map(([value, label]) => ({ value, label }));
}

export const SKU_CATEGORY_OPTIONS = toOptions(SKU_CATEGORY_LABELS);
export const DELIVERY_TEMPLATE_OPTIONS = toOptions(DELIVERY_TEMPLATE_LABELS);
export const DELIVERY_TRIGGER_RULE_OPTIONS = toOptions(DELIVERY_TRIGGER_RULE_LABELS);
export const SALE_MODE_OPTIONS = toOptions(SALE_MODE_LABELS);
export const SKU_STATUS_OPTIONS = toOptions(SKU_STATUS_LABELS);
export const PRODUCT_TYPE_OPTIONS = toOptions(PRODUCT_TYPE_LABELS);
export const SALES_CHANNEL_OPTIONS = toOptions(SALES_CHANNEL_LABELS);
export const PRODUCT_STATUS_OPTIONS = toOptions(PRODUCT_STATUS_LABELS);
export const SKU_ITEM_TYPE_OPTIONS = toOptions(SKU_ITEM_TYPE_LABELS);
export const QUESTION_SCOPE_TYPE_LABELS = {
  NORMAL: "普通题",
  SPRINT: "冲刺题",
  BOTH: "普通题+冲刺题",
} as const;
export const QUESTION_SCOPE_TYPE_OPTIONS = toOptions(QUESTION_SCOPE_TYPE_LABELS);
export const FEE_COMPONENT_TYPE_OPTIONS = toOptions(FEE_COMPONENT_TYPE_LABELS);
export const FEE_PRICING_MODE_OPTIONS = toOptions(FEE_PRICING_MODE_LABELS);
export const FEE_PAYABLE_TYPE_OPTIONS = toOptions(FEE_PAYABLE_TYPE_LABELS);
export const FEE_STATUS_OPTIONS = toOptions(FEE_STATUS_LABELS);
