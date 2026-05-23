import { useEffect, useMemo, useRef, useState } from "react";
import { Form, Input, InputNumber, Modal } from "antd";
import CertificateSelect from "@/components/CertificateSelect";
import CityCascader from "@/components/CityCascader";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import { formatRegion, normalizeRegionCodes } from "@/utils/region";
import type {
  CConfirmDealPayload,
  CCustomerFormPayload,
  CCustomerItem,
  CDealProductOption,
  CLeadFormPayload,
  CLeadItem,
  FieldOptionGroups,
  OptionItem,
} from "@/api/crm";
import { fetchCContractTemplateOptions, fetchCDealProductOptions } from "@/api/crm";
import Select from "@/components/Select";

export const actionTypeLabelMap: Record<string, string> = {
  assign: "分配",
  claim: "领取",
  release: "退回公海",
  legacy: "历史操作",
};

export const fixedEnumLabels: Record<string, Record<string, string>> = {
  CUSTOMER_STATUS: {
    ACTIVE: "活跃",
    DEAL: "已成交",
    LOST: "已流失",
    DISABLED: "停用",
  },
  C_ORDER_STATUS: {
    PENDING_PAY: "待支付",
    PAID: "已支付",
    REFUNDED: "已退款",
    PARTIAL_REFUNDED: "部分退款",
    CANCELLED: "已取消",
    CANCELED: "已取消",
  },
  C_PAYMENT_STATUS: {
    UNPAID: "未支付",
    PARTIAL: "部分支付",
    PAID: "已支付",
    REFUNDED: "已退款",
  },
  C_PAYMENT_ORDER_STATUS: {
    INIT: "待生成",
    QR_CREATED: "待支付",
    WAIT_PAY: "待支付",
    PAID: "已支付",
    CLOSED: "已关闭",
    EXPIRED: "已过期",
    REFUNDING: "退款中",
    REFUNDED: "已退款",
  },
  ORDER_EFFECT_REASON: {
    REFUND_STUDENT: "订单失效",
  },
  REFUND_METHOD: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
  },
  REFUND_SOURCE_TYPE: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
  REFUND_APPROVAL_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVED: "审批通过",
    APPROVAL_REJECTED: "审批驳回",
    CANCELLED: "已取消",
  },
  REFUND_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVAL_REJECTED: "审批驳回",
    PENDING_REFUND: "待退费",
    REFUNDING: "退费中",
    FINANCE_PENDING: "财务待处理",
    REFUND_SUCCESS: "退费成功",
    REFUND_FAILED: "退费失败",
    CANCELLED: "已取消",
  },
  REBATE_PAYMENT_STATUS: {
    PENDING_PAYMENT: "待付款",
    PAYING: "付款中",
    PAID: "已付款",
    PAY_FAILED: "付款失败",
    CANCELLED: "已取消",
  },
  APPRAISAL_PAYMENT_STATUS: {
    PENDING_PAYMENT: "待付款",
    PAYING: "付款中",
    PAID: "已付款",
    PAY_FAILED: "付款失败",
    CANCELLED: "已取消",
  },
  FUND_DIRECTION: {
    INCOME: "收入",
    EXPENSE: "支出",
  },
  FUND_BIZ_TYPE: {
    C_ORDER_PAYMENT: "C端订单收款",
    B_CONTRACT_PAYMENT: "B端合同收款",
    MANUAL_INCOME: "人工收款",
    BANK_IMPORT: "银行流水导入",
    C_ORDER_REFUND: "C端订单退费",
    REBATE_PAYMENT: "返费支出",
    APPRAISAL_FEE_PAYMENT: "鉴定费支出",
    MANUAL_EXPENSE: "人工付款",
  },
  FUND_MATCH_STATUS: {
    UNMATCHED: "未匹配",
    PARTIAL_MATCHED: "部分匹配",
    MATCHED: "已匹配",
    ABNORMAL: "异常",
  },
  FUND_CONFIRM_STATUS: {
    PENDING: "待确认",
    CONFIRMED: "已确认",
    VOIDED: "已作废",
  },
  RECEIVABLE_TYPE: {
    B_CONTRACT: "B端合同应收",
    C_ORDER: "C端订单应收",
    APPRAISAL_ADVANCE: "鉴定费预收",
    OTHER: "其他应收",
  },
  RECEIVABLE_STATUS: {
    PENDING: "待收",
    PARTIAL_RECEIVED: "部分收款",
    OVERDUE: "已逾期",
    SETTLED: "已结清",
    CLOSED: "已关闭",
  },
  PAY_METHOD: {
    CHINAUMS_BILLS_QR: "银联商务二维码",
    wechat: "微信",
    alipay: "支付宝",
    bank: "银行转账",
    cash: "现金",
    other: "其他",
  },
  C_CONTRACT_STATUS: {
    DRAFT: "草稿",
    PENDING_REVIEW: "待审批",
    APPROVED: "已通过",
    ACTIVE: "已生效",
    REJECTED: "已驳回",
    VOID: "已作废",
  },
  C_SIGN_STATUS: { UNSIGNED: "待签署", PENDING_SIGN: "签署中", SIGNED: "已签署" },
  FOLLOW_WAY: {
    phone: "电话跟进",
    wechat: "微信跟进",
    visit: "到访跟进",
    online: "线上沟通",
    other: "其他",
    legacy_visit: "历史拜访",
    legacy_call: "历史通话",
    legacy_latest: "历史跟进",
  },
};

const studentRegionTypeOptions = [
  { label: "主城", value: "MAIN_CITY" },
  { label: "区县", value: "DISTRICT_COUNTY" },
  { label: "省外", value: "OUT_OF_PROVINCE" },
];

const employmentOptions = [
  { label: "在职", value: true },
  { label: "未在职", value: false },
];

export function optionItems(groups: FieldOptionGroups, code: string) {
  return (groups[code] ?? [])
    .filter((item) => item.status !== "DISABLED")
    .map((item) => ({ label: item.label, value: item.value }));
}

export function optionMeta(groups: FieldOptionGroups, code: string, value?: string | number | null) {
  if (value === undefined || value === null || value === "") return undefined;
  return groups[code]?.find((item) => String(item.value) === String(value));
}

export function dictionaryTagColor(color?: string) {
  if (!color) return undefined;
  if (color.startsWith("#") || color.startsWith("rgb")) return color;
  return color;
}

export function userOptions(users: OptionItem[]) {
  return users.map((item) => ({ label: item.name, value: item.id }));
}

export function textOrDash(value?: string | number | null) {
  return value || value === 0 ? value : "-";
}

export function regionOrDash(value?: unknown) {
  return formatRegion(value);
}

export function dateTimeOrDash(value?: string | null) {
  return formatDateTime(value);
}

export function enumLabel(
  groups: FieldOptionGroups,
  code: string,
  value?: string | number | null
) {
  if (value === undefined || value === null || value === "") {
    return "-";
  }
  const normalizedValue = String(value);
  return (
    fixedEnumLabels[code]?.[normalizedValue] ??
    groups[code]?.find((item) => String(item.value) === normalizedValue)
      ?.label ??
    normalizedValue
  );
}

export function followWayOptions() {
  return [
    { label: "电话跟进", value: "phone" },
    { label: "微信跟进", value: "wechat" },
    { label: "到访跟进", value: "visit" },
    { label: "线上沟通", value: "online" },
    { label: "其他", value: "other" },
  ];
}

export function cOrderStatusOptions() {
  return ["PENDING_PAY", "PAID", "REFUNDED", "PARTIAL_REFUNDED", "CANCELLED"].map((value) => ({
    label: fixedEnumLabels.C_ORDER_STATUS[value],
    value,
  }));
}

export function cPaymentStatusOptions() {
  return Object.entries(fixedEnumLabels.C_PAYMENT_STATUS).map(
    ([value, label]) => ({ label, value })
  );
}

export function cContractStatusOptions() {
  return Object.entries(fixedEnumLabels.C_CONTRACT_STATUS).map(
    ([value, label]) => ({ label, value })
  );
}

export function cSignStatusOptions() {
  return Object.entries(fixedEnumLabels.C_SIGN_STATUS).map(
    ([value, label]) => ({ label, value })
  );
}

export function payMethodOptions() {
  return Object.entries(fixedEnumLabels.PAY_METHOD).map(([value, label]) => ({
    label,
    value,
  }));
}

export const phoneRules = [
  { pattern: /^1\d{10}$/, message: "请输入 11 位手机号" },
];

export function clueLevelTone(value?: string | number | null) {
  const normalizedValue = String(value ?? "").toUpperCase();
  if (["A", "HIGH", "高意向"].includes(normalizedValue)) {
    return "danger";
  }
  if (["B", "MEDIUM", "中意向"].includes(normalizedValue)) {
    return "warning";
  }
  if (["C", "LOW", "低意向"].includes(normalizedValue)) {
    return "info";
  }
  if (["D", "INVALID", "无效"].includes(normalizedValue)) {
    return "muted";
  }
  return "default";
}

export function ClueLevelBadge({
  value,
  label,
}: {
  value?: string | number | null;
  label: string;
}) {
  return (
    <span
      className={`crm-clue-level-badge ${clueLevelTone(value)}`}
      title={label}
    >
      {label === "-" ? "未" : label.slice(0, 1)}
    </span>
  );
}

type LeadFormModalProps = {
  open: boolean;
  loading?: boolean;
  initialValues?: CLeadItem | null;
  defaultChannel?: string;
  users: OptionItem[];
  currentUser?: OptionItem | null;
  ownerScopeType?: string;
  fieldOptions: FieldOptionGroups;
  onCancel: () => void;
  onSubmit: (payload: CLeadFormPayload) => Promise<void>;
};

export function LeadFormModal({
  open,
  loading = false,
  initialValues,
  defaultChannel,
  users,
  currentUser,
  ownerScopeType,
  fieldOptions,
  onCancel,
  onSubmit,
}: LeadFormModalProps) {
  const [form] = Form.useForm<CLeadFormPayload>();
  const submit = async () => onSubmit(await form.validateFields());

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      leadName: initialValues?.leadName ?? "",
      phone: initialValues?.phone,
      sex: initialValues?.sex,
      age: initialValues?.age,
      education: initialValues?.education,
      wechat: initialValues?.wechat,
      city: normalizeRegionCodes(initialValues?.city),
      address: initialValues?.address,
      sourceCode: initialValues?.sourceCode,
      channel: initialValues?.channel ?? defaultChannel,
      channelDetail: initialValues?.channelDetail,
      stage: initialValues?.stage,
      ownerId: initialValues?.ownerId,
      clueLevel: initialValues?.clueLevel,
      mediaSource: initialValues?.mediaSource,
      certificateId: initialValues?.certificateId,
      profession: initialValues?.profession,
      remark: initialValues?.remark,
    });
  }, [defaultChannel, fieldOptions, form, initialValues, open]);
  const showOwnerSelect = ownerScopeType !== "SELF";

  return (
    <Modal
      destroyOnHidden
      open={open}
      width={760}
      title={initialValues ? "编辑线索" : "新增线索"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            label="客户姓名"
            name="leadName"
            rules={[
              { required: true, message: "请输入客户姓名" },
              { max: 64, message: "客户姓名不能超过 64 个字符" },
            ]}
          >
            <Input placeholder="请输入客户姓名" />
          </Form.Item>
          <Form.Item label="手机号" name="phone" rules={phoneRules}>
            <Input placeholder="请输入手机号" />
          </Form.Item>
          <Form.Item label="性别" name="sex">
            <Select
              allowClear
              options={optionItems(fieldOptions, "SEX")}
              placeholder="请选择性别"
              searchMode="off"
            />
          </Form.Item>
          <Form.Item label="年龄" name="age">
            <InputNumber min={0} placeholder="请输入年龄" className="w-full" />
          </Form.Item>
          <Form.Item label="学历" name="education">
            <Select
              allowClear
              options={optionItems(fieldOptions, "EDUCATION")}
              placeholder="请选择学历"
            />
          </Form.Item>
          <Form.Item
            label="微信"
            name="wechat"
            rules={[{ max: 100, message: "微信号不能超过 100 个字符" }]}
          >
            <Input placeholder="请输入微信号" />
          </Form.Item>
          <Form.Item label="来源" name="sourceCode">
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_SOURCE")}
              placeholder="请选择来源"
            />
          </Form.Item>
          <Form.Item
            label="渠道"
            name="channel"
            rules={[{ required: true, message: "请选择渠道" }]}
          >
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_CHANNEL")}
              placeholder="请选择渠道"
            />
          </Form.Item>
          <Form.Item label="渠道详情" name="channelDetail">
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_CHANNEL_DETAIL")}
              placeholder="请选择渠道详情"
            />
          </Form.Item>
          <Form.Item label="阶段" name="stage">
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_STAGE")}
              placeholder="请选择阶段"
            />
          </Form.Item>
          <Form.Item label="线索等级" name="clueLevel">
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_LEVEL")}
              placeholder="请选择线索等级"
            />
          </Form.Item>
          {showOwnerSelect ? (
            <Form.Item label="负责人" name="ownerId">
              <Select
                allowClear
                options={userOptions(users)}
                placeholder="不选则进入公海池"
              />
            </Form.Item>
          ) : (
            <Form.Item label="负责人">
              <Input value={currentUser?.name ?? "本人"} disabled />
            </Form.Item>
          )}
          <Form.Item label="意向证书" name="certificateId">
            <CertificateSelect />
          </Form.Item>
          <Form.Item label="城市" name="city">
            <CityCascader />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="地址"
            name="address"
            rules={[{ max: 500, message: "地址不能超过 500 个字符" }]}
          >
            <Input placeholder="请输入地址" />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="备注"
            name="remark"
            rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}
          >
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}

type CustomerFormModalProps = {
  open: boolean;
  loading?: boolean;
  initialValues?: CCustomerItem | null;
  users: OptionItem[];
  currentUser?: OptionItem | null;
  ownerScopeType?: string;
  fieldOptions: FieldOptionGroups;
  onCancel: () => void;
  onSubmit: (payload: CCustomerFormPayload) => Promise<void>;
};

export function CustomerFormModal({
  open,
  loading = false,
  initialValues,
  users,
  currentUser,
  ownerScopeType,
  fieldOptions,
  onCancel,
  onSubmit,
}: CustomerFormModalProps) {
  const [form] = Form.useForm<CCustomerFormPayload>();
  const submit = async () => onSubmit(await form.validateFields());

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      customerName: initialValues?.customerName ?? "",
      phone: initialValues?.phone,
      customerType: initialValues?.customerType,
      ownerId: initialValues?.ownerId,
      sex: initialValues?.sex,
      age: initialValues?.age,
      wechat: initialValues?.wechat,
      city: normalizeRegionCodes(initialValues?.city),
      address: initialValues?.address,
      email: initialValues?.email,
      companyName: initialValues?.companyName,
      education: initialValues?.education,
      lifecycleStage: initialValues?.lifecycleStage,
      sourceCode: initialValues?.sourceCode,
      status: initialValues?.status ?? "ACTIVE",
      remark: initialValues?.remark,
    });
  }, [fieldOptions, form, initialValues, open]);
  const showOwnerSelect = ownerScopeType !== "SELF";

  return (
    <Modal
      destroyOnHidden
      open={open}
      width={760}
      title={initialValues ? "编辑客户" : "新增客户"}
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            label="客户姓名"
            name="customerName"
            rules={[
              { required: true, message: "请输入客户姓名" },
              { max: 64, message: "客户姓名不能超过 64 个字符" },
            ]}
          >
            <Input placeholder="请输入客户姓名" />
          </Form.Item>
          <Form.Item label="手机号" name="phone" rules={phoneRules}>
            <Input placeholder="手机号用于客户去重" />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "活跃", value: "ACTIVE" },
                { label: "已成交", value: "DEAL" },
                { label: "已流失", value: "LOST" },
              ]}
            />
          </Form.Item>
          {showOwnerSelect ? (
            <Form.Item label="负责人" name="ownerId">
              <Select
                allowClear
                options={userOptions(users)}
                placeholder="请选择负责人"
              />
            </Form.Item>
          ) : (
            <Form.Item label="负责人">
              <Input value={currentUser?.name ?? "本人"} disabled />
            </Form.Item>
          )}
          <Form.Item label="性别" name="sex">
            <Select
              allowClear
              options={optionItems(fieldOptions, "SEX")}
              placeholder="请选择性别"
              searchMode="off"
            />
          </Form.Item>
          <Form.Item label="学历" name="education">
            <Select
              allowClear
              options={optionItems(fieldOptions, "EDUCATION")}
              placeholder="请选择学历"
            />
          </Form.Item>
          <Form.Item
            label="微信"
            name="wechat"
            rules={[{ max: 100, message: "微信号不能超过 100 个字符" }]}
          >
            <Input placeholder="请输入微信号" />
          </Form.Item>
          <Form.Item label="城市" name="city">
            <CityCascader />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="备注"
            name="remark"
            rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}
          >
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}

type ConfirmDealModalProps = {
  open: boolean;
  loading?: boolean;
  sourceType: "lead" | "customer";
  sourceId: number;
  initialValues?: Partial<CConfirmDealPayload>;
  fieldOptions: FieldOptionGroups;
  onCancel: () => void;
  onSubmit: (payload: CConfirmDealPayload) => Promise<void>;
};

export function ConfirmDealModal({
  open,
  loading = false,
  sourceType,
  sourceId,
  initialValues,
  fieldOptions,
  onCancel,
  onSubmit,
}: ConfirmDealModalProps) {
  const [form] = Form.useForm<CConfirmDealPayload>();
  const [productOptions, setProductOptions] = useState<CDealProductOption[]>([]);
  const [templateOptions, setTemplateOptions] = useState<Array<{ id: number; name: string; isDefault?: boolean }>>([]);
  const initializedKeyRef = useRef<string | null>(null);
  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({ ...values, sourceType, sourceId });
  };

  const selectedProductId = Form.useWatch("productId", form);
  const selectedProduct = useMemo(
    () => productOptions.find((item) => item.id === selectedProductId),
    [productOptions, selectedProductId],
  );

  useEffect(() => {
    if (!open) return;
    const key = `${sourceType}:${sourceId}`;
    if (initializedKeyRef.current === key) return;
    initializedKeyRef.current = key;
    form.setFieldsValue({
      sourceType,
      sourceId,
      customerName: initialValues?.customerName || "",
      phone: initialValues?.phone || "",
      idCardNo: initialValues?.idCardNo,
      sex: initialValues?.sex,
      studentRegionType: initialValues?.studentRegionType,
      isEmployed: initialValues?.isEmployed,
      wechat: initialValues?.wechat,
      education: initialValues?.education,
      city: normalizeRegionCodes(initialValues?.city),
      address: initialValues?.address,
      productId: initialValues?.productId,
      contractTemplateId: initialValues?.contractTemplateId,
      amount: initialValues?.amount,
      specialTerms: initialValues?.specialTerms,
      remark: initialValues?.remark,
    });
    fetchCDealProductOptions().then(setProductOptions).catch(() => setProductOptions([]));
    fetchCContractTemplateOptions()
      .then((options) => {
        setTemplateOptions(options);
        const defaultTemplate = options.find((item) => item.isDefault) || options[0];
        if (defaultTemplate && !initialValues?.contractTemplateId) {
          form.setFieldValue("contractTemplateId", defaultTemplate.id);
        }
      })
      .catch(() => setTemplateOptions([]));
  }, [form, open, sourceId, sourceType]);

  useEffect(() => {
    if (!open) {
      initializedKeyRef.current = null;
    }
  }, [open]);

  return (
    <Modal
      destroyOnHidden
      open={open}
      width={780}
      title="确认成交"
      confirmLoading={loading}
      onCancel={onCancel}
      onOk={submit}
    >
      <Form form={form} layout="vertical" onKeyDown={submitOnEnter(submit)}>
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <Form.Item
            label="真实姓名"
            name="customerName"
            rules={[
              { required: true, message: "请输入真实姓名" },
              { max: 64, message: "姓名不能超过 64 个字符" },
            ]}
          >
            <Input placeholder="请输入真实姓名" />
          </Form.Item>
          <Form.Item
            label="手机号"
            name="phone"
            rules={[{ required: true, message: "请输入手机号" }, ...phoneRules]}
          >
            <Input placeholder="请输入手机号" />
          </Form.Item>
          <Form.Item
            label="身份证号"
            name="idCardNo"
            rules={[
              { required: true, message: "请输入身份证号" },
              {
                pattern: /(^\d{15}$)|(^\d{17}[\dXx]$)/,
                message: "请输入正确的身份证号",
              },
            ]}
          >
            <Input maxLength={18} placeholder="请输入身份证号" />
          </Form.Item>
          <Form.Item label="性别" name="sex" rules={[{ required: true, message: "请选择性别" }]}>
            <Select
              searchMode="off"
              placeholder="请选择性别"
              options={optionItems(fieldOptions, "SEX")}
            />
          </Form.Item>
          <Form.Item
            label="所在地区"
            name="studentRegionType"
            rules={[{ required: true, message: "请选择所在地区" }]}
          >
            <Select
              searchMode="off"
              placeholder="请选择所在地区"
              options={studentRegionTypeOptions}
            />
          </Form.Item>
          <Form.Item
            label="是否在职"
            name="isEmployed"
            rules={[{ required: true, message: "请选择是否在职" }]}
          >
            <Select
              searchMode="off"
              placeholder="请选择是否在职"
              options={employmentOptions}
            />
          </Form.Item>
          <Form.Item
            label="微信"
            name="wechat"
            rules={[{ max: 100, message: "微信号不能超过 100 个字符" }]}
          >
            <Input placeholder="请输入微信号" />
          </Form.Item>
          <Form.Item label="学历" name="education">
            <Select
              allowClear
              options={optionItems(fieldOptions, "EDUCATION")}
              placeholder="请选择学历"
            />
          </Form.Item>
          <Form.Item label="城市" name="city">
            <CityCascader />
          </Form.Item>
          <Form.Item
            label="地址"
            name="address"
            rules={[{ max: 500, message: "地址不能超过 500 个字符" }]}
          >
            <Input placeholder="请输入地址" />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="产品套餐"
            name="productId"
            rules={[{ required: true, message: "请选择产品套餐" }]}
          >
            <Select
              searchMode="remote"
              placeholder="请选择已上架产品套餐"
              filterOption={false}
              onSearch={(keyword) => {
                fetchCDealProductOptions({ keyword })
                  .then(setProductOptions)
                  .catch(() => setProductOptions([]));
              }}
              onChange={(productId) => {
                const product = productOptions.find((item) => item.id === productId);
                if (!product?.isAgreementPrice && product?.salePrice) {
                  form.setFieldValue("amount", product.salePrice);
                }
              }}
              options={productOptions.map((item) => ({
                value: item.id,
                label: `${item.productName}（${item.productCode}）`,
              }))}
            />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="合同模板"
            name="contractTemplateId"
            rules={[{ required: true, message: "请选择合同模板" }]}
          >
            <Select
              showSearch
              placeholder="请选择本次成交使用的合同模板"
              options={templateOptions.map((item) => ({
                value: item.id,
                label: item.name,
              }))}
            />
          </Form.Item>
          {selectedProduct ? (
            <div className="md:col-span-2 mb-3 rounded-[8px] border border-blue-100 bg-blue-50/70 px-3 py-3 text-xs text-slate-600">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">{selectedProduct.productName}</span>
                <span className="font-semibold text-blue-700">{selectedProduct.productCode}</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1">
                <span>证书：{selectedProduct.certificateName || "-"}</span>
                <span>
                  套餐价格：
                  {selectedProduct.isAgreementPrice
                    ? "协议价"
                    : `¥${selectedProduct.salePrice ?? 0}`}
                </span>
                <span>状态：已上架</span>
              </div>
            </div>
          ) : null}
          <Form.Item
            label="成交金额"
            name="amount"
            rules={[{ required: true, message: "请输入成交金额" }]}
          >
            <InputNumber
              min={0.01}
              precision={2}
              className="w-full"
              placeholder="请输入成交金额"
            />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="特殊条款"
            name="specialTerms"
            rules={[{ max: 2000, message: "特殊条款不能超过 2000 个字符" }]}
          >
            <Input.TextArea
              rows={3}
              placeholder="有特殊条款或价格变更时，将进入审批"
            />
          </Form.Item>
          <Form.Item
            className="md:col-span-2"
            label="备注"
            name="remark"
            rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}
          >
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </div>
      </Form>
    </Modal>
  );
}
