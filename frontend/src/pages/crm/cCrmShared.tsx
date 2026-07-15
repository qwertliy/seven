import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Alert,
  Button,
  Checkbox,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Radio,
  Spin,
  Steps,
  Tag,
  message,
} from "antd";
import CertificateSelect from "@/components/CertificateSelect";
import CityCascader from "@/components/CityCascader";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import { formatRegion, normalizeRegionCodes } from "@/utils/region";
import type {
  CConfirmDealPayload,
  CCustomerFormPayload,
  CCustomerItem,
  CrmTagSnapshot,
  CDealProductOption,
  CDealStudentMatchResult,
  CLeadFormPayload,
  CLeadItem,
  BusinessSubjectItem,
  FinanceFundLedgerItem,
  FieldOptionGroups,
  OptionItem,
  SystemTagOptionGroup,
} from "@/api/crm";
import {
  fetchBusinessSubjectOptions,
  fetchCContractTemplateOptions,
  fetchCDealProductOptions,
  fetchCDealStudentMatch,
  fetchMatchableFundLedgers,
  fetchPaymentBusinessSubjectOptions,
} from "@/api/crm";
import {
  fetchSystemOrderChannelOptions,
  fetchSystemSupplierProductPriceOptions,
  type SystemOrderChannelOption,
  type SystemSupplierProductPriceOption,
} from "@/api/system";
import {
  fetchCurrentOrganization,
  fetchOrganizationSiteOptions,
  type OrganizationSiteItem,
} from "@/api/auth";
import { fetchStudentDetail, type StudentDetail } from "@/api/students";
import Select from "@/components/Select";
import FundLedgerExactSearch from "@/components/finance/FundLedgerExactSearch";
import FileUploader from "@/components/FileUploader";
import { formatCurrency } from "@/components/crm/crmShared";
import { STUDENT_GENDER_LABELS } from "@/constants/student";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";

export const actionTypeLabelMap: Record<string, string> = {
  assign: "分配",
  claim: "领取",
  release: "退回公海",
  legacy: "历史操作",
};

type TagFormValue = Omit<CLeadFormPayload, "tags"> & {
  tags?: number[];
  certificateIds?: number[];
};

type CustomerTagFormValue = Omit<CCustomerFormPayload, "tags"> & {
  tags?: number[];
};

function flattenTagOptions(groups: SystemTagOptionGroup[]) {
  return groups.flatMap((group) =>
    group.tags.map((tag) => ({
      label: `${group.groupName} / ${tag.tagName}`,
      value: tag.id,
      tagName: tag.tagName,
      color: tag.color,
      groupId: group.id,
    })),
  );
}

export function buildTagSnapshots(
  selectedIds: number[] | undefined,
  groups: SystemTagOptionGroup[],
): CrmTagSnapshot[] {
  if (!selectedIds?.length) {
    return [];
  }
  const optionMap = new Map(
    flattenTagOptions(groups).map((item) => [item.value, item]),
  );
  return selectedIds
    .map((tagId) => optionMap.get(tagId))
    .filter((item): item is NonNullable<typeof item> => Boolean(item))
    .map((item) => ({
      tagId: item.value,
      tagName: item.tagName,
      color: item.color,
      groupId: item.groupId,
    }));
}

function selectedTagNames(
  value: number[] | undefined,
  groups: SystemTagOptionGroup[],
) {
  if (!value?.length) return "";
  const optionMap = new Map(
    flattenTagOptions(groups).map((item) => [item.value, item]),
  );
  return value
    .map((tagId) => optionMap.get(tagId)?.tagName)
    .filter(Boolean)
    .join("、");
}

/**
 * Render a compact enrolled-product preview for a matched student.
 */
function MatchedStudentProducts({
  detail,
  loading,
}: {
  detail: StudentDetail | null;
  loading: boolean;
}) {
  if (loading) {
    return (
      <div className="mt-2 rounded-[8px] border border-amber-100 bg-white/70 px-3 py-2 text-xs text-slate-500">
        <Spin size="small" className="mr-2" />
        正在加载已报名产品
      </div>
    );
  }

  const orders = detail?.orders || [];
  if (!orders.length) {
    return <div className="mt-2 text-xs text-slate-500">暂无已报名产品</div>;
  }

  return (
    <div className="mt-2 space-y-2">
      <div className="text-xs font-medium text-slate-700">已报名产品</div>
      <div className="space-y-2">
        {orders.slice(0, 3).map((order) => (
          <div
            key={order.id}
            className="rounded-[8px] border border-amber-100 bg-white/80 px-3 py-2 text-xs text-slate-600"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-slate-800">
                {order.productName || "-"}
              </span>
              <span className="text-slate-500">
                {formatDateTime(order.createdAt)}
              </span>
            </div>
            <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
              <span>订单号：{order.orderNo || "-"}</span>
              <span>证书：{order.certificateName || "-"}</span>
              <span>状态：{enumLabel({}, "C_ORDER_STATUS", order.status)}</span>
            </div>
          </div>
        ))}
      </div>
      {orders.length > 3 ? (
        <div className="text-xs text-slate-400">
          还有 {orders.length - 3} 条已报名记录
        </div>
      ) : null}
    </div>
  );
}

type TagChecklistPickerProps = {
  value?: number[];
  onChange?: (value: number[]) => void;
  groups: SystemTagOptionGroup[];
  title: string;
  placeholder: string;
  compact?: boolean;
  disabled?: boolean;
};

export function TagChecklistPicker({
  value = [],
  onChange,
  groups,
  title,
  placeholder,
  compact = false,
  disabled = false,
}: TagChecklistPickerProps) {
  const [open, setOpen] = useState(false);
  const [draftValue, setDraftValue] = useState<number[]>(value);
  const [keyword, setKeyword] = useState("");
  const selectedText = selectedTagNames(value, groups);
  const optionMap = useMemo(
    () => new Map(flattenTagOptions(groups).map((item) => [item.value, item])),
    [groups],
  );
  const selectedTags = value
    .map((tagId) => optionMap.get(tagId))
    .filter((item): item is NonNullable<typeof item> => Boolean(item));
  const selectedDraftTags = draftValue
    .map((tagId) => optionMap.get(tagId))
    .filter((item): item is NonNullable<typeof item> => Boolean(item));
  const filteredGroups = useMemo(() => {
    const normalizedKeyword = keyword.trim().toLowerCase();
    if (!normalizedKeyword) return groups;
    return groups
      .map((group) => ({
        ...group,
        tags: group.tags.filter(
          (tag) =>
            tag.tagName.toLowerCase().includes(normalizedKeyword) ||
            group.groupName.toLowerCase().includes(normalizedKeyword),
        ),
      }))
      .filter((group) => group.tags.length > 0);
  }, [groups, keyword]);

  const toggleTag = (tagId: number, checked: boolean) => {
    setDraftValue((previous) => {
      if (checked) {
        return previous.includes(tagId) ? previous : [...previous, tagId];
      }
      return previous.filter((item) => item !== tagId);
    });
  };

  const openPicker = () => {
    setDraftValue(value);
    setKeyword("");
    setOpen(true);
  };

  return (
    <>
      {compact ? (
        <Button
          htmlType="button"
          size="small"
          shape="circle"
          icon={<i className="bi bi-tags" />}
          disabled={disabled}
          onClick={openPicker}
          title={title}
        />
      ) : (
        <div
          role="button"
          tabIndex={0}
          className={`min-h-[32px] rounded-[6px] border border-slate-200 bg-white px-2 py-1 transition ${
            disabled
              ? "cursor-not-allowed bg-slate-50 text-slate-400"
              : "cursor-pointer hover:border-[#4096ff]"
          }`}
          onClick={() => {
            if (!disabled) openPicker();
          }}
          onKeyDown={(event) => {
            if (disabled) return;
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              openPicker();
            }
          }}
        >
          {selectedTags.length ? (
            <div className="flex flex-wrap items-center gap-1">
              <i className="bi bi-tags mr-1 text-slate-400" />
              {selectedTags.map((tag) => (
                <Tag
                  key={tag.value}
                  closable
                  color={tag.color}
                  className="m-0 max-w-[180px] truncate"
                  onClose={(event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    onChange?.(value.filter((tagId) => tagId !== tag.value));
                  }}
                >
                  {tag.tagName}
                </Tag>
              ))}
              <Button
                htmlType="button"
                type="link"
                size="small"
                className="h-6 px-1"
                onClick={(event) => {
                  event.stopPropagation();
                  onChange?.([]);
                }}
              >
                清空全部
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2 text-slate-400">
              <i className="bi bi-tags" />
              <span className="truncate">{selectedText || placeholder}</span>
            </div>
          )}
        </div>
      )}
      <Modal
        destroyOnHidden
        open={open}
        width={640}
        title={title}
        okText="确认"
        cancelText="取消"
        onCancel={() => setOpen(false)}
        onOk={() => {
          onChange?.(draftValue);
          setOpen(false);
        }}
      >
        <div className="mb-3 flex gap-2">
          <Input
            allowClear
            placeholder="搜索标签或分组"
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
          />
          <Button
            htmlType="button"
            onClick={() => setKeyword("")}
            disabled={!keyword}
          >
            清空搜索
          </Button>
        </div>
        {selectedDraftTags.length ? (
          <div className="mb-4 rounded-[6px] bg-slate-50 p-3">
            <div className="mb-2 text-xs text-slate-500">已选择</div>
            <div className="flex flex-wrap gap-1">
              {selectedDraftTags.map((tag) => (
                <Tag
                  key={tag.value}
                  closable
                  color={tag.color}
                  onClose={(event) => {
                    event.preventDefault();
                    toggleTag(tag.value, false);
                  }}
                >
                  {tag.tagName}
                </Tag>
              ))}
            </div>
          </div>
        ) : null}
        <div className="max-h-[420px] overflow-y-auto pr-1">
          {filteredGroups.length ? (
            <div className="space-y-4">
              {filteredGroups.map((group) => (
                <section key={group.id}>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-sm font-medium text-slate-700">
                      {group.groupName}
                    </span>
                    <span className="text-xs text-slate-400">
                      {group.moduleLabel}
                    </span>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {group.tags.map((tag) => (
                      <Checkbox
                        key={tag.id}
                        checked={draftValue.includes(tag.id)}
                        onChange={(event) =>
                          toggleTag(tag.id, event.target.checked)
                        }
                      >
                        <Tag color={tag.color}>{tag.tagName}</Tag>
                      </Checkbox>
                    ))}
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <Empty description="暂无可选标签" />
          )}
        </div>
      </Modal>
    </>
  );
}

export function renderCrmTags(tags?: CrmTagSnapshot[]) {
  if (!tags?.length) {
    return <span className="text-slate-400">-</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {tags.map((item) => (
        <Tag key={item.tagId} color={item.color}>
          {item.tagName}
        </Tag>
      ))}
    </div>
  );
}

export const fixedEnumLabels: Record<string, Record<string, string>> = {
  CLUE_CHANNEL: {
    ai_phone_call: "AI手机通话",
    ai_phone: "AI手机",
  },
  CLUE_SOURCE: {
    ai_phone: "AI手机",
  },
  CLUE_CHANNEL_DETAIL: {
    AI手机通话自动创建: "AI手机通话自动创建",
  },
  CUSTOMER_STATUS: {
    ACTIVE: "待成交",
    DEAL: "已成交",
  },
  C_ORDER_STATUS: {
    PENDING_PAY: "待支付",
    PARTIAL_PAID: "部分支付",
    PAID: "已支付",
    REFUNDED: "已退款",
    PARTIAL_REFUNDED: "部分退款",
    PENDING_EXTRA_PAYMENT: "产品变更待补款",
    CANCELLED: "已取消",
    CANCELED: "已取消",
    FREE_SERVICE: "免费服务订单",
    EFFECTIVE_PENDING_PAYMENT: "已生效待收款",
  },
  C_PAYMENT_STATUS: {
    UNPAID: "未支付",
    PARTIAL: "部分支付",
    PAYING: "付款中",
    PAID: "已支付",
    PAY_FAILED: "付款失败",
    REFUNDED: "已退款",
    CANCELLED: "已取消",
    CANCELED: "已取消",
    FREE_SERVICE: "免费服务订单",
  },
  C_INVOICE_STATUS: {
    NOT_INVOICED: "未开票",
    NONE: "未开票",
    INVOICE_APPROVING: "开票审批中",
    PARTIAL_INVOICED: "部分开票",
    INVOICED: "已开票",
  },
  DEAL_PAY_METHOD: {
    ONLINE: "在线支付",
    SCAN_PAY: "扫码支付",
    BANK_TRANSFER: "对公转账",
    FREE_SERVICE: "免费服务",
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
    STUDENT_REPLACED: "换人",
    PRODUCT_CHANGED: "产品变更",
    LOW_PRICE_APPROVAL: "低价审批中",
    LOW_PRICE_REJECTED: "低价审批驳回",
    LOW_PRICE_CANCELED: "低价审批撤回",
  },
  REFUND_METHOD: {
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
    LEGACY_MANUAL: "财务手动退费",
    MANUAL: "手动退费",
  },
  REFUND_SOURCE_TYPE: {
    NEW_SYSTEM_PAYMENT: "系统原路退费",
    LEGACY_SYNC: "财务手动退费",
  },
  REFUND_BIZ_TYPE: {
    NORMAL: "订单退费",
    C_ORDER: "订单退费",
    B_CONTRACT: "B端合同退费",
    PRODUCT_CHANGE: "变更产品退差额",
    LOW_PRICE_REJECTED: "低价审批驳回退款",
    SUPPLIER_REBATE: "供应商退款",
    OTHER: "其他退费",
  },
  REFUND_APPROVAL_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVED: "审批通过",
    APPROVAL_REJECTED: "审批驳回",
    CANCELLED: "已取消",
    CANCELED: "已取消",
  },
  REFUND_STATUS: {
    INIT: "待处理",
    PROCESSING: "处理中",
    SUCCESS: "成功",
    FAIL: "失败",
    FAILED: "失败",
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVAL_REJECTED: "审批驳回",
    PENDING_REFUND: "待退费",
    REFUNDING: "退费中",
    FINANCE_PENDING: "财务待处理",
    SUPPLIER_REFUND_PENDING: "待确认供应商退款",
    REFUND_SUCCESS: "退费成功",
    REFUND_FAILED: "退费失败",
    CANCELLED: "已取消",
  },
  PRODUCT_CHANGE_APPROVAL_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVED: "审批通过",
    APPROVAL_REJECTED: "审批驳回",
    CANCELLED: "已取消",
  },
  PRODUCT_CHANGE_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVAL_REJECTED: "审批驳回",
    CANCELLED: "已取消",
    PENDING_EXTRA_PAYMENT: "待补款",
    EXTRA_PAYMENT_PENDING_CONFIRM: "待确认补款",
    PENDING_REFUND: "待退款",
    REFUNDING: "退款中",
    FINANCE_PENDING: "财务待处理",
    READY_TO_APPLY: "待生效",
    APPLIED: "已生效",
    FAILED: "处理失败",
  },
  STUDENT_REPLACEMENT_STATUS: {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVED: "审批通过",
    APPLIED: "已生效",
    APPLY_CONFLICT: "生效冲突",
    APPROVAL_REJECTED: "审批驳回",
    REJECTED: "已驳回",
    CANCELLED: "已取消",
    CANCELED: "已取消",
    TERMINATED: "已终止",
  },
  SUPPLIER_EXPENSE_PAYMENT_STATUS: {
    PENDING_PAYMENT: "待付款",
    PAID: "已付款",
    CLOSED: "已关闭",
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
    NEUTRAL: "无资金变动",
  },
  FUND_BIZ_TYPE: {
    C_ORDER_PAYMENT: "订单收款",
    B_CONTRACT_PAYMENT: "B端合同收款",
    MANUAL_INCOME: "人工收款",
    BANK_IMPORT: "银行流水导入",
    APPRAISAL_ADVANCE: "鉴定费预收",
    PRODUCT_CHANGE_EXTRA_PAYMENT: "产品变更补款",
    PRODUCT_CHANGE_REFUND: "产品变更退费",
    C_ORDER_REFUND: "订单退费",
    REBATE_PAYMENT: "返费支出",
    APPRAISAL_FEE_PAYMENT: "鉴定费支出",
    SUPPLIER_EXPENSE: "供应商支出",
    MANUAL_EXPENSE: "人工付款",
  },
  FUND_SOURCE_TABLE: {
    c_orders: "C端订单",
    c_payment_orders: "在线支付单",
    c_payment_records: "收款记录",
    c_order_refund_applications: "C端订单退费",
    c_order_product_change_applications: "产品变更申请",
    finance_rebate_applications: "返费申请",
    finance_refund_applications: "退费申请",
    finance_appraisal_fee_applications: "鉴定费申请",
    finance_appraisal_fee_advance_payments: "代缴鉴定费单据",
    finance_supplier_expenses: "供应商支出",
    finance_receivables: "应收账款",
  },
  FUND_MATCH_STATUS: {
    UNMATCHED: "未匹配",
    PARTIAL_MATCHED: "部分匹配",
    MATCHED: "已匹配",
    CONFIRMED: "已确认",
    ABNORMAL: "异常",
  },
  FUND_CONFIRM_STATUS: {
    PENDING: "待确认",
    CONFIRMED: "已确认",
    VOIDED: "已作废",
  },
  FUND_ALLOCATION_TARGET_TYPE: {
    C_ORDER: "订单",
    FINANCE_RECEIVABLE: "应收账款",
    CHANNEL: "渠道",
  },
  FUND_ALLOCATION_SOURCE_TYPE: {
    DIRECT: "直接关联",
    C_ORDER_CONFIRM: "确认成交",
    RECEIVABLE_CONFIRM_INCOME: "应收确认收入",
  },
  RECEIVABLE_TYPE: {
    B_CONTRACT: "B端合同应收",
    C_ORDER: "订单应收",
    APPRAISAL_ADVANCE: "鉴定费预收",
    SUPPLIER_REFUND: "供应商退款应收",
    REBATE_RECOVERY: "退费追回返费应收",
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
    SIMULATED: "模拟支付",
    ONLINE: "在线支付",
    SCAN_PAY: "扫码支付",
    BANK_TRANSFER: "对公转账",
    FREE_SERVICE: "免费服务",
    MANUAL: "手工录入",
    FULL: "全额退费",
    BY_SKU: "按SKU退费",
    PARTIAL: "部分退费",
    wechat: "微信",
    alipay: "支付宝",
    bank: "银行转账",
    BANK: "银行转账",
    cash: "现金",
    CASH: "现金",
    other: "其他",
    OTHER: "其他",
  },
  PAY_CHANNEL: {
    CHINAUMS: "银联商务",
    BANK_TRANSFER: "银行转账",
    MANUAL: "手工处理",
    OFFLINE: "线下支付",
  },
  C_CONTRACT_STATUS: {
    DRAFT: "草稿",
    PENDING_REVIEW: "待审批",
    APPROVED: "已通过",
    ACTIVE: "已生效",
    REJECTED: "已驳回",
    VOID: "已作废",
  },
  C_SIGN_STATUS: {
    UNSIGNED: "待签署",
    PENDING_SIGN: "签署中",
    SIGNED: "已签署",
  },
  FOLLOW_WAY: {
    phone: "电话跟进",
    wechat: "微信跟进",
    visit: "到访跟进",
    online: "线上沟通",
    system: "系统记录",
    ai_phone: "AI手机跟进",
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

export function optionMeta(
  groups: FieldOptionGroups,
  code: string,
  value?: string | number | null,
) {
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
  value?: string | number | null,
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
  return Object.entries(fixedEnumLabels.C_ORDER_STATUS).map(
    ([value, label]) => ({
      label,
      value,
    }),
  );
}

export function cPaymentStatusOptions() {
  return Object.entries(fixedEnumLabels.C_PAYMENT_STATUS).map(
    ([value, label]) => ({ label, value }),
  );
}

export function cContractStatusOptions() {
  return Object.entries(fixedEnumLabels.C_CONTRACT_STATUS).map(
    ([value, label]) => ({ label, value }),
  );
}

export function cSignStatusOptions() {
  return Object.entries(fixedEnumLabels.C_SIGN_STATUS).map(
    ([value, label]) => ({ label, value }),
  );
}

export function payMethodOptions() {
  return Object.entries(fixedEnumLabels.PAY_METHOD).map(([value, label]) => ({
    label,
    value,
  }));
}

export function dealPayMethodOptions() {
  return Object.entries(fixedEnumLabels.DEAL_PAY_METHOD).map(
    ([value, label]) => ({
      label,
      value,
    }),
  );
}

export const phoneRules = [
  { pattern: /^1\d{10}$/, message: "请输入 11 位手机号" },
];

const optionalIdCardRules = [
  { pattern: /(^\d{15}$)|(^\d{17}[\dXx]$)/, message: "请输入正确的身份证号" },
  { max: 32, message: "身份证号不能超过 32 个字符" },
];

const LEDGER_DEAL_PAY_METHODS = ["SCAN_PAY", "BANK_TRANSFER"] as const;

function receiptAccountTypeForDealPayMethod(value?: string) {
  if (value === "SCAN_PAY") return "SCAN_PAY";
  if (value === "BANK_TRANSFER") return "BANK_TRANSFER";
  return undefined;
}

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
  tagOptionGroups?: SystemTagOptionGroup[];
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
  tagOptionGroups = [],
  onCancel,
  onSubmit,
}: LeadFormModalProps) {
  const [form] = Form.useForm<TagFormValue>();
  const submit = async () => {
    const values = await form.validateFields();
    const certificateIds = values.certificateIds ?? [];
    await onSubmit({
      ...values,
      certificateId: certificateIds[0],
      certificateIds,
      tags: buildTagSnapshots(values.tags, tagOptionGroups),
    });
  };

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      leadName: initialValues?.leadName ?? "",
      phone: initialValues?.phone,
      sex: initialValues?.sex || "0",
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
      certificateIds: initialValues?.certificateIds?.length
        ? initialValues.certificateIds
        : initialValues?.certificateId
          ? [initialValues.certificateId]
          : [],
      profession: initialValues?.profession,
      tags: initialValues?.tags?.map((item) => item.tagId) ?? [],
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
          <Form.Item className="md:col-span-2" label="线索标签" name="tags">
            <TagChecklistPicker
              groups={tagOptionGroups}
              title="选择线索标签"
              placeholder="请选择线索标签"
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
          <Form.Item label="意向证书" name="certificateIds">
            <CertificateSelect mode="multiple" placeholder="请选择意向证书" />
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
  title?: string;
  users: OptionItem[];
  currentUser?: OptionItem | null;
  ownerScopeType?: string;
  fieldOptions: FieldOptionGroups;
  tagOptionGroups?: SystemTagOptionGroup[];
  onCancel: () => void;
  onSubmit: (payload: CCustomerFormPayload) => Promise<void>;
};

export function CustomerFormModal({
  open,
  loading = false,
  initialValues,
  title,
  users,
  currentUser,
  ownerScopeType,
  fieldOptions,
  tagOptionGroups = [],
  onCancel,
  onSubmit,
}: CustomerFormModalProps) {
  const [form] = Form.useForm<CustomerTagFormValue>();
  const submit = async () => {
    const values = await form.validateFields();
    await onSubmit({
      ...values,
      tags: buildTagSnapshots(values.tags, tagOptionGroups),
    });
  };

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      customerName: initialValues?.customerName ?? "",
      phone: initialValues?.phone,
      idCardNo: initialValues?.idCardNo,
      customerType: initialValues?.customerType,
      ownerId: initialValues?.ownerId,
      sex: initialValues?.sex || "0",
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
      tags: initialValues?.tags?.map((item) => item.tagId) ?? [],
      remark: initialValues?.remark,
    });
  }, [fieldOptions, form, initialValues, open]);
  const showOwnerSelect = ownerScopeType !== "SELF";

  return (
    <Modal
      destroyOnHidden
      open={open}
      width={760}
      title={title || (initialValues ? "编辑客户" : "新增客户")}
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
          <Form.Item label="身份证号" name="idCardNo" rules={optionalIdCardRules}>
            <Input placeholder="请输入身份证号（非必填）" />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              searchMode="off"
              options={[
                { label: "待成交", value: "ACTIVE" },
                { label: "已成交", value: "DEAL" },
              ]}
            />
          </Form.Item>
          <Form.Item label="客户标签" name="tags">
            <TagChecklistPicker
              groups={tagOptionGroups}
              title="选择客户标签"
              placeholder="请选择客户标签"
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

function parseSexFromIdCard(value?: string | null) {
  const idCardNo = (value || "").trim();
  if (
    !/^(?:[1-9]\d{5})(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]$/.test(
      idCardNo,
    )
  ) {
    return undefined;
  }
  const sequenceCode =
    idCardNo.length === 18 ? idCardNo.charAt(16) : idCardNo.charAt(14);
  const code = Number.parseInt(sequenceCode, 10);
  if (Number.isNaN(code)) {
    return undefined;
  }
  return code % 2 === 1 ? "1" : "2";
}

type ConfirmDealModalProps = {
  open: boolean;
  loading?: boolean;
  title?: string;
  sourceType: "lead" | "customer" | "manual";
  sourceId?: number;
  initialValues?: Partial<CConfirmDealPayload>;
  fieldOptions: FieldOptionGroups;
  lockStudentBinding?: boolean;
  onCancel: () => void;
  onSubmit: (payload: CConfirmDealPayload) => Promise<void>;
};

function ConfirmDealSection({
  title,
  description,
  hidden = false,
  children,
}: {
  title: string;
  description?: string;
  hidden?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      hidden={hidden}
      className="md:col-span-2 rounded-[8px] border border-slate-200 bg-slate-50/70 px-4 py-4"
    >
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {description ? (
          <p className="mt-1 text-xs text-slate-500">{description}</p>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-x-4 gap-y-5 md:grid-cols-2 [&_.ant-form-item]:mb-0">
        {children}
      </div>
    </section>
  );
}

export function ConfirmDealModal({
  open,
  loading = false,
  title = "确认成交",
  sourceType,
  sourceId,
  initialValues,
  fieldOptions,
  lockStudentBinding = false,
  onCancel,
  onSubmit,
}: ConfirmDealModalProps) {
  const [form] = Form.useForm<CConfirmDealPayload>();
  const [productOptions, setProductOptions] = useState<CDealProductOption[]>(
    [],
  );
  const [templateOptions, setTemplateOptions] = useState<
    Array<{ id: number; name: string; isDefault?: boolean }>
  >([]);
  const [channelOptions, setChannelOptions] = useState<
    SystemOrderChannelOption[]
  >([]);
  const [siteOptions, setSiteOptions] = useState<OrganizationSiteItem[]>([]);
  const [supplierPriceOptions, setSupplierPriceOptions] = useState<
    SystemSupplierProductPriceOption[]
  >([]);
  const [businessSubjects, setBusinessSubjects] = useState<
    BusinessSubjectItem[]
  >([]);
  const [paymentBusinessSubjects, setPaymentBusinessSubjects] = useState<
    BusinessSubjectItem[]
  >([]);
  const [selectedFundLedger, setSelectedFundLedger] =
    useState<FinanceFundLedgerItem | null>(null);
  const [studentMatch, setStudentMatch] =
    useState<CDealStudentMatchResult | null>(null);
  const [studentMatchLoading, setStudentMatchLoading] = useState(false);
  const [matchedStudentDetail, setMatchedStudentDetail] =
    useState<StudentDetail | null>(null);
  const [matchedStudentDetailLoading, setMatchedStudentDetailLoading] =
    useState(false);
  const matchedStudentDetailRequestRef = useRef(0);
  const productOptionsRequestRef = useRef(0);
  const productOptionsRequestKeyRef = useRef<string | undefined>(undefined);
  const productOptionsReloadTimerRef = useRef<number | undefined>(undefined);
  const productIdentityParamsRef = useRef<{
    phone?: string;
    idCardNo?: string;
  }>({});
  const [boundStudentName, setBoundStudentName] = useState<string>();
  const [boundStudentPhone, setBoundStudentPhone] = useState<string>();
  const [boundStudentGender, setBoundStudentGender] = useState<string>();
  const [boundStudentIdCardNo, setBoundStudentIdCardNo] = useState<string>();
  const [studentBindError, setStudentBindError] = useState<string>();
  const [studentDealModeLocked, setStudentDealModeLocked] = useState(false);
  const [currentStep, setCurrentStep] = useState(0);
  const initializedKeyRef = useRef<string | null>(null);
  const existingStandardClassCertificateIds = useMemo(() => {
    const ids = new Set<number>();
    for (const order of matchedStudentDetail?.orders || []) {
      if (order.productType !== "STANDARD_CLASS") continue;
      if (order.certificateId) {
        ids.add(order.certificateId);
      }
    }
    return ids;
  }, [matchedStudentDetail?.orders]);

  const strictPhoneRules = [
    { pattern: /^1[3-9]\d{9}$/, message: "手机号不合法" },
  ];

  const loadProductOptions = useCallback(
    (params?: Parameters<typeof fetchCDealProductOptions>[0]) => {
      const fallbackIdentity = productIdentityParamsRef.current;
      const requestParams = { ...params };
      if (
        !requestParams.phone &&
        !requestParams.idCardNo &&
        (fallbackIdentity.phone || fallbackIdentity.idCardNo)
      ) {
        requestParams.phone = fallbackIdentity.phone;
      }
      requestParams.idCardNo = undefined;
      if (!requestParams.phone) {
        return;
      }
      requestParams.limit = requestParams.limit || 1000;
      const requestKey = JSON.stringify({
        keyword: requestParams.keyword || "",
        phone: requestParams.phone || "",
        idCardNo: requestParams.idCardNo || "",
        limit: requestParams.limit || "",
      });
      if (
        productOptionsRequestKeyRef.current === requestKey &&
        productOptions.length > 0
      ) {
        return;
      }
      productOptionsRequestKeyRef.current = requestKey;
      const requestId = productOptionsRequestRef.current + 1;
      productOptionsRequestRef.current = requestId;
      fetchCDealProductOptions(requestParams)
        .then((items) => {
          if (productOptionsRequestRef.current === requestId) {
            setProductOptions(items);
          }
        })
        .catch(() => {
          if (productOptionsRequestRef.current === requestId) {
            productOptionsRequestKeyRef.current = undefined;
            setProductOptions([]);
          }
        });
    },
    [productOptions.length],
  );
  const selectedChannelId = Form.useWatch("channelId", form);
  const submit = async () => {
    const values = await form.validateFields();
    const currentFundLedgerId = form.getFieldValue("fundLedgerId");
    const dealMode = values.studentDealMode || "NEW";
    if (dealMode === "EXISTING" && !values.studentId) {
      setStudentBindError("请先查询并绑定已有学员后再确认成交。");
      return;
    }
    setStudentBindError(undefined);
    const normalizedDealPayMethod = values.dealPayMethod || "ONLINE";
    const usesChannelDeal = Boolean(values.channelId);
    const fundLedgerMatchAmount =
      values.depositEnabled && values.depositAmount !== undefined
        ? values.depositAmount
        : normalizedDealPayMethod === "FREE_SERVICE"
          ? 0
          : values.amount;
    const nextValues: CConfirmDealPayload = {
      ...values,
      studentDealMode: dealMode,
      dealPayMethod: normalizedDealPayMethod,
      businessSubjectId:
        normalizedDealPayMethod === "ONLINE" ||
        normalizedDealPayMethod === "SCAN_PAY" ||
        normalizedDealPayMethod === "BANK_TRANSFER"
          ? values.businessSubjectId
          : undefined,
      amount: normalizedDealPayMethod === "FREE_SERVICE" ? 0 : values.amount,
      supplierProductPriceId: values.supplierProductPriceId,
      receiptAccountId: undefined,
      fundLedgerId:
        LEDGER_DEAL_PAY_METHODS.includes(
          normalizedDealPayMethod as (typeof LEDGER_DEAL_PAY_METHODS)[number],
        )
          ? currentFundLedgerId
          : undefined,
      skipFundLedgerLink:
        LEDGER_DEAL_PAY_METHODS.includes(
          normalizedDealPayMethod as (typeof LEDGER_DEAL_PAY_METHODS)[number],
        )
          ? !currentFundLedgerId
          : false,
      fundLedgerAllocatedAmount:
        LEDGER_DEAL_PAY_METHODS.includes(
          normalizedDealPayMethod as (typeof LEDGER_DEAL_PAY_METHODS)[number],
        ) && currentFundLedgerId
          ? fundLedgerMatchAmount
          : undefined,
      serviceFirst: Boolean(values.serviceFirst),
      serviceFirstReason: values.serviceFirst
        ? values.serviceFirstReason
        : undefined,
      serviceFirstAttachmentFiles: values.serviceFirst
        ? values.serviceFirstAttachmentFiles || []
        : [],
      depositEnabled: Boolean(values.depositEnabled),
      depositAmount: values.depositEnabled ? values.depositAmount : undefined,
      sourceType,
      sourceId,
    };
    if (usesChannelDeal) {
      nextValues.contractTemplateId = undefined;
      nextValues.specialTerms = undefined;
    }
    if (dealMode === "EXISTING") {
      nextValues.wechat = undefined;
      nextValues.education = undefined;
      nextValues.city = undefined;
      nextValues.address = undefined;
    }
    await onSubmit(nextValues);
  };

  const selectedProductId = Form.useWatch("productId", form) as
    | number
    | undefined;
  const selectedDealPayMethod = Form.useWatch("dealPayMethod", form);
  const effectiveDealPayMethod = selectedDealPayMethod || "ONLINE";
  const selectedSupplierProductPriceId = Form.useWatch(
    "supplierProductPriceId",
    form,
  );
  const selectedServiceFirst = Form.useWatch("serviceFirst", form);
  const selectedDepositEnabled = Form.useWatch("depositEnabled", form);
  const selectedDepositAmount = Form.useWatch("depositAmount", form);
  const selectedBusinessSubjectId = Form.useWatch("businessSubjectId", form);
  const selectedFundLedgerId = Form.useWatch("fundLedgerId", form);
  const selectedFeeComponentIds = Form.useWatch(
    "selectedFeeComponentIds",
    form,
  ) as number[] | undefined;
  const trainingFeeAmount = Form.useWatch("trainingFeeAmount", form) as
    | number
    | undefined;
  const selectedStudentDealMode =
    Form.useWatch("studentDealMode", form) || "NEW";
  const selectedStudentId = Form.useWatch("studentId", form);
  const watchedPhone = Form.useWatch("phone", form);
  const watchedIdCardNo = Form.useWatch("idCardNo", form);
  const productIdentityParams = useMemo(() => {
    const currentPhone =
      watchedPhone === undefined ? initialValues?.phone : watchedPhone;
    const phone = String(currentPhone || "").trim();
    return { phone: phone.length >= 11 ? phone : undefined };
  }, [initialValues?.phone, watchedPhone]);
  const hasProductIdentityParams = Boolean(productIdentityParams.phone);
  productIdentityParamsRef.current = productIdentityParams;

  useEffect(() => {
    if (!open || selectedStudentDealMode === "EXISTING") {
      return;
    }
    const parsedSex = parseSexFromIdCard(watchedIdCardNo);
    if (parsedSex) {
      form.setFieldValue("sex", parsedSex);
    }
  }, [form, open, selectedStudentDealMode, watchedIdCardNo]);
  const dealAmount = Form.useWatch("amount", form);
  const filteredProductOptions = useMemo(
    () =>
      productOptions.filter(
        (item) =>
          item.productType !== "STANDARD_CLASS" ||
          !item.certificateId ||
          !existingStandardClassCertificateIds.has(item.certificateId),
      ),
    [existingStandardClassCertificateIds, productOptions],
  );
  const selectedProduct = useMemo(
    () => filteredProductOptions.find((item) => item.id === selectedProductId),
    [filteredProductOptions, selectedProductId],
  );
  const activeFeeComponents = useMemo(
    () =>
      (selectedProduct?.feeComponents || []).filter(
        (item) => item.status === "ACTIVE",
      ),
    [selectedProduct],
  );
  const trainingFeeComponents = useMemo(
    () =>
      activeFeeComponents.filter((item) => item.componentType === "COURSE_FEE"),
    [activeFeeComponents],
  );
  const optionalFeeComponents = useMemo(
    () =>
      activeFeeComponents.filter(
        (item) => item.componentType !== "COURSE_FEE" && item.id !== undefined,
      ),
    [activeFeeComponents],
  );
  const defaultTrainingFeeAmount = useMemo(() => {
    const configuredAmount = trainingFeeComponents.reduce(
      (total, item) => total + Number(item.amount || 0),
      0,
    );
    if (configuredAmount > 0) return configuredAmount;
    return Number(
      selectedProduct?.salePrice || selectedProduct?.basePrice || 0,
    );
  }, [
    selectedProduct?.basePrice,
    selectedProduct?.salePrice,
    trainingFeeComponents,
  ]);
  const trainingFeeLabel = useMemo(() => {
    if (trainingFeeComponents.length <= 1)
      return trainingFeeComponents[0]?.componentName || "培训费";
    return `培训费（${trainingFeeComponents.length}项合计）`;
  }, [trainingFeeComponents]);
  const selectedFeeComponentIdSet = useMemo(
    () => new Set(selectedFeeComponentIds || []),
    [selectedFeeComponentIds],
  );
  const selectedFixedFeeTotal = useMemo(
    () =>
      optionalFeeComponents.reduce((total, item) => {
        if (item.id !== undefined && !selectedFeeComponentIdSet.has(item.id)) {
          return total;
        }
        return total + Number(item.amount || 0);
      }, 0),
    [optionalFeeComponents, selectedFeeComponentIdSet],
  );
  const selectedFeeTotal = useMemo(() => {
    if (!selectedProduct) return undefined;
    return Number(trainingFeeAmount || 0) + selectedFixedFeeTotal;
  }, [selectedFixedFeeTotal, selectedProduct, trainingFeeAmount]);
  const selectedChannel = useMemo(
    () => channelOptions.find((item) => item.value === selectedChannelId),
    [channelOptions, selectedChannelId],
  );
  const defaultBusinessSubject = useMemo(
    () =>
      paymentBusinessSubjects.find((item) => item.isDefault) ||
      paymentBusinessSubjects[0],
    [paymentBusinessSubjects],
  );
  const availableChannelOptions = useMemo(() => {
    if (!selectedProductId) return channelOptions;
    return channelOptions.filter(
      (item) =>
        item.channelType === "SPECIAL" ||
        item.productPrices?.some(
          (price) => price.productId === selectedProductId,
        ),
    );
  }, [channelOptions, selectedProductId]);
  const selectedChannelBasePrice = useMemo(() => {
    if (!selectedProductId || !selectedChannel) return undefined;
    return selectedChannel.productPrices?.find(
      (item) => item.productId === selectedProductId,
    )?.basePrice;
  }, [selectedChannel, selectedProductId]);
  const effectiveProductBasePrice = useMemo(() => {
    if (!selectedProduct) return undefined;
    const basePrice = Number(selectedProduct.basePrice || 0);
    if (basePrice > 0) return basePrice;
    const salePrice = Number(selectedProduct.salePrice || 0);
    return salePrice > 0 ? salePrice : undefined;
  }, [selectedProduct]);
  const rebatePreview = useMemo(() => {
    if (selectedDealPayMethod === "FREE_SERVICE") return undefined;
    if (
      trainingFeeAmount === undefined ||
      trainingFeeAmount === null ||
      selectedChannelBasePrice === undefined ||
      selectedChannelBasePrice === null
    ) {
      return undefined;
    }
    return Math.max(
      0,
      Number(trainingFeeAmount) - Number(selectedChannelBasePrice),
    );
  }, [selectedChannelBasePrice, selectedDealPayMethod, trainingFeeAmount]);
  const balanceAmount = useMemo(() => {
    if (
      !selectedDepositEnabled ||
      dealAmount === undefined ||
      dealAmount === null
    )
      return undefined;
    if (selectedDepositAmount === undefined || selectedDepositAmount === null)
      return undefined;
    return Math.max(0, Number(dealAmount) - Number(selectedDepositAmount));
  }, [dealAmount, selectedDepositAmount, selectedDepositEnabled]);
  const selectedSupplierPrice = useMemo(
    () =>
      supplierPriceOptions.find(
        (item) => item.id === selectedSupplierProductPriceId,
      ),
    [selectedSupplierProductPriceId, supplierPriceOptions],
  );
  const shouldShowChannelPriceHint = Boolean(
    selectedProductId &&
    selectedChannelId &&
    selectedChannel &&
    selectedChannel.channelType !== "SPECIAL" &&
    selectedChannelBasePrice === undefined,
  );
  const approvalThreshold =
    selectedChannelId && selectedChannel?.channelType !== "SPECIAL"
      ? selectedChannelBasePrice !== undefined &&
        Number(selectedChannelBasePrice) > 0
        ? selectedChannelBasePrice
        : effectiveProductBasePrice
      : effectiveProductBasePrice;
  const shouldShowApprovalHint = useMemo(() => {
    if (approvalThreshold === undefined || approvalThreshold === null)
      return false;
    if (trainingFeeAmount === undefined || trainingFeeAmount === null)
      return false;
    return Number(trainingFeeAmount) < Number(approvalThreshold);
  }, [approvalThreshold, trainingFeeAmount]);
  const isFreeService = selectedDealPayMethod === "FREE_SERVICE";
  const ledgerReceiptAccountType = receiptAccountTypeForDealPayMethod(effectiveDealPayMethod);
  const shouldUseLedgerPayment = Boolean(ledgerReceiptAccountType);
  const shouldLockStudentDealMode = Boolean(
    (lockStudentBinding || studentDealModeLocked) && selectedStudentId,
  );
  const isStudentBindingLocked = Boolean(
    shouldLockStudentDealMode && selectedStudentDealMode === "EXISTING",
  );
  const fundLedgerMatchAmount = useMemo(() => {
    if (selectedDepositEnabled && selectedDepositAmount !== undefined) {
      return Number(selectedDepositAmount || 0);
    }
    return Number(dealAmount || 0);
  }, [dealAmount, selectedDepositAmount, selectedDepositEnabled]);
  const fundLedgerMatchAmountLabel = selectedDepositEnabled
    ? "本次匹配金额（定金）"
    : "本次匹配金额";

  const loadFundLedgers = async (ledgerNo: string) => {
    if (!selectedBusinessSubjectId) {
      return [];
    }
    const response = await fetchMatchableFundLedgers({
      businessSubjectId: selectedBusinessSubjectId,
      accountType: ledgerReceiptAccountType,
      channelId: selectedChannelId || undefined,
      ledgerNo,
      page: 1,
      pageSize: 10,
    });
    return response.items;
  };
  const confirmDealStepItems = useMemo(
    () => [
      { title: "学员信息" },
      { title: "成交配置" },
      { title: "支付与审批" },
    ],
    [],
  );
  const bindMatchedStudent = () => {
    const student = studentMatch?.student;
    if (!student) return;
    form.setFieldsValue({
      studentDealMode: "EXISTING",
      studentId: student.id,
      productId: undefined,
      customerName: student.studentName,
      phone: student.phone,
      idCardNo: student.idCardNo,
      sex: student.gender,
    });
    setStudentBindError(undefined);
    setBoundStudentName(student.studentName);
    setBoundStudentPhone(student.phone);
    setBoundStudentGender(student.gender);
    setBoundStudentIdCardNo(student.idCardNo);
    setStudentDealModeLocked(true);
  };

  const loadMatchedStudentDetail = async (studentId?: number) => {
    if (!studentId) {
      setMatchedStudentDetail(null);
      return;
    }
    const requestId = matchedStudentDetailRequestRef.current + 1;
    matchedStudentDetailRequestRef.current = requestId;
    setMatchedStudentDetailLoading(true);
    try {
      const detail = await fetchStudentDetail(studentId);
      if (matchedStudentDetailRequestRef.current === requestId) {
        setMatchedStudentDetail(detail);
      }
    } catch (error) {
      if (matchedStudentDetailRequestRef.current === requestId) {
        setMatchedStudentDetail(null);
      }
      message.error(
        error instanceof Error ? error.message : "加载学员报名产品失败",
      );
    } finally {
      if (matchedStudentDetailRequestRef.current === requestId) {
        setMatchedStudentDetailLoading(false);
      }
    }
  };

  const searchExistingStudent = async () => {
    const phone = (form.getFieldValue("phone") || "").trim();
    const idCardNo = (form.getFieldValue("idCardNo") || "").trim();
    if (!phone && !idCardNo) {
      form.setFields([
        { name: "phone", errors: ["请输入手机号或身份证号查询"] },
      ]);
      return;
    }
    setStudentMatchLoading(true);
    try {
      const result = await fetchCDealStudentMatch({ phone, idCardNo });
      setStudentMatch(result);
      setStudentBindError(
        result.matched ? undefined : "未查询到可绑定的已有学员。",
      );
      void loadMatchedStudentDetail(result.student?.id);
    } finally {
      setStudentMatchLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    if (selectedStudentId) {
      void loadMatchedStudentDetail(Number(selectedStudentId));
      return;
    }
    if (studentMatch?.matched && studentMatch.student?.id) {
      void loadMatchedStudentDetail(studentMatch.student.id);
      return;
    }
    setMatchedStudentDetail(null);
  }, [
    open,
    selectedStudentId,
    studentMatch?.matched,
    studentMatch?.student?.id,
  ]);

  useEffect(() => {
    if (!open) return;
    const key = `${sourceType}:${sourceId}`;
    if (initializedKeyRef.current === key) return;
    initializedKeyRef.current = key;
    form.setFieldsValue({
      sourceType,
      sourceId,
      studentDealMode: initialValues?.studentDealMode || "NEW",
      studentId: initialValues?.studentId,
      customerName: initialValues?.customerName || "",
      phone: initialValues?.phone || "",
      idCardNo: initialValues?.idCardNo,
      sex: initialValues?.sex || "0",
      studentRegionType: initialValues?.studentRegionType,
      isEmployed: initialValues?.isEmployed,
      wechat: initialValues?.wechat,
      education: initialValues?.education,
      city: normalizeRegionCodes(initialValues?.city),
      address: initialValues?.address,
      siteId: initialValues?.siteId,
      productId: initialValues?.productId,
      channelId: initialValues?.channelId,
      supplierProductPriceId: initialValues?.supplierProductPriceId,
      dealPayMethod: initialValues?.dealPayMethod || "ONLINE",
      businessSubjectId: initialValues?.businessSubjectId,
      fundLedgerId: initialValues?.fundLedgerId,
      fundLedgerAllocatedAmount: undefined,
      serviceFirst: initialValues?.serviceFirst || false,
      serviceFirstReason: initialValues?.serviceFirstReason,
      serviceFirstAttachmentFiles:
        initialValues?.serviceFirstAttachmentFiles || [],
      depositEnabled: initialValues?.depositEnabled || false,
      depositAmount: initialValues?.depositAmount,
      selectedFeeComponentIds: initialValues?.selectedFeeComponentIds,
      trainingFeeAmount: initialValues?.trainingFeeAmount,
      contractTemplateId: initialValues?.contractTemplateId,
      amount: initialValues?.amount,
      specialTerms: initialValues?.specialTerms,
      remark: initialValues?.remark,
    });
    loadProductOptions({
      phone: initialValues?.phone,
    });
    if (
      initialValues?.studentDealMode === "EXISTING" &&
      initialValues.studentId
    ) {
      setBoundStudentName(initialValues.customerName);
      setBoundStudentPhone(initialValues.phone);
      setBoundStudentGender(initialValues.sex);
      setBoundStudentIdCardNo(initialValues.idCardNo);
    }
    fetchSystemOrderChannelOptions()
      .then(setChannelOptions)
      .catch(() => setChannelOptions([]));
    Promise.all([fetchOrganizationSiteOptions(), fetchCurrentOrganization()])
      .then(([sites, context]) => {
        setSiteOptions(sites);
        const defaultSiteId =
          initialValues?.siteId ||
          context.siteId ||
          sites.find((item) => item.isDefault)?.id ||
          sites[0]?.id;
        if (defaultSiteId) {
          form.setFieldValue("siteId", defaultSiteId);
        }
      })
      .catch(() => setSiteOptions([]));
    fetchSystemSupplierProductPriceOptions({
      productId: initialValues?.productId,
      page: 1,
      pageSize: 20,
    })
      .then((response) => setSupplierPriceOptions(response.items))
      .catch(() => setSupplierPriceOptions([]));
    fetchCContractTemplateOptions()
      .then((options) => {
        setTemplateOptions(options);
      })
      .catch(() => setTemplateOptions([]));
  }, [form, initialValues, loadProductOptions, open, sourceId, sourceType]);

  useEffect(() => {
    if (!open) {
      initializedKeyRef.current = null;
      setCurrentStep(0);
      setStudentMatch(null);
      setBoundStudentName(undefined);
      setBoundStudentPhone(undefined);
      setBoundStudentGender(undefined);
      setBoundStudentIdCardNo(undefined);
      setStudentBindError(undefined);
      setStudentDealModeLocked(false);
      if (productOptionsReloadTimerRef.current) {
        window.clearTimeout(productOptionsReloadTimerRef.current);
        productOptionsReloadTimerRef.current = undefined;
      }
      productOptionsRequestKeyRef.current = undefined;
    }
  }, [open]);

  useEffect(() => {
    if (
      !open ||
      !shouldLockStudentDealMode ||
      selectedStudentDealMode !== "NEW"
    ) {
      return;
    }
    form.setFieldValue("studentDealMode", "EXISTING");
  }, [form, open, selectedStudentDealMode, shouldLockStudentDealMode]);

  useEffect(() => {
    if (open) {
      setCurrentStep(0);
    }
  }, [open, sourceId, sourceType]);

  const getStepFieldNames = (step: number) => {
    if (step === 0) {
      return selectedStudentDealMode === "EXISTING"
        ? ["phone", "idCardNo", "studentId"]
        : [
            "customerName",
            "phone",
            "idCardNo",
            "sex",
            "studentRegionType",
            "isEmployed",
            "wechat",
            "education",
            "city",
            "address",
          ];
    }
    if (step === 1) {
      const names = selectedChannelId
        ? [
            "siteId",
            "productId",
            "channelId",
            "supplierProductPriceId",
            "trainingFeeAmount",
            "amount",
          ]
        : [
            "siteId",
            "productId",
            "channelId",
            "supplierProductPriceId",
            "trainingFeeAmount",
            "amount",
          ];
      if (selectedDepositEnabled) {
        names.push("depositAmount");
      }
      return names;
    }
    if (step === 2) {
      const names = [
        "dealPayMethod",
        "depositEnabled",
        "serviceFirst",
      ] as string[];
      if (effectiveDealPayMethod === "ONLINE") {
        names.push("businessSubjectId");
      }
      if (shouldUseLedgerPayment) {
        names.push("businessSubjectId");
        if (
          selectedBusinessSubjectId &&
          !selectedServiceFirst &&
          selectedFundLedgerId
        ) {
          names.push("fundLedgerId");
        }
      }
      if (selectedServiceFirst) {
        names.push("serviceFirstReason");
        names.push("serviceFirstAttachmentFiles");
      }
      if (!selectedChannelId) {
        names.push("specialTerms");
      }
      names.push("remark");
      return names;
    }
    return [];
  };

  const validateStep = async (step: number) => {
    const fields = getStepFieldNames(step);
    if (
      step === 0 &&
      selectedStudentDealMode === "EXISTING" &&
      !selectedStudentId
    ) {
      setStudentBindError("请先查询并绑定已有学员后再继续。");
      throw new Error("请选择已有学员");
    }
    await form.validateFields(fields);
    if (step === 0) {
      setStudentBindError(undefined);
    }
  };

  const handleNextStep = async () => {
    await validateStep(currentStep);
    setCurrentStep((previous) =>
      Math.min(previous + 1, confirmDealStepItems.length - 1),
    );
  };

  const handlePrevStep = () => {
    setCurrentStep((previous) => Math.max(previous - 1, 0));
  };

  const handleFinalSubmit = async () => {
    await form.validateFields();
    await submit();
  };

  useEffect(() => {
    if (!open || selectedStudentDealMode !== "NEW") {
      return;
    }
    if (boundStudentPhone && watchedPhone === boundStudentPhone) {
      return;
    }
    const phone = (watchedPhone || "").trim();
    const idCardNo = (watchedIdCardNo || "").trim();
    if (phone.length < 11 && idCardNo.length < 15) {
      setStudentMatch(null);
      return;
    }
    const timer = window.setTimeout(() => {
      setStudentMatchLoading(true);
      fetchCDealStudentMatch({ phone, idCardNo })
        .then(setStudentMatch)
        .catch(() => setStudentMatch(null))
        .finally(() => setStudentMatchLoading(false));
    }, 400);
    return () => window.clearTimeout(timer);
  }, [open, selectedStudentDealMode, watchedPhone, watchedIdCardNo]);

  useEffect(() => {
    if (!open) return;
    if (!hasProductIdentityParams) {
      return;
    }
    if (productOptionsReloadTimerRef.current) {
      window.clearTimeout(productOptionsReloadTimerRef.current);
    }
    productOptionsReloadTimerRef.current = window.setTimeout(() => {
      productOptionsReloadTimerRef.current = undefined;
      loadProductOptions(productIdentityParams);
    }, 80);
    return () => {
      if (productOptionsReloadTimerRef.current) {
        window.clearTimeout(productOptionsReloadTimerRef.current);
        productOptionsReloadTimerRef.current = undefined;
      }
    };
  }, [
    existingStandardClassCertificateIds,
    hasProductIdentityParams,
    loadProductOptions,
    open,
    productIdentityParams,
  ]);

  useEffect(() => {
    if (!open || !selectedProductId) return;
    if (!filteredProductOptions.some((item) => item.id === selectedProductId)) {
      form.setFieldValue("productId", undefined);
    }
  }, [filteredProductOptions, form, open, selectedProductId]);

  useEffect(() => {
    if (!open) return;
    fetchPaymentBusinessSubjectOptions()
      .then(setPaymentBusinessSubjects)
      .catch(() => setPaymentBusinessSubjects([]));
    fetchBusinessSubjectOptions()
      .then(setBusinessSubjects)
      .catch(() => setBusinessSubjects([]));
  }, [open]);

  useEffect(() => {
    if (!open) return;
    if (selectedChannelId) {
      form.setFieldsValue({
        contractTemplateId: undefined,
        specialTerms: undefined,
      });
    }
    if (
      selectedProductId &&
      selectedChannelId &&
      channelOptions.length > 0 &&
      !availableChannelOptions.some((item) => item.value === selectedChannelId)
    ) {
      form.setFieldsValue({
        channelId: undefined,
        dealPayMethod: "ONLINE",
        businessSubjectId: undefined,
        fundLedgerId: undefined,
        serviceFirst: false,
        serviceFirstReason: undefined,
        serviceFirstAttachmentFiles: [],
      });
      setSelectedFundLedger(null);
      return;
    }
    if (!selectedChannelId) {
      if (selectedServiceFirst && selectedDealPayMethod !== "ONLINE") {
        form.setFieldValue("dealPayMethod", "ONLINE");
      }
      return;
    }
    form.setFieldsValue({
      contractTemplateId: undefined,
      specialTerms: undefined,
    });
  }, [
    availableChannelOptions,
    form,
    open,
    selectedChannelId,
    selectedDealPayMethod,
    selectedProductId,
    selectedServiceFirst,
  ]);

  useEffect(() => {
    if (!open) return;
    if (effectiveDealPayMethod === "ONLINE" || effectiveDealPayMethod === "SCAN_PAY") {
      const currentSubjectId = form.getFieldValue("businessSubjectId");
      if (effectiveDealPayMethod === "ONLINE" && defaultBusinessSubject && !currentSubjectId) {
        form.setFieldValue("businessSubjectId", defaultBusinessSubject.id);
      }
      if (effectiveDealPayMethod === "ONLINE" && !defaultBusinessSubject && currentSubjectId) {
        form.setFieldValue("businessSubjectId", undefined);
      }
    }
    if (shouldUseLedgerPayment) {
      const currentSubjectId = form.getFieldValue("businessSubjectId");
      if (!currentSubjectId && businessSubjects[0]) {
        form.setFieldValue("businessSubjectId", businessSubjects[0].id);
      }
    }
    if (effectiveDealPayMethod === "FREE_SERVICE") {
      form.setFieldValue("businessSubjectId", undefined);
    }
    if (selectedDealPayMethod === "FREE_SERVICE") {
      form.setFieldsValue({
        serviceFirst: false,
        serviceFirstReason: undefined,
        serviceFirstAttachmentFiles: [],
      });
      form.setFieldsValue({ depositEnabled: false, depositAmount: undefined });
    }
    if (selectedDealPayMethod === "FREE_SERVICE") {
      form.setFieldValue("amount", 0);
    } else if (
      selectedProduct &&
      selectedFeeTotal === undefined &&
      Number(form.getFieldValue("amount") || 0) <= 0
    ) {
      const fallbackAmount =
        selectedChannelBasePrice ??
        effectiveProductBasePrice ??
        selectedProduct.salePrice;
      form.setFieldValue("amount", fallbackAmount);
    }
  }, [
    businessSubjects,
    defaultBusinessSubject,
    effectiveDealPayMethod,
    effectiveProductBasePrice,
    form,
    open,
    selectedChannelBasePrice,
    selectedDealPayMethod,
    selectedFeeTotal,
    selectedProduct,
    shouldUseLedgerPayment,
  ]);

  useEffect(() => {
    if (!open || !selectedProductId) return;
    const nextIds = optionalFeeComponents
      .map((item) => item.id)
      .filter((id): id is number => id !== undefined);
    form.setFieldValue("selectedFeeComponentIds", nextIds);
  }, [form, open, optionalFeeComponents, selectedProductId]);

  useEffect(() => {
    if (!open || !selectedProductId || isFreeService) return;
    form.setFieldValue("trainingFeeAmount", defaultTrainingFeeAmount);
  }, [defaultTrainingFeeAmount, form, isFreeService, open, selectedProductId]);

  useEffect(() => {
    if (!open || isFreeService || selectedFeeTotal === undefined) return;
    form.setFieldValue("amount", selectedFeeTotal);
  }, [form, isFreeService, open, selectedFeeTotal]);

  useEffect(() => {
    if (!open) return;
    if (!selectedDepositEnabled) {
      form.setFieldsValue({ depositAmount: undefined });
      return;
    }
    if (
      selectedDepositAmount !== undefined &&
      selectedDepositAmount !== null &&
      dealAmount !== undefined &&
      Number(selectedDepositAmount) >= Number(dealAmount)
    ) {
      form.setFieldValue("depositAmount", undefined);
    }
  }, [dealAmount, form, open, selectedDepositAmount, selectedDepositEnabled]);

  useEffect(() => {
    if (
      !open ||
      !shouldUseLedgerPayment ||
      selectedServiceFirst ||
      !selectedBusinessSubjectId
    ) {
      setSelectedFundLedger(null);
      form.setFieldsValue({ fundLedgerId: undefined });
    }
  }, [
    form,
    open,
    selectedDealPayMethod,
    selectedBusinessSubjectId,
    selectedServiceFirst,
    shouldUseLedgerPayment,
  ]);

  useEffect(() => {
    if (!open || !selectedFundLedgerId || !selectedServiceFirst) return;
    form.setFieldsValue({
      serviceFirst: false,
      serviceFirstReason: undefined,
      serviceFirstAttachmentFiles: [],
    });
  }, [form, open, selectedFundLedgerId, selectedServiceFirst]);

  return (
    <Modal
      destroyOnHidden
      open={open}
      width={780}
      title={title}
      confirmLoading={loading}
      onCancel={onCancel}
      footer={[
        <Button key="cancel" onClick={onCancel}>
          取消
        </Button>,
        currentStep > 0 ? (
          <Button
            key="prev"
            icon={<ArrowLeft size={15} />}
            onClick={handlePrevStep}
          >
            上一步
          </Button>
        ) : null,
        currentStep < confirmDealStepItems.length - 1 ? (
          <Button
            key="next"
            type="primary"
            icon={<ArrowRight size={15} />}
            onClick={handleNextStep}
          >
            下一步
          </Button>
        ) : (
          <PermissionControl key="submit" permission="crm:c-deal:create">
            <Button
              type="primary"
              icon={<Check size={15} />}
              loading={loading}
              onClick={handleFinalSubmit}
            >
              确认成交
            </Button>
          </PermissionControl>
        ),
      ]}
    >
      <Form
        form={form}
        layout="vertical"
        onKeyDown={submitOnEnter(
          currentStep === confirmDealStepItems.length - 1
            ? handleFinalSubmit
            : handleNextStep,
        )}
      >
        <div className="mb-4">
          <Steps current={currentStep} items={confirmDealStepItems} />
        </div>
        <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
          <ConfirmDealSection
            title="学员信息"
            description="新学员补全资料，已有学员优先绑定历史信息。"
            hidden={currentStep !== 0}
          >
            <Form.Item className="md:col-span-2 mb-3" name="studentDealMode">
              <Radio.Group
                optionType="button"
                buttonStyle="solid"
                options={[
                  {
                    label: "新学员成交",
                    value: "NEW",
                    disabled: shouldLockStudentDealMode,
                  },
                  { label: "已有学员成交", value: "EXISTING" },
                ]}
                onChange={(event) => {
                  if (
                    event.target.value === "NEW" &&
                    shouldLockStudentDealMode
                  ) {
                    form.setFieldValue("studentDealMode", "EXISTING");
                    return;
                  }
                  if (event.target.value === "NEW") {
                    form.setFieldValue("studentId", undefined);
                    setStudentMatch(null);
                    setStudentBindError(undefined);
                  }
                }}
              />
            </Form.Item>
            <Form.Item hidden name="studentId">
              <Input />
            </Form.Item>
            {selectedStudentDealMode === "EXISTING" ? (
              <div className="md:col-span-2 mb-3 rounded-[8px] border border-blue-100 bg-blue-50/70 px-3 py-3 text-sm text-slate-700">
                {selectedStudentId ? (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span>
                        已绑定学员：
                        <span className="font-semibold text-slate-900">
                          {boundStudentName ||
                            form.getFieldValue("customerName") ||
                            "-"}
                        </span>
                        <span className="ml-2 text-slate-500">
                          {boundStudentPhone ||
                            form.getFieldValue("phone") ||
                            "-"}
                        </span>
                        <span className="ml-2 text-slate-500">
                          {STUDENT_GENDER_LABELS[
                            String(
                              boundStudentGender ||
                                form.getFieldValue("sex") ||
                                "",
                            )
                          ] || "-"}
                        </span>
                        <span className="ml-2 text-slate-500">
                          身份证号：
                          {boundStudentIdCardNo ||
                            form.getFieldValue("idCardNo") ||
                            "-"}
                        </span>
                      </span>
                      <Button
                        size="small"
                        hidden={isStudentBindingLocked}
                        onClick={() => {
                          form.setFieldsValue({
                            studentDealMode: "NEW",
                            studentId: undefined,
                          });
                          setBoundStudentName(undefined);
                          setBoundStudentPhone(undefined);
                          setBoundStudentGender(undefined);
                          setBoundStudentIdCardNo(undefined);
                          setStudentMatch(null);
                          setStudentBindError(undefined);
                          setMatchedStudentDetail(null);
                        }}
                      >
                        重新填写
                      </Button>
                    </div>
                    <MatchedStudentProducts
                      detail={matchedStudentDetail}
                      loading={matchedStudentDetailLoading}
                    />
                  </>
                ) : (
                  <div className="space-y-3">
                    <div className="grid grid-cols-1 gap-3 md:grid-cols-[1fr_1fr_auto]">
                      <Form.Item
                        className="mb-0"
                        label="手机号"
                        name="phone"
                        rules={[
                          { required: true, message: "请输入手机号" },
                          ...strictPhoneRules,
                        ]}
                      >
                        <Input placeholder="请输入已有学员手机号" />
                      </Form.Item>
                      <Form.Item
                        className="mb-0"
                        label="身份证号"
                        name="idCardNo"
                        rules={[
                          {
                            pattern:
                              /^(?:[1-9]\d{5})(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]$/,
                            message: "身份证号不合法",
                          },
                        ]}
                      >
                        <Input
                          maxLength={18}
                          placeholder="可输入身份证号辅助核对"
                        />
                      </Form.Item>
                      <div className="flex items-end">
                        <Button
                          loading={studentMatchLoading}
                          onClick={searchExistingStudent}
                        >
                          查询
                        </Button>
                      </div>
                    </div>
                    {studentMatch?.conflict ? (
                      <Alert
                        type="warning"
                        showIcon
                        message={
                          studentMatch.message ||
                          "手机号和身份证号匹配到不同学员，请人工核对。"
                        }
                      />
                    ) : null}
                    {studentBindError ? (
                      <Alert
                        type="warning"
                        showIcon
                        message={studentBindError}
                      />
                    ) : null}
                    {studentMatch?.matched && studentMatch.student ? (
                      <div className="rounded-[8px] border border-amber-100 bg-amber-50/80 px-3 py-2 text-xs text-amber-800">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span>
                            找到学员：{studentMatch.student.studentName} /{" "}
                            {studentMatch.student.phone || "-"} /{" "}
                            {STUDENT_GENDER_LABELS[
                              String(studentMatch.student.gender || "")
                            ] || "-"}{" "}
                            / 身份证号：{studentMatch.student.idCardNo || "-"}
                          </span>
                        </div>
                        <MatchedStudentProducts
                          detail={matchedStudentDetail}
                          loading={matchedStudentDetailLoading}
                        />
                        <Button
                          type="link"
                          size="small"
                          className="px-0"
                          onClick={bindMatchedStudent}
                        >
                          点击绑定
                        </Button>
                      </div>
                    ) : null}
                  </div>
                )}
              </div>
            ) : null}
            {selectedStudentDealMode !== "EXISTING" ? (
              <>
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
                  rules={[
                    { required: true, message: "请输入手机号" },
                    ...strictPhoneRules,
                  ]}
                >
                  <Input placeholder="请输入手机号" />
                </Form.Item>
                {studentMatchLoading ? (
                  <div className="md:col-span-2 text-xs text-slate-500">
                    <Spin size="small" className="mr-2" />
                    正在检测已有学员
                  </div>
                ) : null}
                {studentMatch?.conflict ? (
                  <Alert
                    className="md:col-span-2 mb-3"
                    type="warning"
                    showIcon
                    message={
                      studentMatch.message ||
                      "手机号和身份证号匹配到不同学员，请人工核对。"
                    }
                  />
                ) : null}
                {studentMatch?.matched && studentMatch.student ? (
                  <div className="md:col-span-2 rounded-[8px] border border-amber-100 bg-amber-50/80 px-3 py-2 text-xs text-amber-800">
                    <div>
                      该手机号已存在学员
                      <Button
                        type="link"
                        size="small"
                        className="px-1"
                        onClick={bindMatchedStudent}
                      >
                        点击绑定
                      </Button>
                    </div>
                    <div className="text-slate-600">
                      {studentMatch.student.studentName} /{" "}
                      {studentMatch.student.phone || "-"} /{" "}
                      {STUDENT_GENDER_LABELS[
                        String(studentMatch.student.gender || "")
                      ] || "-"}{" "}
                      / 身份证号：{studentMatch.student.idCardNo || "-"}
                    </div>
                    <MatchedStudentProducts
                      detail={matchedStudentDetail}
                      loading={matchedStudentDetailLoading}
                    />
                  </div>
                ) : null}
                <Form.Item
                  label="身份证号"
                  name="idCardNo"
                  rules={[
                    { required: true, message: "请输入身份证号" },
                    {
                      pattern:
                        /^(?:[1-9]\d{5})(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]$/,
                      message: "身份证号不合法",
                    },
                  ]}
                >
                  <Input maxLength={18} placeholder="请输入身份证号" />
                </Form.Item>
                <Form.Item
                  label="性别"
                  name="sex"
                  rules={[{ required: true, message: "请选择性别" }]}
                >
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
              </>
            ) : null}
          </ConfirmDealSection>
          <ConfirmDealSection
            title="成交配置"
            description={
              selectedChannelId
                ? "先选站点、产品和渠道，再调整培训费金额。"
                : "先选站点和产品后，可选择创建合同，也可以直接支付。"
            }
            hidden={currentStep !== 1}
          >
            <Form.Item
              className="md:col-span-2"
              label="成交站点"
              name="siteId"
              rules={[{ required: true, message: "请选择成交站点" }]}
            >
              <Select
                showSearch
                placeholder="请选择成交站点"
                options={siteOptions.map((item) => ({
                  value: item.id,
                  label: `${item.siteName}${item.companyName ? ` / ${item.companyName}` : ""}`,
                }))}
              />
            </Form.Item>
            <Form.Item
              className="md:col-span-2"
              label="产品套餐"
              name="productId"
              rules={[{ required: true, message: "请选择产品套餐" }]}
            >
              <Select
                searchMode="local"
                placeholder="请选择已上架产品套餐"
                onChange={(productId: number) => {
                  form.setFieldValue("supplierProductPriceId", undefined);
                  fetchSystemSupplierProductPriceOptions({
                    productId,
                    page: 1,
                    pageSize: 20,
                  })
                    .then((response) => setSupplierPriceOptions(response.items))
                    .catch(() => setSupplierPriceOptions([]));
                  form.validateFields(["channelId"]).catch(() => undefined);
                }}
                options={filteredProductOptions.map((item) => ({
                  value: item.id,
                  label: `${item.productName}（${item.productCode}）`,
                }))}
              />
            </Form.Item>
            <Form.Item
              className="md:col-span-2"
              label="成交渠道"
              name="channelId"
            >
              <Select
                allowClear
                showSearch
                disabled={!selectedProductId}
                placeholder="请选择本次成交渠道"
                onChange={() => {
                  form.setFieldsValue({
                    businessSubjectId: undefined,
                    fundLedgerId: undefined,
                  });
                  setSelectedFundLedger(null);
                }}
                notFoundContent={
                  selectedProductId
                    ? "当前产品套餐暂无可用成交渠道"
                    : "暂无可用成交渠道"
                }
                options={availableChannelOptions.map((item) => ({
                  value: item.value,
                  label: item.label,
                }))}
              />
            </Form.Item>
            {shouldShowChannelPriceHint ? (
              <div className="md:col-span-2 text-xs text-amber-600">
                渠道下暂无对应产品底价。
              </div>
            ) : null}
            <Form.Item
              className="md:col-span-2"
              label="供应商产品"
              name="supplierProductPriceId"
            >
              <Select
                allowClear
                showSearch
                placeholder="不外包时可不选择"
                onSearch={(keyword) => {
                  fetchSystemSupplierProductPriceOptions({
                    keyword,
                    productId: selectedProductId,
                    page: 1,
                    pageSize: 20,
                  })
                    .then((response) => setSupplierPriceOptions(response.items))
                    .catch(() => setSupplierPriceOptions([]));
                }}
                options={supplierPriceOptions.map((item) => ({
                  value: item.id,
                  label: `${item.supplierName} / ${item.productNameSnapshot || "产品"} / ${formatCurrency(item.supplyPrice)}${item.priceUnit ? `/${item.priceUnit}` : ""}`,
                }))}
              />
            </Form.Item>
            {selectedSupplierPrice ? (
              <div className="md:col-span-2 text-xs text-slate-500">
                供应价格：{formatCurrency(selectedSupplierPrice.supplyPrice)}
                {selectedSupplierPrice.priceUnit
                  ? ` / ${selectedSupplierPrice.priceUnit}`
                  : ""}
                ，订单生效后将自动生成供应商支出。
              </div>
            ) : null}
            {!selectedChannelId ? (
              <Form.Item
                className="md:col-span-2"
                label="合同模板"
                name="contractTemplateId"
              >
                <Select
                  allowClear
                  showSearch
                  placeholder="不创建合同可不选"
                  options={templateOptions.map((item) => ({
                    value: item.id,
                    label: item.name,
                  }))}
                />
              </Form.Item>
            ) : null}
            {selectedProduct ? (
              <div className="md:col-span-2 rounded-[8px] border border-blue-100 bg-blue-50/70 px-3 py-3 text-xs text-slate-600">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800">
                    {selectedProduct.productName}
                  </span>
                  <span className="font-semibold text-blue-700">
                    {selectedProduct.productCode}
                  </span>
                </div>
                <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1">
                  <span>证书：{selectedProduct.certificateName || "-"}</span>
                  <span>
                    套餐价格：
                    {selectedProduct.isAgreementPrice
                      ? "协议价"
                      : `¥${selectedProduct.salePrice ?? 0}`}
                  </span>
                  <span>底价：{formatCurrency(effectiveProductBasePrice)}</span>
                  <span>状态：已上架</span>
                </div>
              </div>
            ) : null}
            {selectedProduct ? (
              <div className="md:col-span-2 overflow-hidden rounded-[8px] border border-slate-200 bg-white">
                <Form.Item
                  hidden
                  name="amount"
                  rules={[{ required: true, message: "成交金额不能为空" }]}
                >
                  <InputNumber />
                </Form.Item>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-slate-900">
                      本次缴费项目
                    </div>
                    <div className="mt-1 text-xs text-slate-500">
                      培训费可修改金额，其他费用为固定项。
                    </div>
                  </div>
                  <div className="flex items-baseline gap-2 rounded-[8px] bg-emerald-50 px-3 py-2">
                    <span className="text-xs font-medium text-emerald-700">
                      合计
                    </span>
                    <span className="text-base font-semibold text-emerald-700">
                      {formatCurrency(selectedFeeTotal)}
                    </span>
                  </div>
                </div>
                <div className="grid grid-cols-1 items-center gap-3 border-b border-slate-100 bg-slate-50/70 px-4 py-3 text-sm sm:grid-cols-[minmax(0,1fr)_180px]">
                  <div className="flex min-w-0 items-center gap-3">
                    <Checkbox checked disabled />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-slate-900">
                        {trainingFeeLabel}
                      </div>
                      <div className="mt-0.5 text-xs text-blue-600">
                        默认包含，可修改金额
                      </div>
                    </div>
                  </div>
                  <Form.Item
                    name="trainingFeeAmount"
                    className="mb-0"
                    rules={[
                      { required: true, message: "请输入培训费金额" },
                      {
                        validator: async (_rule, value) => {
                          if (value === undefined || value === null) return;
                          if (Number(value) <= 0)
                            throw new Error("培训费金额必须大于0");
                        },
                      },
                    ]}
                  >
                    <InputNumber
                      min={0.01}
                      precision={2}
                      className="w-full text-right"
                      placeholder="培训费金额"
                    />
                  </Form.Item>
                  {shouldShowApprovalHint ? (
                    <div className="sm:col-span-2 rounded-[8px] border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
                      培训费低于底价将会发起审批；如审批被驳回，订单会自动退款。
                    </div>
                  ) : null}
                </div>
                <Form.Item name="selectedFeeComponentIds" className="mb-0">
                  <Checkbox.Group className="w-full">
                    <div className="divide-y divide-slate-100">
                      {optionalFeeComponents.map((item) => (
                        <div
                          key={item.id}
                          className="grid grid-cols-1 items-center gap-2 px-4 py-3 text-sm transition hover:bg-blue-50/40 sm:grid-cols-[minmax(0,1fr)_180px] sm:gap-3"
                        >
                          <div className="flex min-w-0 items-center gap-3">
                            <Checkbox value={item.id} />
                            <div className="min-w-0">
                              <div className="truncate font-medium text-slate-800">
                                {item.componentName}
                              </div>
                              <div className="mt-0.5 text-xs text-slate-400">
                                固定费用，可取消
                              </div>
                            </div>
                          </div>
                          <span className="pl-8 text-left font-semibold text-slate-700 sm:pl-0 sm:text-right">
                            {formatCurrency(Number(item.amount || 0))}
                          </span>
                        </div>
                      ))}
                    </div>
                  </Checkbox.Group>
                </Form.Item>
              </div>
            ) : null}
            {!isFreeService ? (
              <div className="md:col-span-2 rounded-[8px] border border-slate-100 bg-white px-3 py-3">
                <Form.Item
                  name="depositEnabled"
                  valuePropName="checked"
                  className="mb-2"
                >
                  <Checkbox>支付定金</Checkbox>
                </Form.Item>
                {selectedDepositEnabled ? (
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                    <Form.Item
                      label="定金金额"
                      name="depositAmount"
                      rules={[
                        { required: true, message: "请输入定金金额" },
                        {
                          validator: async (_rule, value) => {
                            if (value === undefined || value === null) return;
                            if (Number(value) <= 0)
                              throw new Error("定金金额必须大于0");
                            if (
                              dealAmount !== undefined &&
                              Number(value) >= Number(dealAmount)
                            )
                              throw new Error("定金金额必须小于成交金额");
                          },
                        },
                      ]}
                    >
                      <InputNumber
                        min={0.01}
                        precision={2}
                        className="w-full"
                        placeholder="请输入定金金额"
                      />
                    </Form.Item>
                    <div className="text-xs text-slate-600">
                      <div>尾款金额：{formatCurrency(balanceAmount)}</div>
                      <div className="mt-1 text-amber-600">
                        定金支付完成后订单仍不生效，尾款付清后才会生效。
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
            {selectedChannelId &&
            selectedProductId &&
            selectedChannelBasePrice !== undefined &&
            !isFreeService ? (
              <div className="mb-0 rounded-[8px] border border-emerald-100 bg-emerald-50/70 px-3 py-3 text-xs text-slate-600 md:col-span-2">
                <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
                  <span>
                    渠道底价：{formatCurrency(Number(selectedChannelBasePrice))}
                  </span>
                  <span className="font-semibold text-emerald-700">
                    预计返费：{formatCurrency(rebatePreview)}
                  </span>
                </div>
              </div>
            ) : null}
          </ConfirmDealSection>
          <ConfirmDealSection
            title="支付与审批"
            description="按成交方式选择支付、流水和先服务后收费等审批条件。"
            hidden={currentStep !== 2}
          >
            <Form.Item
              className="md:col-span-2"
              label="支付方式"
              name="dealPayMethod"
              rules={[{ required: true, message: "请选择支付方式" }]}
            >
              <Select
                searchMode="off"
                placeholder="请选择支付方式"
                options={dealPayMethodOptions()}
              />
            </Form.Item>
            {effectiveDealPayMethod === "ONLINE" ? (
              <Form.Item
                className="md:col-span-2"
                label="支付主体"
                name="businessSubjectId"
                rules={[{ required: true, message: "请选择支付主体" }]}
              >
                <Select
                  showSearch
                  placeholder="请选择在线支付主体"
                  disabled={paymentBusinessSubjects.length === 0}
                  notFoundContent="暂无已配置在线支付的主体"
                  options={paymentBusinessSubjects.map((item) => ({
                    value: item.id,
                    label: item.isDefault
                      ? `${item.subjectName}（默认）`
                      : item.subjectName,
                  }))}
                />
              </Form.Item>
            ) : null}
            {shouldUseLedgerPayment ? (
              <Alert
                className="md:col-span-2"
                type="info"
                showIcon
                message="扫码支付和对公转账按支付主体搜索对应类型的收款流水，可先不关联流水，成交后可在订单详情或列表中继续关联。"
              />
            ) : null}
            {shouldUseLedgerPayment ? (
              <Form.Item
                className="md:col-span-2"
                label="支付主体"
                name="businessSubjectId"
                rules={
                  shouldUseLedgerPayment
                    ? [{ required: true, message: "请选择支付主体" }]
                    : []
                }
              >
                <Select
                  showSearch
                  placeholder={effectiveDealPayMethod === "SCAN_PAY" ? "请选择扫码支付主体" : "请选择对公转账支付主体"}
                  disabled={businessSubjects.length === 0}
                  notFoundContent="暂无启用中的支付主体"
                  onChange={() => {
                    form.setFieldsValue({ fundLedgerId: undefined });
                    setSelectedFundLedger(null);
                  }}
                  options={businessSubjects.map((item) => ({
                    value: item.id,
                    label: item.isDefault
                      ? `${item.subjectName}（默认）`
                      : item.subjectName,
                  }))}
                />
              </Form.Item>
            ) : null}
            <Form.Item name="fundLedgerId" hidden>
              <InputNumber />
            </Form.Item>
            {shouldUseLedgerPayment &&
            selectedBusinessSubjectId &&
            !selectedServiceFirst ? (
              <>
                <div className="md:col-span-2">
                  <div className="mb-2 text-sm font-medium text-slate-700">
                    关联收款流水（可选）
                  </div>
                  <FundLedgerExactSearch
                    value={selectedFundLedger}
                    onChange={(ledger) => {
                      setSelectedFundLedger(ledger);
                      form.setFieldValue("fundLedgerId", ledger?.id);
                      if (ledger) {
                        form.setFieldsValue({
                          serviceFirst: false,
                          serviceFirstReason: undefined,
                          serviceFirstAttachmentFiles: [],
                        });
                      }
                    }}
                    loadLedgers={loadFundLedgers}
                    minUnsettledAmount={fundLedgerMatchAmount}
                    emptyDescription="请输入完整流水号后搜索可关联收款流水"
                  />
                </div>
                {selectedFundLedger ? (
                  <div className="md:col-span-2 rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3 text-xs text-slate-600">
                    <div className="flex flex-wrap gap-x-5 gap-y-1">
                      <span>
                        流水金额：{formatCurrency(selectedFundLedger.amount)}
                      </span>
                      <span>
                        已匹配：
                        {formatCurrency(selectedFundLedger.settledAmount)}
                      </span>
                      <span className="font-semibold text-emerald-700">
                        剩余可匹配：
                        {formatCurrency(selectedFundLedger.unsettledAmount)}
                      </span>
                      <span className="font-semibold text-slate-800">
                        {fundLedgerMatchAmountLabel}：
                        {formatCurrency(fundLedgerMatchAmount)}
                      </span>
                      <span>
                        {selectedFundLedger.channelName ||
                          (selectedFundLedger.channelId
                            ? `渠道 #${selectedFundLedger.channelId}`
                            : "未关联渠道")}
                      </span>
                      <span className="text-slate-500">
                        关联后将直接同步订单收款状态
                      </span>
                      {selectedChannel?.channelType === "B_CONTRACT" ? (
                        <span className="text-blue-700">
                          该流水会同步展示到对应企业合同收款记录
                        </span>
                      ) : null}
                    </div>
                    {Number(selectedFundLedger.unsettledAmount || 0) <
                    fundLedgerMatchAmount ? (
                      <div className="mt-2 text-xs font-medium text-red-600">
                        流水剩余可匹配金额不足，请选择金额不小于
                        {formatCurrency(fundLedgerMatchAmount)}
                        的收款流水。
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </>
            ) : null}
            {selectedDealPayMethod === "FREE_SERVICE" ? (
              <Alert
                className="md:col-span-2"
                type="info"
                showIcon
                message="免费服务订单创建后成交金额为 0，并自动发起免费服务审批。"
              />
            ) : null}
            {!isFreeService && !selectedFundLedgerId ? (
              <>
                <Form.Item
                  className="md:col-span-2 mb-0"
                  name="serviceFirst"
                  valuePropName="checked"
                >
                  <Checkbox>先服务后收费</Checkbox>
                </Form.Item>
                {selectedServiceFirst ? (
                  <>
                    <Alert
                      className="md:col-span-2"
                      type="info"
                      showIcon
                      message="订单提交后将发起先服务后收费审批，审批通过后订单未支付也会生效，并同步生成应收账款。"
                    />
                    <Form.Item
                      className="md:col-span-2"
                      label="申请原因"
                      name="serviceFirstReason"
                      rules={[
                        {
                          required: true,
                          message: "请输入先服务后收费申请原因",
                        },
                        { max: 1000, message: "申请原因不能超过 1000 个字符" },
                      ]}
                    >
                      <Input.TextArea
                        rows={3}
                        placeholder="请输入先服务后收费申请原因"
                      />
                    </Form.Item>
                    <Form.Item
                      className="md:col-span-2"
                      label="申请附件"
                      name="serviceFirstAttachmentFiles"
                    >
                      <FileUploader
                        bizType="crm/c-deal/service-first"
                        maxCount={10}
                        buttonText="上传申请附件"
                        accept=".jpg,.jpeg,.png,.pdf,.doc,.docx,.xls,.xlsx"
                        visibility="PRIVATE"
                      />
                    </Form.Item>
                  </>
                ) : null}
              </>
            ) : null}
            {!selectedChannelId ? (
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
            ) : null}
            <Form.Item
              className="md:col-span-2"
              label="备注"
              name="remark"
              tooltip="填写对应的编码，合场的填写具体合场的时间和周期"
              rules={[
                { required: true, whitespace: true, message: "请填写备注" },
                { max: 1000, message: "备注不能超过 1000 个字符" },
              ]}
            >
              <Input.TextArea
                rows={3}
                placeholder="请填写对应的编码；合场请填写具体合场的时间和周期"
              />
            </Form.Item>
          </ConfirmDealSection>
        </div>
      </Form>
    </Modal>
  );
}
