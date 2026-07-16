import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  Avatar,
  Button,
  Input,
  Modal,
  Skeleton,
  Tooltip,
  message,
  type TableColumnsType,
} from "antd";
import { EyeOutlined } from "@ant-design/icons";
import {
  ArrowRight,
  Check,
  Clock3,
  Download,
  Hourglass,
  Printer,
  X,
} from "lucide-react";
import {
  approveApprovalTask,
  fetchApprovalInstanceDetail,
  rejectApprovalTask,
  type ApprovalCcItem,
  type ApprovalInstanceItem,
  type ApprovalTaskItem,
  type ApprovalTimelineItem,
} from "@/api/approval";
import {
  fetchCOrderStudentReplacementApplicationDetail,
  type COrderStudentReplacementApplicationDetail,
  type COrderItem,
} from "@/api/crm";
import { buildApprovalSnapshotDisplayItems } from "@/components/approval/approvalSnapshot";
import { getApprovalBizTypeLabel } from "@/components/approval/approvalBizTypes";
import {
  downloadApprovalInstance,
  printApprovalInstance,
} from "@/components/approval/approvalPrint";
import FilePreviewModal from "@/components/FilePreviewModal";
import useAuth from "@/components/auth/useAuth";
import DataTable from "@/components/DataTable";
import { formatCurrency } from "@/components/crm/crmShared";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { FEE_COMPONENT_TYPE_LABELS } from "@/constants/product";
import { formatDateTime } from "@/utils/date";
import type { FileAsset } from "@/api/storage";
import "./index.css";

type ApprovalDetailDrawerProps = {
  open: boolean;
  instanceId?: number;
  onClose: () => void;
  onActionSuccess?: () => void | Promise<void>;
  onCancelInstance?: (instance: ApprovalInstanceItem) => void | Promise<void>;
  canCancelInstance?: (instance: ApprovalInstanceItem) => boolean;
};

type ApprovalDetailData = {
  instance: ApprovalInstanceItem;
  tasks: ApprovalTaskItem[];
  logs: ApprovalTimelineItem[];
  ccRecords: ApprovalCcItem[];
};

type ChannelProductPriceSnapshot = {
  sort?: number;
  productId?: number;
  productCode?: string;
  productName?: string;
  productNameSnapshot?: string;
  productPrice?: number;
  basePrice?: number;
  rebateAmount?: number;
};

type COrderApprovalSnapshotItem = {
  orderId?: number;
  orderNo?: string;
  studentName?: string;
  phone?: string;
  idCardNo?: string;
  productName?: string;
  amount?: number;
  trainingFeeAmount?: number;
  appraisalFeeAmount?: number;
  dealPayMethod?: string;
  channelName?: string;
  approvalBasePrice?: number;
  productBasePrice?: number;
  productSalePrice?: number;
  channelBasePrice?: number;
  applicationReason?: string;
  serviceFirstReason?: string;
  serviceFirstAttachmentFiles?: FileAsset[];
};

type ContractProductSnapshotItem = {
  productName?: string;
  productNameSnapshot?: string;
  productPrice?: number;
  contractPrice?: number;
  channelBasePrice?: number;
  remark?: string;
};

type RebateSnapshotOrderItem = {
  orderNo?: string;
  studentId?: number;
  student_id?: number;
  studentName?: string;
  phone?: string;
  productName?: string;
  channelName?: string;
  orderAmount?: number;
  baseAmount?: number;
  rebateAmount?: number;
  invoiceFiles?: FileAsset[];
  transferScreenshotFiles?: FileAsset[];
};

type RebateSnapshotInvoiceItem = FileAsset;
type ApprovalSnapshotFileItem = FileAsset;

type SupplierExpenseSnapshotItem = {
  orderNo?: string;
  order_no?: string;
  studentId?: number;
  student_id?: number;
  studentName?: string;
  gender?: string;
  idCardNo?: string;
  phone?: string;
  productName?: string;
  supplierName?: string;
  payeeAccountText?: string;
  groupKey?: string;
  groupTotal?: number;
  defaultPayableAmount?: number;
  actualPayableAmount?: number;
};

type AppraisalFeeSnapshotItem = {
  sourceType?: string;
  source_type?: string;
  orderNo?: string;
  order_no?: string;
  studentId?: number;
  student_id?: number;
  studentName?: string;
  student_name?: string;
  idCardNo?: string;
  id_card_no?: string;
  phone?: string;
  certificateName?: string;
  certificate_name?: string;
  feeAmount?: number;
  fee_amount?: number;
  payoutRoundNo?: number;
  payout_round_no?: number;
  examSite?: string;
  exam_site?: string;
  advancePaymentId?: number;
  advance_payment_id?: number;
};

type ProductChangeFeeDiffItem = {
  componentCode?: string;
  component_code?: string;
  componentName?: string;
  component_name?: string;
  componentType?: string;
  component_type?: string;
  sourceAmount?: number;
  source_amount?: number;
  targetAmount?: number;
  target_amount?: number;
  diffAmount?: number;
  diff_amount?: number;
  revenueIncluded?: boolean;
  revenue_included?: boolean;
  commissionIncluded?: boolean;
  commission_included?: boolean;
  refundable?: boolean;
  payableRequired?: boolean;
  payable_required?: boolean;
};

type InvoiceSnapshotItem = {
  itemType?: string;
  orderNo?: string;
  ledgerNo?: string;
  ledgerAmount?: number;
  channelName?: string;
  counterpartyName?: string;
  occurredAt?: string;
  studentId?: number;
  student_id?: number;
  studentName?: string;
  phone?: string;
  productName?: string;
  receivedAmount?: number;
  issuedAmount?: number;
  approvingAmount?: number;
  availableAmount?: number;
  requestedAmount?: number;
  remark?: string;
};

type StudentChangeDiffItem = {
  field?: string;
  fieldName?: string;
  field_name?: string;
  oldValue?: string;
  old_value?: string;
  newValue?: string;
  new_value?: string;
};

const channelProductPriceColumns: TableColumnsType<ChannelProductPriceSnapshot> =
  [
    {
      title: "产品",
      dataIndex: "productName",
      width: 220,
      render: (_, record) =>
        record.productName || record.productNameSnapshot || "-",
    },
    {
      title: "产品编码",
      dataIndex: "productCode",
      width: 140,
      render: (value?: string) => value || "-",
    },
    {
      title: "产品价格",
      dataIndex: "productPrice",
      width: 120,
      render: (value?: number) =>
        value === null || value === undefined ? "-" : formatCurrency(value),
    },
    {
      title: "底价",
      dataIndex: "basePrice",
      width: 120,
      render: (value?: number) =>
        value === null || value === undefined ? "-" : formatCurrency(value),
    },
    {
      title: "返费金额",
      dataIndex: "rebateAmount",
      width: 120,
      render: (value?: number) =>
        value === null || value === undefined ? "-" : formatCurrency(value),
    },
  ];

function isChannelProductPriceSnapshotList(
  value: unknown,
): value is ChannelProductPriceSnapshot[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("basePrice" in item ||
          "productName" in item ||
          "productNameSnapshot" in item),
    )
  );
}

function isFinanceRebateApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "finance_rebate";
}

function isFinanceRefundApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "finance_refund";
}

function isFinanceSupplierExpenseApproval(
  instance?: ApprovalInstanceItem | null,
) {
  return instance?.bizType === "finance_supplier_expense";
}

function isFinanceAppraisalFeeApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "finance_appraisal_fee";
}

function isProductChangeApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "crm_c_order_product_change";
}

function isOrderStudentReplacementApproval(
  instance?: ApprovalInstanceItem | null,
) {
  return instance?.bizType === "crm_c_order_student_replacement";
}

function isCOrderApprovalItemList(
  value: unknown,
): value is COrderApprovalSnapshotItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("orderNo" in item || "order_no" in item || "orderId" in item),
    )
  );
}

function isRebateItemList(value: unknown): value is RebateSnapshotOrderItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("orderNo" in item || "order_no" in item),
    )
  );
}

function isFileAssetList(value: unknown): value is RebateSnapshotInvoiceItem[] {
  return (
    Array.isArray(value) &&
    value.every((item) => item && typeof item === "object")
  );
}

function isSupplierExpenseItemList(
  value: unknown,
): value is SupplierExpenseSnapshotItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("orderNo" in item || "order_no" in item),
    )
  );
}

function isAppraisalFeeItemList(
  value: unknown,
): value is AppraisalFeeSnapshotItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("orderNo" in item ||
          "order_no" in item ||
          "feeAmount" in item ||
          "fee_amount" in item),
    )
  );
}

function isProductChangeFeeDiffItemList(
  value: unknown,
): value is ProductChangeFeeDiffItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("diffAmount" in item ||
          "diff_amount" in item ||
          "sourceAmount" in item ||
          "source_amount" in item ||
          "targetAmount" in item ||
          "target_amount" in item),
    )
  );
}

function isInvoiceItemList(value: unknown): value is InvoiceSnapshotItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("requestedAmount" in item || "orderNo" in item || "ledgerNo" in item),
    )
  );
}

function isFinanceInvoiceApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "finance_invoice";
}

function isCrmContractApproval(instance?: ApprovalInstanceItem | null) {
  return instance?.bizType === "crm_contract";
}

function isContractProductList(
  value: unknown,
): value is ContractProductSnapshotItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("productNameSnapshot" in item ||
          "contractPrice" in item ||
          "channelBasePrice" in item),
    )
  );
}

function isStudentChangeApproval(instance?: ApprovalInstanceItem | null) {
  return (
    instance?.bizType === "education_student_basic_change" ||
    instance?.bizType === "education_student_replacement"
  );
}

function isStudentChangeDiffItemList(
  value: unknown,
): value is StudentChangeDiffItem[] {
  return (
    Array.isArray(value) &&
    value.some(
      (item) =>
        item &&
        typeof item === "object" &&
        ("fieldName" in item ||
          "field_name" in item ||
          "oldValue" in item ||
          "newValue" in item),
    )
  );
}

function appraisalFeeSourceLabel(value?: string) {
  if (value === "ADVANCE_PAYMENT") return "代缴单据";
  if (value === "ORDER_FEE_ITEM") return "订单费用";
  return value || "-";
}

function feeComponentTypeLabel(value?: string) {
  if (!value) return "-";
  return (
    FEE_COMPONENT_TYPE_LABELS[
      value as keyof typeof FEE_COMPONENT_TYPE_LABELS
    ] || value
  );
}

function boolText(value?: boolean) {
  return value ? "是" : "否";
}

function diffTextClass(value?: number) {
  if (value === undefined || value === null) return "text-slate-500";
  if (value > 0) return "text-emerald-600";
  if (value < 0) return "text-rose-600";
  return "text-slate-700";
}

function approvalBizTypeLabel(
  bizType?: string | null,
  bizTypeLabel?: string | null,
) {
  return bizTypeLabel || getApprovalBizTypeLabel(bizType);
}

function chunkApprovalSnapshotItems(
  items: Array<{ key: string; label: string; value: ReactNode }>,
) {
  const rows = [];
  for (let index = 0; index < items.length; index += 2) {
    rows.push([items[index] || null, items[index + 1] || null]);
  }
  return rows;
}

function snapshotValue(
  snapshot: Record<string, unknown> | undefined,
  key: string,
  fallbackKey?: string,
) {
  if (!snapshot) return undefined;
  return snapshot[key] ?? (fallbackKey ? snapshot[fallbackKey] : undefined);
}

function snapshotNumber(
  snapshot: Record<string, unknown> | undefined,
  key: string,
  fallbackKey?: string,
) {
  const value = snapshotValue(snapshot, key, fallbackKey);
  const numberValue = Number(value ?? 0);
  return Number.isFinite(numberValue) ? numberValue : 0;
}

function snapshotText(
  snapshot: Record<string, unknown> | undefined,
  key: string,
  fallbackKey?: string,
) {
  const value = snapshotValue(snapshot, key, fallbackKey);
  if (value === null || value === undefined || value === "") return "-";
  return String(value);
}

function ApprovalInfoLine({
  label,
  value,
  strong = false,
  tone,
  className = "",
}: {
  label: string;
  value: ReactNode;
  strong?: boolean;
  tone?: "payment" | "refund";
  className?: string;
}) {
  const toneClass =
    tone === "payment"
      ? "text-emerald-600"
      : tone === "refund"
        ? "text-rose-600"
        : "text-slate-900";
  return (
    <div
      className={`flex min-h-[24px] items-center justify-between gap-3 text-sm ${className}`}
    >
      <span className="shrink-0 text-slate-500">{label}</span>
      <span
        className={`min-w-0 text-right ${strong ? "font-semibold" : ""} ${toneClass}`}
      >
        {value}
      </span>
    </div>
  );
}

function textValue(value: unknown, fallback = "-") {
  if (value === null || value === undefined || value === "") return fallback;
  return String(value);
}

function objectValue(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function ReplacementField({
  label,
  value,
  className = "",
}: {
  label: string;
  value: ReactNode;
  className?: string;
}) {
  return (
    <div className={`min-w-0 ${className}`}>
      <div className="text-[12px] leading-5 text-[#6b7a99]">{label}</div>
      <div className="mt-0.5 min-w-0 break-words text-[14px] font-semibold leading-6 text-[#101828]">
        {value || "-"}
      </div>
    </div>
  );
}

function ReplacementOrderCard({
  title,
  badge,
  tone,
  orderNo,
  student,
  phone,
  idCardNo,
  studentId,
  studentClickable = true,
  studentHint,
  productName,
  channelName,
  amount,
  orderStatus,
}: {
  title: string;
  badge: string;
  tone: "source" | "target";
  orderNo: ReactNode;
  student: string;
  phone?: string;
  idCardNo?: string;
  studentId?: number;
  studentClickable?: boolean;
  studentHint?: string;
  productName: ReactNode;
  channelName: ReactNode;
  amount: ReactNode;
  orderStatus: ReactNode;
}) {
  const toneClass =
    tone === "source"
      ? "border-[#fed7aa] bg-[#fff7ed] text-[#c2410c]"
      : "border-[#bfdbfe] bg-[#eff6ff] text-[#1d4ed8]";
  return (
    <div className={`rounded-[8px] border px-4 py-4 ${toneClass}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[13px] font-semibold leading-5">{badge}</div>
          <div className="mt-1 text-[18px] font-semibold leading-7 text-[#101828]">
            {title}
          </div>
        </div>
        <Tooltip title="订单号">
          <div className="rounded-[4px] bg-white/80 px-3 py-1 text-[13px] font-semibold shadow-sm">
            {orderNo}
          </div>
        </Tooltip>
      </div>
      <div className="mt-4 grid grid-cols-1 gap-x-5 gap-y-3 border-t border-white/70 pt-4 md:grid-cols-2">
        <ReplacementField
          label="学员"
          value={
            studentClickable ? (
              <StudentProfilePopover
                studentId={studentId}
                name={student}
                phone={phone}
              />
            ) : (
              <span className="inline-flex flex-wrap items-center gap-2">
                <span>{student || "-"}</span>
                {studentHint ? (
                  <span className="rounded-[4px] border border-[#bfdbfe] bg-[#eff6ff] px-1.5 py-0.5 text-[12px] font-medium leading-4 text-[#1d4ed8]">
                    {studentHint}
                  </span>
                ) : null}
              </span>
            )
          }
        />
        <ReplacementField label="手机号" value={phone || "-"} />
        <ReplacementField label="身份证号" value={idCardNo || "-"} />
        <ReplacementField label="订单状态" value={orderStatus} />
        <ReplacementField
          label="报名项目"
          value={productName}
          className="md:col-span-2"
        />
        <ReplacementField label="成交渠道" value={channelName} />
        <ReplacementField label="订单金额" value={amount} />
      </div>
    </div>
  );
}

function ApprovalSectionHeader({ title }: { title: string }) {
  return (
    <div className="flex items-center gap-3">
      <span className="h-[22px] w-1 rounded-full bg-[#1677ff]" />
      <h3 className="text-[16px] font-semibold leading-6 text-[#101828]">
        {title}
      </h3>
    </div>
  );
}

function ApprovalHeaderMetric({
  label,
  value,
  icon,
  tone,
  plainIcon = false,
}: {
  label: string;
  value: ReactNode;
  icon: ReactNode;
  tone: "sky" | "emerald" | "amber";
  plainIcon?: boolean;
}) {
  const toneClass =
    tone === "emerald"
      ? "bg-[#e9f9f0] text-[#18b46b] ring-[#c9f0dc]"
      : tone === "amber"
        ? "bg-[#fff6e8] text-[#f39a23] ring-[#ffe4b7]"
        : "bg-[#eaf3ff] text-[#1677ff] ring-[#cfe2ff]";
  return (
    <div className="flex min-w-0 items-center gap-4">
      <div
        className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${plainIcon ? "" : `ring-1 ${toneClass}`}`}
      >
        {icon}
      </div>
      <div className="min-w-0">
        <div className="text-[13px] font-medium leading-5 text-[#6b7a99]">
          {label}
        </div>
        <div className="min-w-0 whitespace-nowrap text-[14px] font-medium leading-6 text-[#101828]">
          {value}
        </div>
      </div>
    </div>
  );
}

function formatApprovalDuration(startAt?: string, endAt?: string) {
  if (!startAt) {
    return "-";
  }
  const startTime = Date.parse(startAt);
  const endTime = Date.parse(endAt || new Date().toISOString());
  if (
    !Number.isFinite(startTime) ||
    !Number.isFinite(endTime) ||
    endTime < startTime
  ) {
    return "-";
  }
  const totalMinutes = Math.max(1, Math.round((endTime - startTime) / 60000));
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `${hours}小时${minutes}分钟` : `${minutes}分钟`;
}

function isApprovedTaskStatus(status: string) {
  return status === "APPROVED" || status === "SKIPPED";
}

function approvalTaskStatusLabel(status: string, isCurrent = false) {
  if (isCurrent && status === "PENDING") {
    return "当前节点";
  }
  const map: Record<string, string> = {
    APPROVED: "已通过",
    REJECTED: "已驳回",
    PENDING: "待审批",
    TRANSFERRED: "已转交",
    CANCELED: "已撤回",
    SKIPPED: "已跳过",
  };
  return map[status] || status || "-";
}

function ProductChangeResultSummary({
  label,
  amount,
  tone,
}: {
  label: string;
  amount: number;
  tone: "payment" | "refund" | "flat";
}) {
  const toneClass =
    tone === "payment"
      ? "text-emerald-600"
      : tone === "refund"
        ? "text-rose-600"
        : "text-slate-900";
  return (
    <div className="flex shrink-0 items-baseline gap-3">
      <span className="text-xs font-semibold text-slate-500">{label}</span>
      <span className={`text-xl font-semibold ${toneClass}`}>
        {formatCurrency(amount)}
      </span>
    </div>
  );
}

function ProductChangeCompareRow({
  label,
  source,
  target,
  targetTone,
  strong = false,
}: {
  label: string;
  source: ReactNode;
  target: ReactNode;
  targetTone?: "payment" | "refund" | "target";
  strong?: boolean;
}) {
  const toneClass =
    targetTone === "payment"
      ? "text-emerald-600"
      : targetTone === "refund"
        ? "text-rose-600"
        : targetTone === "target"
          ? "text-blue-700"
          : "text-slate-900";
  return (
    <div className="grid grid-cols-1 gap-2 border-b border-slate-100 py-3 text-sm md:grid-cols-[96px_minmax(0,1fr)_minmax(0,1fr)] md:gap-6">
      <div className="text-slate-400">{label}</div>
      <div
        className={`${strong ? "font-semibold" : ""} min-w-0 break-words text-slate-900`}
      >
        {source}
      </div>
      <div
        className={`${strong ? "font-semibold" : ""} min-w-0 break-words ${toneClass}`}
      >
        {target}
      </div>
    </div>
  );
}

function ApprovalProcessNode({
  task,
  index,
  isCurrent,
  isLast,
}: {
  task: ApprovalTaskItem;
  index: number;
  isCurrent: boolean;
  isLast: boolean;
}) {
  const approved = isApprovedTaskStatus(task.status);
  const statusTone = approved
    ? "done"
    : task.status === "REJECTED"
      ? "danger"
      : isCurrent
        ? "current"
        : "pending";
  const avatarBg =
    statusTone === "done"
      ? "text-white bg-emerald-500"
      : statusTone === "current"
        ? "border-blue-600 text-blue-600"
        : statusTone === "danger"
          ? "text-white bg-rose-500"
          : "border-slate-400 text-slate-400";
  const badgeClass =
    statusTone === "done"
      ? "bg-emerald-50 text-emerald-600"
      : statusTone === "current"
        ? "bg-blue-50 text-blue-600"
        : statusTone === "danger"
          ? "bg-rose-50 text-rose-600"
          : "bg-slate-100 text-slate-500";
  const avatarContent = approved ? (
    <Check className="h-4 w-4" />
  ) : task.status === "REJECTED" ? (
    <X className="h-4 w-4" />
  ) : (
    <span className="text-[13px] font-semibold">{index}</span>
  );
  const assigneeName = task.assigneeName || (task.previewOnly ? "待确认" : "-");

  return (
    <div className="flex shrink-0 items-start gap-3">
      <div className="flex w-[166px] min-w-0 flex-col">
        <div className="flex min-w-0 items-start gap-3">
          <div
            className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2  ${avatarBg}`}
          >
            {avatarContent}
          </div>
          <div>
            <div className="min-w-0 truncate  font-semibold leading-5 text-[#101828]">
              {task.nodeName}
            </div>
            <div className="mt-1.5 min-w-0 truncate  leading-5 text-[#475467]">
              {assigneeName}
              <div
                className={`mt-1 ml-1 inline-flex w-fit rounded-[4px] px-2 py-0.5 text-[12px] font-medium ${badgeClass}`}
              >
                {approvalTaskStatusLabel(task.status, isCurrent)}
              </div>
            </div>
            <div className="mt-1  leading-5 text-[#6b7a99] text-xs">
              {formatDateTime(task.actedAt || task.createdAt)}
            </div>
          </div>
        </div>
      </div>
      {!isLast ? (
        <div className="flex h-8 w-7 shrink-0 items-center justify-center pt-0.5 mr-6">
          <ArrowRight className="h-4 w-4 text-[#b6c0d4]" />
        </div>
      ) : null}
    </div>
  );
}

function ApprovalOpinionTimeline({
  tasks,
  logs,
  currentTaskId,
}: {
  tasks: ApprovalTaskItem[];
  logs: ApprovalTimelineItem[];
  currentTaskId?: number;
}) {
  const logByTaskId = new Map<number, ApprovalTimelineItem[]>();
  logs.forEach((log) => {
    if (!log.taskId) {
      return;
    }
    const list = logByTaskId.get(log.taskId) || [];
    list.push(log);
    logByTaskId.set(log.taskId, list);
  });

  return (
    <div className="space-y-4">
      {tasks.map((task, index) => {
        const isCurrent = task.id === currentTaskId;
        const approved = isApprovedTaskStatus(task.status);
        const logsForTask = logByTaskId.get(task.id) || [];
        const latestLog = logsForTask[logsForTask.length - 1];
        const opinionText =
          latestLog?.comment ||
          (task.status === "CANCELED" && task.actionComment
            ? `撤回原因：${task.actionComment}`
            : task.actionComment) ||
          (task.status === "PENDING"
            ? "待审批"
            : task.status === "CANCELED"
              ? "审批已撤回"
              : approvalTaskStatusLabel(task.status, isCurrent));
        const avatarClass = approved
          ? "border-emerald-500 bg-emerald-50 text-emerald-600"
          : task.status === "REJECTED"
            ? "border-rose-500 bg-rose-50 text-rose-600"
            : isCurrent
              ? "border-blue-500 bg-blue-50 text-blue-600"
              : "border-slate-300 bg-slate-50 text-slate-400";

        return (
          <div key={task.id} className="flex items-start gap-3">
            <div className="flex flex-col items-center">
              <div
                className={`flex h-6 w-6 items-center justify-center rounded-full border-2 ${avatarClass}`}
              >
                {approved ? (
                  <Check className="h-4 w-4" />
                ) : (
                  <span className="text-[12px] font-semibold">{index + 1}</span>
                )}
              </div>
              {index < tasks.length - 1 ? (
                <div className="mt-1 h-full min-h-10 w-px bg-[#9be7bd]" />
              ) : null}
            </div>
            <div className="min-w-0 flex-1 pb-3">
              <div className="flex flex-wrap items-center gap-2">
                <UserProfilePopover
                  userId={task.assigneeId}
                  name={task.assigneeName || task.nodeName}
                  avatar={task.assigneeAvatar}
                  compact
                  fallback={task.nodeName || "-"}
                />
                <span
                  className={`inline-flex rounded-[4px] px-2 py-0.5 text-[12px] font-medium ${approved ? "bg-emerald-50 text-emerald-600" : task.status === "REJECTED" ? "bg-rose-50 text-rose-600" : isCurrent ? "bg-blue-50 text-blue-600" : "bg-slate-100 text-slate-500"}`}
                >
                  {approvalTaskStatusLabel(task.status, isCurrent)}
                </span>
              </div>
              <div className="mt-2 rounded-[6px] bg-[#f4f7fb] px-4 py-2 text-[14px] leading-6 text-[#344054]">
                {opinionText}
              </div>
              <div className="mt-2 text-[13px] leading-5 text-[#6b7a99]">
                {formatDateTime(
                  latestLog?.createdAt || task.actedAt || task.createdAt,
                )}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ApprovalStatusPill({ status }: { status: string }) {
  const label = approvalStatusLabel(status);
  const toneClass =
    status === "APPROVED" ||
    status === "ACTIVE" ||
    status === "PUBLISHED" ||
    status === "READ"
      ? "bg-[#dcf7e8] text-[#17a864]"
      : status === "REJECTED" ||
          status === "CANCELED" ||
          status === "TERMINATED" ||
          status === "SYNC_FAILED"
        ? "bg-[#ffe8e8] text-[#d92d20]"
        : status === "RUNNING" || status === "PENDING" || status === "DRAFT"
          ? "bg-[#fff3db] text-[#d97706]"
          : "bg-slate-100 text-slate-500";
  return (
    <span
      className={`inline-flex items-center rounded-[4px] px-2.5 py-1 text-[13px] font-semibold leading-5 ${toneClass}`}
    >
      {label}
    </span>
  );
}

function approvalStatusLabel(status?: string) {
  const map: Record<string, string> = {
    APPROVED: "已通过",
    REJECTED: "已驳回",
    RUNNING: "审批中",
    PENDING: "待审批",
    CANCELED: "已撤回",
    TERMINATED: "已终止",
    SYNC_FAILED: "同步失败",
  };
  return (status && map[status]) || status || "-";
}

function studentReplacementStatusLabel(status?: string) {
  const map: Record<string, string> = {
    PENDING_APPROVAL: "待审批",
    APPROVING: "审批中",
    APPROVED: "已通过",
    APPLIED: "已生效",
    APPROVAL_REJECTED: "审批驳回",
    APPLY_CONFLICT: "生效冲突",
    CANCELED: "已取消",
  };
  return (status && map[status]) || status || "-";
}

function cOrderStatusLabel(status?: string) {
  const map: Record<string, string> = {
    DRAFT: "草稿",
    PENDING_PAY: "待支付",
    PARTIAL_PAID: "部分支付",
    PAID: "已支付",
    FREE_SERVICE: "免费服务",
    EFFECTIVE_PENDING_PAYMENT: "先服务后收费",
    PENDING_EXTRA_PAYMENT: "产品变更待补款",
    REJECTED: "已驳回",
    CANCELED: "已取消",
    REFUNDING: "退款中",
    REFUNDED: "已退费",
  };
  return (status && map[status]) || status || "-";
}

function cOrderEffectStatusLabel(status?: string) {
  const map: Record<string, string> = {
    VALID: "有效",
    INVALID: "已关闭",
  };
  return (status && map[status]) || status || "-";
}

function ReplacementOrderStatus({
  status,
  effectStatus,
}: {
  status?: string;
  effectStatus?: string;
}) {
  const effectLabel = cOrderEffectStatusLabel(effectStatus);
  const effectClass =
    effectStatus === "INVALID"
      ? "text-[#d92d20]"
      : effectStatus === "VALID"
        ? "text-[#067647]"
        : "text-[#667085]";
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span>{cOrderStatusLabel(status)}</span>
      <span className="text-[#98a2b3]">/</span>
      <span className={effectClass}>{effectLabel}</span>
    </span>
  );
}

/**
 * Render a compact skeleton while approval detail data is being fetched.
 */
function ApprovalDetailSkeleton() {
  return (
    <div className="space-y-5 p-6">
      <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-7">
        <div className="flex flex-wrap items-start gap-5">
          <Skeleton.Input active size="small" className="!h-8 !w-24" />
          <Skeleton.Input active size="small" className="!h-7 !w-72" />
        </div>
        <div className="mt-3 flex flex-wrap gap-5">
          <Skeleton.Input active size="small" className="!h-5 !w-36" />
          <Skeleton.Input active size="small" className="!h-5 !w-40" />
          <Skeleton.Input active size="small" className="!h-5 !w-36" />
        </div>
        <div className="mt-6 grid grid-cols-1 gap-4 border-t border-[#e7edf5] pt-4 md:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton
              key={index}
              active
              paragraph={false}
              title={{ width: "70%" }}
            />
          ))}
        </div>
      </section>
      <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
        <Skeleton active paragraph={{ rows: 6 }} />
      </section>
      <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
        <Skeleton active paragraph={{ rows: 4 }} />
      </section>
    </div>
  );
}

/**
 * Render one shared approval detail drawer with approval data and timeline.
 */
function ApprovalDetailDrawer({
  open,
  instanceId,
  onClose,
  onActionSuccess,
  onCancelInstance,
  canCancelInstance,
}: ApprovalDetailDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const { user } = useAuth();
  const [loading, setLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [downloadLoading, setDownloadLoading] = useState(false);
  const [detail, setDetail] = useState<ApprovalDetailData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [studentReplacementDetail, setStudentReplacementDetail] =
    useState<COrderStudentReplacementApplicationDetail | null>(null);
  const [sourceOrderDetail, setSourceOrderDetail] = useState<COrderItem | null>(
    null,
  );
  const [targetOrderDetail, setTargetOrderDetail] = useState<COrderItem | null>(
    null,
  );
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);
  const [previewFiles, setPreviewFiles] = useState<FileAsset[]>([]);

  const openFilePreview = (file: FileAsset, files?: FileAsset[]) => {
    setPreviewFiles(files?.length ? files : [file]);
    setPreviewFile(file);
  };

  /**
   * Fetch the approval detail payload and keep the drawer state in sync.
   */
  async function loadApprovalDetail(
    targetInstanceId: number,
    isActive: () => boolean = () => true,
  ) {
    setLoading(true);
    setLoadError(null);
    try {
      const response = await fetchApprovalInstanceDetail(targetInstanceId);
      if (isActive()) {
        setDetail(response as ApprovalDetailData);
      }
    } catch (error) {
      const errorMessage =
        error instanceof Error ? error.message : "加载审批详情失败";
      if (isActive()) {
        setDetail(null);
        setLoadError(errorMessage);
        messageApi.error(errorMessage);
      }
    } finally {
      if (isActive()) {
        setLoading(false);
      }
    }
  }

  useEffect(() => {
    if (!open || !instanceId) {
      return;
    }
    let active = true;
    setStudentReplacementDetail(null);
    setSourceOrderDetail(null);
    setTargetOrderDetail(null);
    void (async () => {
      await loadApprovalDetail(instanceId, () => active);
    })();
    return () => {
      active = false;
    };
  }, [instanceId, messageApi, open]);

  const instance = detail?.instance;
  const canCancelCurrentInstance = Boolean(
    instance &&
      onCancelInstance &&
      instance.status === "RUNNING" &&
      (!canCancelInstance || canCancelInstance(instance)),
  );
  const snapshotItems = useMemo(
    () => buildApprovalSnapshotDisplayItems(instance),
    [instance],
  );
  const hiddenSnapshotKeys = useMemo(
    () =>
      new Set([
        "productPrices",
        "rebateItems",
        "rebate_items",
        "supplierExpenseItems",
        "supplier_expense_items",
        "supplierGroups",
        "supplier_groups",
        "appraisalFeeItems",
        "appraisal_fee_items",
        "feeDiffItems",
        "fee_diff_items",
        "invoiceItems",
        "invoice_items",
        "orderItems",
        "order_items",
        "orderIds",
        "order_ids",
        "orderNos",
        "order_nos",
        "serviceFirstAttachmentFiles",
        "service_first_attachment_files",
        ...(isCrmContractApproval(instance) ? ["attachments", "products"] : []),
        "changeSummary",
        "diffItems",
        "diff_items",
        "beforeSnapshot",
        "before_snapshot",
        "afterSnapshot",
        "after_snapshot",
        ...(isProductChangeApproval(instance)
          ? [
              "applicationNo",
              "application_no",
              "orderNo",
              "order_no",
              "studentId",
              "student_id",
              "studentNo",
              "student_no",
              "studentName",
              "student_name",
              "phone",
              "idCardNo",
              "id_card_no",
              "sourceProductName",
              "source_product_name",
              "targetProductName",
              "target_product_name",
              "sourceTotalAmount",
              "source_total_amount",
              "targetTotalAmount",
              "target_total_amount",
              "dealPrice",
              "deal_price",
              "totalDiffAmount",
              "total_diff_amount",
              "extraPaymentBeforeDiscount",
              "extra_payment_before_discount",
              "discountAmount",
              "discount_amount",
              "discountReason",
              "discount_reason",
              "extraPaymentAmount",
              "extra_payment_amount",
              "extraPaymentPaid",
              "extra_payment_paid",
              "extraFundLedgerId",
              "extra_fund_ledger_id",
              "extraPaymentOrderId",
              "extra_payment_order_id",
              "refundAmount",
              "refund_amount",
              "actualRefundableAmount",
              "actual_refundable_amount",
              "blockedRefundAmount",
              "blocked_refund_amount",
              "revenueDiffAmount",
              "revenue_diff_amount",
              "commissionDiffAmount",
              "commission_diff_amount",
              "performanceBaseAmount",
              "performance_base_amount",
              "internalReferrerName",
              "internal_referrer_name",
              "changeReason",
              "change_reason",
              "applicantName",
              "applicant_name",
              "feeDiffItems",
              "fee_diff_items",
            ]
          : []),
      ]),
    [instance],
  );
  const visibleSnapshotItems = useMemo(
    () => snapshotItems.filter((item) => !hiddenSnapshotKeys.has(item.key)),
    [hiddenSnapshotKeys, snapshotItems],
  );
  const productChangeSnapshot = isProductChangeApproval(instance)
    ? instance?.snapshotJson
    : undefined;
  const productChangeSourceAmount = snapshotNumber(
    productChangeSnapshot,
    "sourceTotalAmount",
    "source_total_amount",
  );
  const productChangeTargetAmount = snapshotNumber(
    productChangeSnapshot,
    "targetTotalAmount",
    "target_total_amount",
  );
  const productChangeDealPrice =
    snapshotNumber(productChangeSnapshot, "dealPrice", "deal_price") ||
    productChangeTargetAmount;
  const productChangeDiffAmount = snapshotNumber(
    productChangeSnapshot,
    "totalDiffAmount",
    "total_diff_amount",
  );
  const productChangeExtraPaymentBeforeDiscount = snapshotNumber(
    productChangeSnapshot,
    "extraPaymentBeforeDiscount",
    "extra_payment_before_discount",
  );
  const productChangeDiscountAmount = snapshotNumber(
    productChangeSnapshot,
    "discountAmount",
    "discount_amount",
  );
  const productChangeExtraPaymentAmount = snapshotNumber(
    productChangeSnapshot,
    "extraPaymentAmount",
    "extra_payment_amount",
  );
  const productChangeExtraPaymentPaid = Boolean(
    snapshotValue(
      productChangeSnapshot,
      "extraPaymentPaid",
      "extra_payment_paid",
    ) ||
    snapshotValue(
      productChangeSnapshot,
      "extraFundLedgerId",
      "extra_fund_ledger_id",
    ),
  );
  const productChangeRefundAmount = snapshotNumber(
    productChangeSnapshot,
    "refundAmount",
    "refund_amount",
  );
  const productChangePerformanceBaseAmount = snapshotNumber(
    productChangeSnapshot,
    "performanceBaseAmount",
    "performance_base_amount",
  );
  const productChangeSettlementTone =
    productChangeRefundAmount > 0
      ? "refund"
      : productChangeExtraPaymentAmount > 0
        ? "payment"
        : "flat";
  const productChangeSettlementLabel =
    productChangeRefundAmount > 0
      ? "需退款"
      : productChangeExtraPaymentAmount > 0
        ? productChangeExtraPaymentPaid
          ? "已补款"
          : "需补款"
        : "无需补退";
  const productChangeSettlementAmount =
    productChangeRefundAmount > 0
      ? productChangeRefundAmount
      : productChangeExtraPaymentAmount;
  const productChangeStudentId = Number(
    snapshotValue(productChangeSnapshot, "studentId", "student_id"),
  );
  const productChangeStudentName = snapshotText(
    productChangeSnapshot,
    "studentName",
    "student_name",
  );
  const productChangeStudentPhone = snapshotText(
    productChangeSnapshot,
    "phone",
  );
  const productChangeStudentNo = snapshotText(
    productChangeSnapshot,
    "studentNo",
    "student_no",
  );
  const productChangeStudentIdCardNo = snapshotText(
    productChangeSnapshot,
    "idCardNo",
    "id_card_no",
  );
  const rebateOrderItems = useMemo(() => {
    const value = instance?.snapshotJson?.rebateItems;
    return isRebateItemList(value) ? value : [];
  }, [instance]);
  const cOrderApprovalItems = useMemo(() => {
    const value =
      instance?.snapshotJson?.orderItems ||
      instance?.snapshotJson?.order_items;
    return isCOrderApprovalItemList(value) ? value : [];
  }, [instance]);
  const rebateInvoiceFiles = useMemo(() => {
    const value =
      instance?.snapshotJson?.invoiceFiles ||
      instance?.snapshotJson?.invoice_files;
    return isFileAssetList(value) ? value : [];
  }, [instance]);
  const appraisalFeeItems = useMemo(() => {
    const value =
      instance?.snapshotJson?.appraisalFeeItems ||
      instance?.snapshotJson?.appraisal_fee_items;
    return isAppraisalFeeItemList(value) ? value : [];
  }, [instance]);
  const productChangeFeeDiffItems = useMemo(() => {
    const value =
      instance?.snapshotJson?.feeDiffItems ||
      instance?.snapshotJson?.fee_diff_items;
    return isProductChangeFeeDiffItemList(value) ? value : [];
  }, [instance]);
  const invoiceItems = useMemo(() => {
    const value =
      instance?.snapshotJson?.invoiceItems ||
      instance?.snapshotJson?.invoice_items;
    return isInvoiceItemList(value) ? value : [];
  }, [instance]);
  const isChannelUnifiedInvoice =
    instance?.snapshotJson?.sourceType === "CHANNEL_UNIFIED" ||
    instance?.snapshotJson?.source_type === "CHANNEL_UNIFIED" ||
    invoiceItems.some((item) => item.itemType === "CHANNEL_LEDGER");
  const contractFiles = useMemo(() => {
    const value = instance?.snapshotJson?.attachments;
    return isFileAssetList(value) ? value : [];
  }, [instance]);
  const refundAttachmentFiles = useMemo(() => {
    const value =
      instance?.snapshotJson?.attachmentFiles ||
      instance?.snapshotJson?.attachment_files;
    return isFileAssetList(value) ? value : [];
  }, [instance]);
  const serviceFirstAttachmentFiles = useMemo(() => {
    const value =
      instance?.snapshotJson?.serviceFirstAttachmentFiles ||
      instance?.snapshotJson?.service_first_attachment_files;
    return isFileAssetList(value) ? value : [];
  }, [instance]);
  const previewBizId =
    instance?.bizType === "crm_c_service_first" ? instance.id : instance?.bizId;
  const contractProducts = useMemo(() => {
    const value = instance?.snapshotJson?.products;
    return isContractProductList(value) ? value : [];
  }, [instance]);
  const studentChangeDiffItems = useMemo(() => {
    const value =
      instance?.snapshotJson?.diffItems || instance?.snapshotJson?.diff_items;
    return isStudentChangeDiffItemList(value) ? value : [];
  }, [instance]);
  useEffect(() => {
    if (
      !open ||
      !instance?.bizId ||
      !isOrderStudentReplacementApproval(instance)
    ) {
      return;
    }
    let active = true;
    void fetchCOrderStudentReplacementApplicationDetail(instance.bizId)
      .then((response) => {
        if (!active) return;
        setStudentReplacementDetail(response);
        setSourceOrderDetail(response.sourceOrder || null);
        setTargetOrderDetail(response.targetOrder || null);
      })
      .catch(() => {
        if (!active) return;
        setStudentReplacementDetail(null);
        setSourceOrderDetail(null);
        setTargetOrderDetail(null);
      });
    return () => {
      active = false;
    };
  }, [instance?.bizId, open]);
  const replacementSourceSnapshot = useMemo(
    () =>
      objectValue(studentReplacementDetail?.application?.beforeSnapshot?.order),
    [studentReplacementDetail],
  );
  const replacementSourceStudentSnapshot = useMemo(
    () =>
      objectValue(
        studentReplacementDetail?.application?.beforeSnapshot?.student,
      ),
    [studentReplacementDetail],
  );
  const replacementTargetSnapshot = useMemo(
    () =>
      objectValue(
        studentReplacementDetail?.application?.afterSnapshot?.targetStudent,
      ),
    [studentReplacementDetail],
  );
  const rebateOrderColumns = useMemo<TableColumnsType<RebateSnapshotOrderItem>>(
    () => [
      {
        title: "订单编号",
        dataIndex: "orderNo",
        width: 160,
        render: (value?: string) => value || "-",
      },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 180,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId || record.student_id}
            name={record.studentName}
            phone={record.phone}
          />
        ),
      },
      {
        title: "报名项目",
        dataIndex: "productName",
        width: 200,
        render: (value?: string) => value || "-",
      },
      {
        title: "渠道",
        dataIndex: "channelName",
        width: 180,
        render: (value?: string) => value || "-",
      },
      {
        title: "订单金额",
        dataIndex: "orderAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "返费基数",
        dataIndex: "baseAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "返费金额",
        dataIndex: "rebateAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "附件",
        key: "attachments",
        width: 220,
        render: (_, record) => {
          const transferFiles = record.transferScreenshotFiles || [];
          const files = [
            ...(record.invoiceFiles || []).map((file, index) => ({
              file,
              label: file.name || `发票${index + 1}`,
            })),
            ...transferFiles.map((file, index) => ({
              file,
              label: file.name || `转账截图${index + 1}`,
            })),
          ];
          if (!files.length) {
            return "-";
          }
          return (
            <div className="flex flex-wrap gap-1">
              {files.map(({ file, label }) => (
                <Button
                  key={file.key || file.url || label}
                  size="small"
                  type="link"
                  icon={<EyeOutlined />}
                  className="h-auto px-0"
                  onClick={() => setPreviewFile(file)}
                >
                  {label}
                </Button>
              ))}
            </div>
          );
        },
      },
    ],
    [],
  );
  const cOrderApprovalColumns =
    useMemo<TableColumnsType<COrderApprovalSnapshotItem>>(
      () => [
        {
          title: "订单编号",
          dataIndex: "orderNo",
          width: 160,
          render: (value?: string) => value || "-",
        },
        {
          title: "学员",
          dataIndex: "studentName",
          width: 160,
          render: (_, record) => (
            <StudentProfilePopover
              name={record.studentName}
              phone={record.phone}
            />
          ),
        },
        {
          title: "手机号",
          dataIndex: "phone",
          width: 130,
          render: (value?: string) => value || "-",
        },
        {
          title: "身份证号",
          dataIndex: "idCardNo",
          width: 190,
          render: (value?: string) => value || "-",
        },
        {
          title: "报名项目",
          dataIndex: "productName",
          width: 220,
          render: (value?: string) => value || "-",
        },
        {
          title: "培训费",
          dataIndex: "trainingFeeAmount",
          width: 120,
          align: "right",
          render: (value?: number) =>
            value === null || value === undefined ? "-" : formatCurrency(value),
        },
        {
          title: "鉴定费",
          dataIndex: "appraisalFeeAmount",
          width: 120,
          align: "right",
          render: (value?: number) =>
            value === null || value === undefined ? "-" : formatCurrency(value),
        },
        {
          title: "支付方式",
          dataIndex: "dealPayMethod",
          width: 120,
          render: (value?: string) => value || "-",
        },
        {
          title: "成交渠道",
          dataIndex: "channelName",
          width: 180,
          render: (value?: string) => value || "-",
        },
        {
          title: "申请原因",
          dataIndex: "applicationReason",
          width: 220,
          render: (_, record) =>
            record.applicationReason || record.serviceFirstReason || "-",
        },
      ],
      [],
    );
  const supplierExpenseItems = useMemo(() => {
    const value = instance?.snapshotJson?.supplierExpenseItems;
    return isSupplierExpenseItemList(value) ? value : [];
  }, [instance]);
  const supplierExpenseGroupMeta = useMemo(() => {
    const firstIndexByKey = new Map<string, number>();
    const countByKey = new Map<string, number>();
    supplierExpenseItems.forEach((item, index) => {
      const key =
        item.groupKey ||
        `${item.supplierName || ""}-${item.payeeAccountText || ""}`;
      if (!firstIndexByKey.has(key)) {
        firstIndexByKey.set(key, index);
      }
      countByKey.set(key, (countByKey.get(key) || 0) + 1);
    });
    return supplierExpenseItems.map((item, index) => {
      const key =
        item.groupKey ||
        `${item.supplierName || ""}-${item.payeeAccountText || ""}`;
      return {
        rowSpan:
          firstIndexByKey.get(key) === index ? countByKey.get(key) || 1 : 0,
      };
    });
  }, [supplierExpenseItems]);
  const supplierExpenseColumns = useMemo<
    TableColumnsType<SupplierExpenseSnapshotItem>
  >(
    () => [
      {
        title: "序号",
        key: "index",
        width: 70,
        fixed: "left",
        render: (_: unknown, __: unknown, index: number) => index + 1,
      },
      {
        title: "姓名",
        dataIndex: "studentName",
        width: 150,
        render: (_: unknown, record) => (
          <StudentProfilePopover
            studentId={record.studentId || record.student_id}
            name={record.studentName}
            phone={record.phone}
          />
        ),
      },
      {
        title: "性别",
        dataIndex: "gender",
        width: 80,
        render: (value?: string) => value || "-",
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        width: 180,
        render: (value?: string) => value || "-",
      },
      {
        title: "手机号",
        dataIndex: "phone",
        width: 130,
        render: (value?: string) => value || "-",
      },
      {
        title: "报考工种",
        dataIndex: "productName",
        width: 200,
        render: (value?: string) => value || "-",
      },
      {
        title: "合作价格（元）",
        dataIndex: "defaultPayableAmount",
        width: 130,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "到账账户",
        key: "payeeAccount",
        width: 300,
        render: (_: unknown, record, index) => ({
          children: (
            <div className="space-y-1 text-xs leading-5 text-slate-700">
              <div className="font-medium text-slate-900">
                {record.supplierName || "-"}
              </div>
              <div className="whitespace-normal">
                {record.payeeAccountText || "-"}
              </div>
            </div>
          ),
          props: { rowSpan: supplierExpenseGroupMeta[index]?.rowSpan || 0 },
        }),
      },
      {
        title: "合计（元）",
        key: "groupTotal",
        width: 130,
        render: (_: unknown, record, index) => ({
          children:
            record.groupTotal === null || record.groupTotal === undefined
              ? "-"
              : formatCurrency(record.groupTotal),
          props: { rowSpan: supplierExpenseGroupMeta[index]?.rowSpan || 0 },
        }),
      },
    ],
    [supplierExpenseGroupMeta],
  );
  const appraisalFeeColumns = useMemo<
    TableColumnsType<AppraisalFeeSnapshotItem>
  >(
    () => [
      {
        title: "来源",
        dataIndex: "sourceType",
        width: 110,
        render: (value: string | undefined, record) =>
          appraisalFeeSourceLabel(value || record.source_type),
      },
      {
        title: "订单编号",
        dataIndex: "orderNo",
        width: 160,
        render: (value: string | undefined, record) =>
          value || record.order_no || "-",
      },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 120,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId || record.student_id}
            name={record.studentName || record.student_name}
            phone={record.phone}
          />
        ),
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        width: 180,
        render: (value: string | undefined, record) =>
          value || record.id_card_no || "-",
      },
      {
        title: "报考证书",
        dataIndex: "certificateName",
        width: 180,
        render: (value: string | undefined, record) =>
          value || record.certificate_name || "-",
      },
      {
        title: "鉴定费",
        dataIndex: "feeAmount",
        width: 120,
        render: (value: number | undefined, record) =>
          value === null || value === undefined
            ? record.fee_amount === null || record.fee_amount === undefined
              ? "-"
              : formatCurrency(record.fee_amount)
            : formatCurrency(value),
      },
      {
        title: "支出次数",
        dataIndex: "payoutRoundNo",
        width: 100,
        render: (value: number | undefined, record) =>
          value || record.payout_round_no
            ? `第${value || record.payout_round_no}次`
            : "-",
      },
      {
        title: "鉴定站",
        dataIndex: "examSite",
        width: 170,
        render: (value: string | undefined, record) =>
          value || record.exam_site || "-",
      },
    ],
    [],
  );
  const productChangeFeeDiffColumns = useMemo<
    TableColumnsType<ProductChangeFeeDiffItem>
  >(
    () => [
      {
        title: "费用项",
        dataIndex: "componentName",
        width: 170,
        fixed: "left",
        render: (value: string | undefined, record) =>
          value ||
          record.component_name ||
          record.componentCode ||
          record.component_code ||
          "-",
      },
      {
        title: "费用类型",
        dataIndex: "componentType",
        width: 120,
        render: (value: string | undefined, record) =>
          feeComponentTypeLabel(value || record.component_type),
      },
      {
        title: "原金额",
        dataIndex: "sourceAmount",
        width: 120,
        align: "right",
        render: (value: number | undefined, record) =>
          formatCurrency(value ?? record.source_amount),
      },
      {
        title: "新金额",
        dataIndex: "targetAmount",
        width: 120,
        align: "right",
        render: (value: number | undefined, record) =>
          formatCurrency(value ?? record.target_amount),
      },
      {
        title: "差额",
        dataIndex: "diffAmount",
        width: 120,
        align: "right",
        render: (value: number | undefined, record) => {
          const diff = value ?? record.diff_amount;
          return (
            <span className={diffTextClass(diff)}>{formatCurrency(diff)}</span>
          );
        },
      },
      {
        title: "计收入",
        dataIndex: "revenueIncluded",
        width: 90,
        align: "center",
        render: (value: boolean | undefined, record) =>
          boolText(value ?? record.revenue_included),
      },
      {
        title: "计业绩",
        dataIndex: "commissionIncluded",
        width: 90,
        align: "center",
        render: (value: boolean | undefined, record) =>
          boolText(value ?? record.commission_included),
      },
      {
        title: "可退",
        dataIndex: "refundable",
        width: 80,
        align: "center",
        render: (value?: boolean) => boolText(value),
      },
      {
        title: "生成应付",
        dataIndex: "payableRequired",
        width: 100,
        align: "center",
        render: (value: boolean | undefined, record) =>
          boolText(value ?? record.payable_required),
      },
    ],
    [],
  );
  const invoiceItemColumns = useMemo<TableColumnsType<InvoiceSnapshotItem>>(
    () => [
      {
        title: "订单编号",
        dataIndex: "orderNo",
        width: 160,
        render: (value?: string) => value || "-",
      },
      {
        title: "流水号",
        dataIndex: "ledgerNo",
        width: 160,
        render: (value?: string) => value || "-",
      },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 180,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId || record.student_id}
            name={record.studentName}
            phone={record.phone}
          />
        ),
      },
      {
        title: "报名项目",
        dataIndex: "productName",
        width: 200,
        render: (value?: string) => value || "-",
      },
      {
        title: "已收金额",
        dataIndex: "receivedAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "已开票金额",
        dataIndex: "issuedAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "审批中金额",
        dataIndex: "approvingAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "可开票金额",
        dataIndex: "availableAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "本次开票",
        dataIndex: "requestedAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "发票备注",
        dataIndex: "remark",
        width: 180,
        render: (value?: string) => value || "-",
      },
    ],
    [],
  );
  const invoiceLedgerColumns = useMemo<TableColumnsType<InvoiceSnapshotItem>>(
    () => [
      {
        title: "流水号",
        dataIndex: "ledgerNo",
        width: 180,
        fixed: "left",
        render: (value?: string) => value || "-",
      },
      {
        title: "渠道",
        dataIndex: "channelName",
        width: 180,
        render: (value?: string) => value || "-",
      },
      {
        title: "交易对方",
        dataIndex: "counterpartyName",
        width: 180,
        render: (value?: string) => value || "-",
      },
      {
        title: "流水金额",
        dataIndex: "ledgerAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "已开票金额",
        dataIndex: "issuedAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "审批中金额",
        dataIndex: "approvingAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "可开票金额",
        dataIndex: "availableAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "本次开票",
        dataIndex: "requestedAmount",
        width: 120,
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "收款时间",
        dataIndex: "occurredAt",
        width: 170,
        render: (value?: string) => formatDateTime(value),
      },
    ],
    [],
  );
  const approvalFileColumns = useMemo<
    TableColumnsType<ApprovalSnapshotFileItem>
  >(
    () => [
      {
        title: "文件名称",
        dataIndex: "name",
        width: 260,
        fixed: "left",
        render: (value: string | undefined, record) => (
          <Button
            size="small"
            type="link"
            icon={<EyeOutlined />}
            className="h-auto px-0"
            onClick={() => openFilePreview(record)}
          >
            {value || record.key || "附件"}
          </Button>
        ),
      },
      {
        title: "文件类型",
        dataIndex: "type",
        width: 140,
        render: (value?: string) => value || "-",
      },
      {
        title: "存储权限",
        dataIndex: "visibility",
        width: 100,
        render: (value?: string) =>
          value === "PRIVATE" ? "私有" : value === "PUBLIC" ? "公开" : "-",
      },
      {
        title: "上传时间",
        dataIndex: "uploadedAt",
        width: 160,
        render: (value?: string) => formatDateTime(value),
      },
      {
        title: "上传人",
        key: "uploadedBy",
        width: 140,
        render: (_, record) => record.uploadedBy?.name || "-",
      },
    ],
    [],
  );
  const contractProductColumns = useMemo<
    TableColumnsType<ContractProductSnapshotItem>
  >(
    () => [
      {
        title: "产品",
        dataIndex: "productNameSnapshot",
        width: 240,
        fixed: "left",
        render: (value: string | undefined, record) =>
          value || record.productName || "-",
      },
      {
        title: "产品价格",
        dataIndex: "productPrice",
        width: 120,
        align: "right",
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "合同价",
        dataIndex: "contractPrice",
        width: 120,
        align: "right",
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "渠道底价",
        dataIndex: "channelBasePrice",
        width: 120,
        align: "right",
        render: (value?: number) =>
          value === null || value === undefined ? "-" : formatCurrency(value),
      },
      {
        title: "备注",
        dataIndex: "remark",
        width: 180,
        render: (value?: string) => value || "-",
      },
    ],
    [],
  );
  const studentChangeDiffColumns = useMemo<
    TableColumnsType<StudentChangeDiffItem>
  >(
    () => [
      {
        title: "字段",
        dataIndex: "fieldName",
        width: 150,
        fixed: "left",
        render: (value: string | undefined, record) =>
          value || record.field_name || "-",
      },
      {
        title: "变更前",
        dataIndex: "oldValue",
        width: 260,
        render: (value: string | undefined, record) =>
          value || record.old_value || "空",
      },
      {
        title: "变更后",
        dataIndex: "newValue",
        width: 260,
        render: (value: string | undefined, record) =>
          value || record.new_value || "空",
      },
    ],
    [],
  );
  const channelProductPrices = useMemo(() => {
    const value = instance?.snapshotJson?.productPrices;
    return isChannelProductPriceSnapshotList(value) ? value : [];
  }, [instance?.snapshotJson]);
  const currentTask = useMemo(
    () =>
      detail?.tasks.find(
        (task) => task.status === "PENDING" && task.assigneeId === user?.id,
      ) || null,
    [detail?.tasks, user?.id],
  );
  const replacementOrderSection = isOrderStudentReplacementApproval(
    instance,
  ) ? (
    <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <ApprovalSectionHeader title="换人明细相关订单" />
          <div className="mt-1 text-xs leading-5 text-[#6b7a99]">
            申请单号：
            {studentReplacementDetail?.application?.applicationNo ||
              instance?.bizCode ||
              "-"}
          </div>
        </div>
        <div className="rounded-[4px] bg-[#f4f7fb] px-3 py-1 text-[13px] font-semibold leading-5 text-[#344054]">
          {studentReplacementStatusLabel(
            studentReplacementDetail?.application?.applicationStatus,
          )}
        </div>
      </div>

      <div className="mt-4 rounded-[6px] border border-[#bfdbfe] bg-[#eff6ff] px-4 py-3 text-sm leading-6 text-[#1d4ed8]">
        审批通过后，系统将关闭原订单，并为新学员生成承接订单。
      </div>

      <div className="mt-5 grid grid-cols-1 items-stretch gap-4 lg:grid-cols-[minmax(0,1fr)_88px_minmax(0,1fr)]">
        <ReplacementOrderCard
          title="原订单"
          badge="审批通过后关闭"
          tone="source"
          orderNo={
            sourceOrderDetail?.orderNo ||
            textValue(replacementSourceSnapshot.orderNo, "") ||
            studentReplacementDetail?.application?.sourceOrderNo ||
            "-"
          }
          studentId={
            sourceOrderDetail?.studentId ||
            Number(replacementSourceSnapshot.studentId) ||
            undefined
          }
          student={textValue(
            sourceOrderDetail?.studentName ||
              sourceOrderDetail?.customerName ||
              replacementSourceSnapshot.studentName ||
              replacementSourceSnapshot.customerName,
          )}
          phone={textValue(
            sourceOrderDetail?.phone || replacementSourceSnapshot.phone,
            "",
          )}
          idCardNo={textValue(
            sourceOrderDetail?.idCardNo ||
              replacementSourceSnapshot.idCardNo ||
              replacementSourceSnapshot.id_card_no ||
              replacementSourceStudentSnapshot.idCardNo ||
              replacementSourceStudentSnapshot.id_card_no,
            "",
          )}
          productName={
            sourceOrderDetail?.productName ||
            textValue(replacementSourceSnapshot.productName)
          }
          channelName={
            sourceOrderDetail?.channelName ||
            textValue(replacementSourceSnapshot.channelName)
          }
          amount={formatCurrency(
            Number(
              sourceOrderDetail?.amount ??
                replacementSourceSnapshot.amount ??
                0,
            ),
          )}
          orderStatus={
            <ReplacementOrderStatus
              status={
                sourceOrderDetail?.status ||
                textValue(replacementSourceSnapshot.status, "")
              }
              effectStatus={
                sourceOrderDetail?.orderEffectStatus ||
                textValue(replacementSourceSnapshot.orderEffectStatus, "")
              }
            />
          }
        />

        <div className="flex items-center justify-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full border border-[#d7e3f4] bg-white text-[#1677ff] shadow-sm">
            <ArrowRight className="h-6 w-6" />
          </div>
        </div>

        <ReplacementOrderCard
          title="目标订单"
          badge={targetOrderDetail ? "已生成承接订单" : "审批通过后生成"}
          tone="target"
          orderNo={targetOrderDetail?.orderNo || "待生成"}
          studentId={targetOrderDetail?.studentId}
          studentClickable={Boolean(targetOrderDetail?.studentId)}
          studentHint={
            targetOrderDetail?.studentId ? undefined : "审批通过后可查看"
          }
          student={textValue(
            targetOrderDetail?.studentName ||
              targetOrderDetail?.customerName ||
              replacementTargetSnapshot.studentName ||
              studentReplacementDetail?.application?.targetStudentName,
          )}
          phone={textValue(
            targetOrderDetail?.phone ||
              replacementTargetSnapshot.phone ||
              studentReplacementDetail?.application?.targetPhone,
            "",
          )}
          idCardNo={textValue(
            targetOrderDetail?.idCardNo ||
              replacementTargetSnapshot.idCardNo ||
              studentReplacementDetail?.application?.targetIdCardNo,
            "",
          )}
          productName={
            targetOrderDetail?.productName ||
            textValue(replacementSourceSnapshot.productName)
          }
          channelName={
            targetOrderDetail?.channelName ||
            textValue(replacementSourceSnapshot.channelName)
          }
          amount={formatCurrency(
            Number(
              targetOrderDetail?.amount ??
                replacementSourceSnapshot.amount ??
                0,
            ),
          )}
          orderStatus={
            targetOrderDetail ? (
              <ReplacementOrderStatus
                status={targetOrderDetail.status}
                effectStatus={targetOrderDetail.orderEffectStatus}
              />
            ) : (
              "待审批通过后生成"
            )
          }
        />
      </div>

      {studentReplacementDetail?.application?.replacementReason ? (
        <div className="mt-4 rounded-[6px] border border-[#e7edf5] bg-[#f8fafc] px-4 py-3 text-sm leading-6 text-[#344054]">
          <span className="font-semibold text-[#101828]">换人原因：</span>
          {studentReplacementDetail.application.replacementReason}
        </div>
      ) : null}
    </section>
  ) : null;

  function handleTaskApprove() {
    if (!currentTask?.id) {
      return;
    }
    let comment = "";
    Modal.confirm({
      title: "通过审批",
      content: (
        <Input.TextArea
          rows={4}
          placeholder="可填写通过理由（选填）"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "通过",
      cancelText: "取消",
      onOk: async () => {
        setActionLoading(true);
        try {
          await approveApprovalTask(currentTask.id, comment);
          messageApi.success("审批已通过");
          await onActionSuccess?.();
          setDetail(null);
          onClose();
        } catch (error) {
          messageApi.error(
            error instanceof Error ? error.message : "审批通过失败",
          );
          throw error;
        } finally {
          setActionLoading(false);
        }
      },
    });
  }

  function handleTaskReject() {
    if (!currentTask?.id) {
      return;
    }
    let comment = "";
    Modal.confirm({
      title: "驳回审批",
      content: (
        <Input.TextArea
          rows={4}
          placeholder="请输入驳回原因"
          onChange={(event) => {
            comment = event.target.value;
          }}
        />
      ),
      okText: "驳回",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        setActionLoading(true);
        try {
          await rejectApprovalTask(currentTask.id, comment);
          messageApi.success("审批已驳回");
          await onActionSuccess?.();
          setDetail(null);
          onClose();
        } catch (error) {
          messageApi.error(
            error instanceof Error ? error.message : "审批驳回失败",
          );
          throw error;
        } finally {
          setActionLoading(false);
        }
      },
    });
  }

  function handlePrint() {
    if (!detail) {
      messageApi.warning("审批详情加载完成后再打印");
      return;
    }
    try {
      const printUserName = user?.realName || user?.username || "-";
      printApprovalInstance({
        ...detail,
        printUserName,
        studentReplacementDetail: isOrderStudentReplacementApproval(
          detail.instance,
        )
          ? studentReplacementDetail
          : undefined,
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "打开打印预览失败",
      );
    }
  }

  async function handleDownload() {
    if (!detail) {
      messageApi.warning("审批详情加载完成后再下载");
      return;
    }
    setDownloadLoading(true);
    try {
      const printUserName = user?.realName || user?.username || "-";
      await downloadApprovalInstance({
        ...detail,
        printUserName,
        studentReplacementDetail: isOrderStudentReplacementApproval(
          detail.instance,
        )
          ? studentReplacementDetail
          : undefined,
      });
      messageApi.success("审批详情PDF已开始下载");
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "下载审批详情失败",
      );
    } finally {
      setDownloadLoading(false);
    }
  }

  function handleCancelInstance() {
    if (!instance || !onCancelInstance) {
      return;
    }
    void onCancelInstance(instance);
  }

  return (
    <>
      {contextHolder}
      <Modal
        open={open}
        title={
          <span className="text-[18px] font-semibold leading-7 text-[#101828]">
            审批详情
          </span>
        }
        footer={
          <div className="flex justify-end gap-2">
            <Button
              className="h-9 min-w-[82px] rounded-[4px]"
              icon={<Printer className="h-4 w-4" />}
              disabled={loading || !detail}
              onClick={handlePrint}
            >
              打印
            </Button>
            <Button
              className="h-9 min-w-[82px] rounded-[4px]"
              icon={<Download className="h-4 w-4" />}
              disabled={loading || !detail}
              loading={downloadLoading}
              onClick={() => void handleDownload()}
            >
              下载
            </Button>
            {canCancelCurrentInstance ? (
              <Button
                danger
                className="h-9 min-w-[82px] rounded-[4px]"
                onClick={handleCancelInstance}
              >
                撤回
              </Button>
            ) : null}
            {currentTask ? (
              <>
                <Button
                  danger
                  className="h-9 min-w-[82px] rounded-[4px]"
                  loading={actionLoading}
                  onClick={handleTaskReject}
                >
                  驳回
                </Button>
                <Button
                  type="primary"
                  className="approval-detail-approve-btn h-9 min-w-[82px] rounded-[4px]"
                  loading={actionLoading}
                  onClick={handleTaskApprove}
                >
                  通过
                </Button>
              </>
            ) : null}
            <Button
              className="h-9 min-w-[82px] rounded-[4px]"
              onClick={onClose}
            >
              关闭
            </Button>
          </div>
        }
        onCancel={onClose}
        destroyOnHidden
        width={1120}
        centered
        closeIcon={
          <span className="text-[28px] font-light leading-none text-[#667085]">
            ×
          </span>
        }
        style={{ paddingBottom: 0 }}
        className="approval-detail-modal"
        styles={{
          header: {
            margin: 0,
            padding: 0,
            paddingBottom: 20,
            borderBottom: 0,
            borderRadius: "8px 8px 0 0",
            background: "#fff",
          },
          body: { padding: 0, overflow: "visible" },
          footer: {
            margin: "0 -24px",
            padding: "18px 26px 0",
            borderTop: "1px solid #e7edf5",
            background: "#fff",
            borderRadius: "0 0 8px 8px",
          },
          mask: { backgroundColor: "rgba(15, 23, 42, 0.28)" },
        }}
      >
        {loading ? (
          <ApprovalDetailSkeleton />
        ) : !detail || !instance ? (
          <div className="flex min-h-[240px] items-center justify-center px-8 py-10">
            <div className="text-center">
              <div className="text-sm font-medium text-slate-700">
                {loadError || "暂无审批详情"}
              </div>
              {loadError ? (
                <Button
                  className="mt-4"
                  onClick={() => {
                    if (instanceId) {
                      void loadApprovalDetail(instanceId);
                    }
                  }}
                >
                  重试
                </Button>
              ) : null}
            </div>
          </div>
        ) : (
          <div className="approval-detail-scroll space-y-5">
            <section className="rounded-lg border border-[#dfe7f2] bg-white px-7 py-7">
              <div className="min-w-0 flex-1">
                <div className="text-[21px] flex flex-wrap items-start gap-5 font-semibold leading-8 text-[#101828]">
                  <ApprovalStatusPill status={instance.status} />
                  {instance.title}
                </div>
                <div className="mt-2 flex flex-wrap gap-x-12 gap-y-2 leading-6 text-slate-400">
                  <span>
                    审批编号： <span>{instance.instanceNo}</span>
                  </span>
                  <span>
                    业务类型：{" "}
                    <span>
                      {approvalBizTypeLabel(
                        instance.bizType,
                        instance.bizTypeLabel,
                      )}
                    </span>
                  </span>
                  <span>
                    业务编号： <span>{instance.bizCode || "-"}</span>
                  </span>
                </div>
              </div>
              <div className="mt-3 grid grid-cols-1 gap-y-4 border-t border-[#e7edf5] pt-4 md:grid-cols-4 md:divide-x md:divide-[#e7edf5]">
                <div className="px-0 md:pr-8">
                  <ApprovalHeaderMetric
                    label="发起人"
                    value={instance.applicantName || "-"}
                    icon={
                      <Avatar size={36} src={instance.applicantAvatar}>
                        {(instance.applicantName || "-").slice(0, 1)}
                      </Avatar>
                    }
                    tone="sky"
                    plainIcon
                  />
                </div>
                <div className="px-0 md:px-8">
                  <ApprovalHeaderMetric
                    label="发起时间"
                    value={formatDateTime(instance.submittedAt)}
                    icon={<Clock3 className="h-4 w-4" />}
                    tone="sky"
                  />
                </div>
                <div className="px-0 md:px-8">
                  <ApprovalHeaderMetric
                    label="完成时间"
                    value={formatDateTime(instance.finishedAt)}
                    icon={<Check className="h-4 w-4" />}
                    tone="emerald"
                  />
                </div>
                <div className="px-0 md:pl-8">
                  <ApprovalHeaderMetric
                    label="耗时"
                    value={formatApprovalDuration(
                      instance.submittedAt,
                      instance.finishedAt,
                    )}
                    icon={<Hourglass className="h-4 w-4" />}
                    tone="amber"
                  />
                </div>
              </div>
            </section>

            {isProductChangeApproval(instance) ? (
              <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-slate-900">
                      产品变更
                    </div>
                    <div className="mt-1 text-xs text-slate-500">
                      {snapshotText(
                        productChangeSnapshot,
                        "applicationNo",
                        "application_no",
                      )}
                    </div>
                  </div>
                  <ProductChangeResultSummary
                    label={productChangeSettlementLabel}
                    amount={productChangeSettlementAmount}
                    tone={productChangeSettlementTone}
                  />
                </div>
                <div className="mt-4 grid grid-cols-1 gap-x-8 gap-y-2 rounded-[6px] border border-slate-100 bg-slate-50 px-4 py-3 md:grid-cols-2 lg:grid-cols-4">
                  <ApprovalInfoLine
                    label="学员"
                    value={
                      <StudentProfilePopover
                        studentId={
                          Number.isFinite(productChangeStudentId)
                            ? productChangeStudentId
                            : undefined
                        }
                        name={productChangeStudentName}
                        phone={productChangeStudentPhone}
                      />
                    }
                    strong
                  />
                  <ApprovalInfoLine
                    label="手机号"
                    value={productChangeStudentPhone}
                  />
                  <ApprovalInfoLine
                    label="学员编号"
                    value={productChangeStudentNo}
                  />
                  <ApprovalInfoLine
                    label="身份证号"
                    value={productChangeStudentIdCardNo}
                  />
                </div>
                <div className="mt-4 border-t border-slate-100">
                  <div className="hidden grid-cols-[96px_minmax(0,1fr)_minmax(0,1fr)] gap-6 border-b border-slate-100 py-2 text-xs font-semibold text-slate-400 md:grid">
                    <span>对比项</span>
                    <span>原订单</span>
                    <span>目标产品</span>
                  </div>
                  <ProductChangeCompareRow
                    label="产品"
                    source={snapshotText(
                      productChangeSnapshot,
                      "sourceProductName",
                      "source_product_name",
                    )}
                    target={snapshotText(
                      productChangeSnapshot,
                      "targetProductName",
                      "target_product_name",
                    )}
                    strong
                  />
                  <ProductChangeCompareRow
                    label="标价"
                    source={formatCurrency(productChangeSourceAmount)}
                    target={formatCurrency(productChangeTargetAmount)}
                    targetTone="target"
                    strong
                  />
                  <ProductChangeCompareRow
                    label="成交价"
                    source="-"
                    target={formatCurrency(productChangeDealPrice)}
                    strong
                  />
                  <ProductChangeCompareRow
                    label="差额"
                    source="-"
                    target={formatCurrency(productChangeDiffAmount)}
                    targetTone={
                      productChangeDiffAmount > 0
                        ? "payment"
                        : productChangeDiffAmount < 0
                          ? "refund"
                          : undefined
                    }
                    strong
                  />
                </div>
                <div className="grid grid-cols-1 gap-x-8 gap-y-2 pt-4 md:grid-cols-2 lg:grid-cols-4">
                  {productChangeExtraPaymentBeforeDiscount > 0 ? (
                    <ApprovalInfoLine
                      label="优惠前补款"
                      value={formatCurrency(
                        productChangeExtraPaymentBeforeDiscount,
                      )}
                      tone="payment"
                    />
                  ) : null}
                  {productChangeDiscountAmount > 0 ? (
                    <ApprovalInfoLine
                      label="优惠抵扣金额"
                      value={formatCurrency(productChangeDiscountAmount)}
                      tone="payment"
                    />
                  ) : null}
                  {productChangeExtraPaymentAmount > 0 ? (
                    <ApprovalInfoLine
                      label={
                        productChangeExtraPaymentPaid
                          ? "已补款金额"
                          : "需补款金额"
                      }
                      value={formatCurrency(productChangeExtraPaymentAmount)}
                      tone="payment"
                      strong
                    />
                  ) : null}
                  {productChangeRefundAmount > 0 ? (
                    <ApprovalInfoLine
                      label="需退款金额"
                      value={formatCurrency(productChangeRefundAmount)}
                      tone="refund"
                      strong
                    />
                  ) : null}
                  <ApprovalInfoLine
                    label="业绩基数"
                    value={formatCurrency(productChangePerformanceBaseAmount)}
                  />
                  <ApprovalInfoLine
                    label="内部推荐员工"
                    value={snapshotText(
                      productChangeSnapshot,
                      "internalReferrerName",
                      "internal_referrer_name",
                    )}
                  />
                  <ApprovalInfoLine
                    label="变更原因"
                    value={snapshotText(
                      productChangeSnapshot,
                      "changeReason",
                      "change_reason",
                    )}
                    className="md:col-span-2"
                  />
                </div>
              </section>
            ) : null}

            <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
              <div className="flex items-center justify-between gap-3">
                <ApprovalSectionHeader title="审批数据" />
                <div className="text-[13px] leading-5 text-[#6b7a99]">
                  {visibleSnapshotItems.length > 0
                    ? `共 ${visibleSnapshotItems.length} 项`
                    : "暂无数据"}
                </div>
              </div>
              {visibleSnapshotItems.length > 0 ? (
                <div className="mt-5 space-y-4">
                  <div className="grid grid-cols-1 gap-x-10 gap-y-0 md:grid-cols-2">
                    {chunkApprovalSnapshotItems(visibleSnapshotItems).map(
                      (row, rowIndex) => (
                        <div
                          key={`snapshot-row-${rowIndex}`}
                          className="contents"
                        >
                          {row.map((item, columnIndex) =>
                            item ? (
                              <div
                                key={item.key}
                                className={`flex min-h-[50px] items-center gap-3 border-b border-[#e7edf5] py-3 text-sm ${columnIndex === 0 ? "md:pr-4" : "md:pl-4"}`}
                              >
                                <div className="w-28 shrink-0 text-[14px] leading-6 text-[#6b7a99]">
                                  {item.label}
                                </div>
                                <div className="min-w-0 flex-1 break-all text-[14px] font-semibold leading-6 text-[#101828]">
                                  {item.value}
                                </div>
                              </div>
                            ) : (
                              <div
                                key={`snapshot-empty-${rowIndex}-${columnIndex}`}
                                className="hidden md:block"
                              />
                            ),
                          )}
                        </div>
                      ),
                    )}
                  </div>
                  {isCrmContractApproval(instance) &&
                  contractFiles.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          合同文件
                        </span>
                        <span className="text-xs text-slate-400">
                          {contractFiles.length} 项
                        </span>
                      </div>
                      <DataTable<FileAsset>
                        rowKey={(record, index) =>
                          record.key ||
                          record.url ||
                          `${record.name || "contract-file"}-${index}`
                        }
                        size="small"
                        columns={approvalFileColumns}
                        dataSource={contractFiles}
                        pagination={false}
                        scroll={{ x: 900 }}
                      />
                    </div>
                  ) : null}
                  {isFinanceRefundApproval(instance) &&
                  refundAttachmentFiles.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          退款附件
                        </span>
                        <span className="text-xs text-slate-400">
                          {refundAttachmentFiles.length} 项
                        </span>
                      </div>
                      <DataTable<ApprovalSnapshotFileItem>
                        rowKey={(record, index) =>
                          record.key ||
                          record.url ||
                          `${record.name || "refund-file"}-${index}`
                        }
                        size="small"
                        columns={approvalFileColumns}
                        dataSource={refundAttachmentFiles}
                        pagination={false}
                        scroll={{ x: 900 }}
                      />
                    </div>
                  ) : null}
                  {instance?.bizType === "crm_c_service_first" &&
                  serviceFirstAttachmentFiles.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          申请附件
                        </span>
                        <span className="text-xs text-slate-400">
                          {serviceFirstAttachmentFiles.length} 项
                        </span>
                      </div>
                      <DataTable<ApprovalSnapshotFileItem>
                        rowKey={(record, index) =>
                          record.key ||
                          record.url ||
                          `${record.name || "service-first-file"}-${index}`
                        }
                        size="small"
                        columns={approvalFileColumns}
                        dataSource={serviceFirstAttachmentFiles}
                        pagination={false}
                        scroll={{ x: 900 }}
                      />
                    </div>
                  ) : null}
                  {isCrmContractApproval(instance) &&
                  contractProducts.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          签约产品
                        </span>
                        <span className="text-xs text-slate-400">
                          {contractProducts.length} 项
                        </span>
                      </div>
                      <DataTable<ContractProductSnapshotItem>
                        rowKey={(record, index) =>
                          `${record.productNameSnapshot || record.productName || "contract-product"}-${index}`
                        }
                        size="small"
                        columns={contractProductColumns}
                        dataSource={contractProducts}
                        pagination={false}
                        scroll={{ x: 860 }}
                      />
                    </div>
                  ) : null}
                  {isFinanceRebateApproval(instance) &&
                  rebateOrderItems.length > 0 ? (
                    <div className="space-y-3">
                      {rebateInvoiceFiles.length > 0 ? (
                        <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                          <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                            <span className="text-sm font-semibold text-slate-900">
                              发票凭证池
                            </span>
                            <span className="text-xs text-slate-400">
                              {rebateInvoiceFiles.length} 项
                            </span>
                          </div>
                          <div className="flex flex-wrap gap-2 px-4 py-3">
                            {rebateInvoiceFiles.map((file, index) => (
                              <Button
                                key={
                                  file.key ||
                                  file.url ||
                                  `${file.name}-${index}`
                                }
                                size="small"
                                type="link"
                                icon={<EyeOutlined />}
                                className="h-auto px-0"
                                onClick={() =>
                                  openFilePreview(file, rebateInvoiceFiles)
                                }
                              >
                                {file.name || `发票${index + 1}`}
                              </Button>
                            ))}
                          </div>
                        </div>
                      ) : null}
                      <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                        <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                          <span className="text-sm font-semibold text-slate-900">
                            返费订单明细
                          </span>
                          <span className="text-xs text-slate-400">
                            {rebateOrderItems.length} 项
                          </span>
                        </div>
                        <DataTable
                          rowKey={(record, index) =>
                            `${record.orderNo || "rebate"}-${index}`
                          }
                          size="small"
                          columns={rebateOrderColumns}
                          dataSource={rebateOrderItems}
                          pagination={false}
                        />
                      </div>
                    </div>
                  ) : null}
                  {isFinanceAppraisalFeeApproval(instance) &&
                  appraisalFeeItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          鉴定费支出明细
                        </span>
                        <span className="text-xs text-slate-400">
                          {appraisalFeeItems.length} 项
                        </span>
                      </div>
                      <DataTable<AppraisalFeeSnapshotItem>
                        rowKey={(record, index) =>
                          `${record.orderNo || record.order_no || record.advancePaymentId || record.advance_payment_id || "appraisal"}-${index}`
                        }
                        size="small"
                        columns={appraisalFeeColumns}
                        dataSource={appraisalFeeItems}
                        pagination={false}
                        scroll={{ x: 1070 }}
                      />
                    </div>
                  ) : null}
                  {cOrderApprovalItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          审批订单列表
                        </span>
                        <span className="text-xs text-slate-400">
                          {cOrderApprovalItems.length} 项
                        </span>
                      </div>
                      <DataTable<COrderApprovalSnapshotItem>
                        rowKey={(record, index) =>
                          `${record.orderId || record.orderNo || "c-order-approval"}-${index}`
                        }
                        size="small"
                        columns={cOrderApprovalColumns}
                        dataSource={cOrderApprovalItems}
                        pagination={
                          cOrderApprovalItems.length > 10
                            ? {
                                pageSize: 10,
                                showSizeChanger: false,
                                showTotal: (total) => `共 ${total} 条`,
                              }
                            : false
                        }
                        scroll={{ x: 1500 }}
                      />
                    </div>
                  ) : null}
                  {!isProductChangeApproval(instance) &&
                  productChangeFeeDiffItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          费用差额明细
                        </span>
                        <span className="text-xs text-slate-400">
                          {productChangeFeeDiffItems.length} 项
                        </span>
                      </div>
                      <DataTable<ProductChangeFeeDiffItem>
                        rowKey={(record, index) =>
                          `${record.componentCode || record.component_code || "fee-diff"}-${index}`
                        }
                        size="small"
                        columns={productChangeFeeDiffColumns}
                        dataSource={productChangeFeeDiffItems}
                        pagination={false}
                        scroll={{ x: 1010 }}
                      />
                    </div>
                  ) : null}
                  {isFinanceInvoiceApproval(instance) &&
                  invoiceItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          {isChannelUnifiedInvoice
                            ? "开票流水明细"
                            : "开票明细"}
                        </span>
                        <span className="text-xs text-slate-400">
                          {invoiceItems.length} 项
                        </span>
                      </div>
                      <DataTable<InvoiceSnapshotItem>
                        rowKey={(record, index) =>
                          `${record.orderNo || record.ledgerNo || "invoice"}-${index}`
                        }
                        size="small"
                        columns={
                          isChannelUnifiedInvoice
                            ? invoiceLedgerColumns
                            : invoiceItemColumns
                        }
                        dataSource={invoiceItems}
                        pagination={false}
                        scroll={{ x: isChannelUnifiedInvoice ? 1310 : 1460 }}
                      />
                    </div>
                  ) : null}
                  {isStudentChangeApproval(instance) &&
                  studentChangeDiffItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          变更明细
                        </span>
                        <span className="text-xs text-slate-400">
                          {studentChangeDiffItems.length} 项
                        </span>
                      </div>
                      <DataTable<StudentChangeDiffItem>
                        rowKey={(record, index) =>
                          `${record.field || record.fieldName || record.field_name || "student-change"}-${index}`
                        }
                        size="small"
                        columns={studentChangeDiffColumns}
                        dataSource={studentChangeDiffItems}
                        pagination={false}
                        scroll={{ x: 670 }}
                      />
                    </div>
                  ) : null}
                  {channelProductPrices.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          底价明细
                        </span>
                        <span className="text-xs text-slate-400">
                          {channelProductPrices.length} 项
                        </span>
                      </div>
                      <DataTable<ChannelProductPriceSnapshot>
                        rowKey={(record, index) =>
                          `${record.productId || record.productCode || "price"}-${index}`
                        }
                        size="small"
                        columns={channelProductPriceColumns}
                        dataSource={channelProductPrices}
                        pagination={false}
                      />
                    </div>
                  ) : null}
                  {isFinanceSupplierExpenseApproval(instance) &&
                  supplierExpenseItems.length > 0 ? (
                    <div className="rounded-[8px] border border-[#e7edf5] bg-white">
                      <div className="flex items-center justify-between border-b border-[#e7edf5] px-4 py-3">
                        <span className="text-sm font-semibold text-slate-900">
                          供应商支出明细
                        </span>
                        <span className="text-xs text-slate-400">
                          {supplierExpenseItems.length} 项
                        </span>
                      </div>
                      <DataTable<SupplierExpenseSnapshotItem>
                        rowKey={(record, index) =>
                          `${record.orderNo || "supplier-expense"}-${index}`
                        }
                        size="small"
                        columns={supplierExpenseColumns}
                        dataSource={supplierExpenseItems}
                        pagination={false}
                        scroll={{ x: 1390 }}
                      />
                    </div>
                  ) : null}
                </div>
              ) : (
                <div className="rounded-[8px] border border-dashed border-[#dfe7f2] bg-[#f8fafc] px-4 py-6 text-sm text-slate-500">
                  暂无审批数据
                </div>
              )}
            </section>

            {replacementOrderSection}

            <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
              <ApprovalSectionHeader title="审批流程" />
              <div className="mt-7 overflow-x-auto">
                <div className="min-w-max">
                  <div className="flex items-start gap-0">
                    {detail.tasks.map((task, index) => (
                      <ApprovalProcessNode
                        key={task.id}
                        task={task}
                        index={index + 1}
                        isCurrent={
                          currentTask
                            ? task.id === currentTask.id
                            : task.status === "PENDING" &&
                              task.assigneeId === user?.id
                        }
                        isLast={index === detail.tasks.length - 1}
                      />
                    ))}
                  </div>
                </div>
              </div>
            </section>

            <section className="rounded-[8px] border border-[#dfe7f2] bg-white px-7 py-6">
              <ApprovalSectionHeader title="审批意见" />
              <div className="mt-6">
                <ApprovalOpinionTimeline
                  tasks={detail.tasks}
                  logs={detail.logs}
                  currentTaskId={currentTask?.id}
                />
              </div>
            </section>
          </div>
        )}
      </Modal>
      <style>{`
        .approval-detail-modal .ant-modal-content {
          padding: 0;
          border-radius: 8px;
          overflow: hidden;
          box-shadow: 0 24px 80px rgba(15, 23, 42, 0.16);
        }
        .approval-detail-modal .ant-modal-close {
          top: 20px;
          inset-inline-end: 24px;
          width: 32px;
          height: 32px;
          color: #667085;
          border: 0;
          box-shadow: none;
        }
        .approval-detail-modal .ant-modal-close:focus,
        .approval-detail-modal .ant-modal-close:focus-visible {
          outline: none;
          box-shadow: none;
        }
        .approval-detail-modal .ant-modal-close:hover {
          color: #344054;
          background: transparent;
        }
        .approval-detail-modal .ant-modal-footer .ant-btn {
          border-color: #d0d7e2;
          color: #101828;
          font-weight: 500;
        }
        .approval-detail-modal .ant-modal-footer .approval-detail-approve-btn,
        .approval-detail-modal .ant-modal-footer .approval-detail-approve-btn:hover,
        .approval-detail-modal .ant-modal-footer .approval-detail-approve-btn:focus {
          color: #ffffff;
        }
        .approval-detail-modal .ant-table-wrapper .ant-table {
          color: #101828;
        }
        .approval-detail-modal .ant-table-wrapper .ant-table-thead > tr > th {
          background: #f7f9fc;
          color: #344054;
          font-weight: 600;
        }
      `}</style>
      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        files={previewFiles}
        bizType={instance?.bizType}
        bizId={previewBizId}
        onClose={() => {
          setPreviewFile(null);
          setPreviewFiles([]);
        }}
      />
    </>
  );
}

export default ApprovalDetailDrawer;
