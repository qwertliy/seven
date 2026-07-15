import { useEffect, useMemo, useState, type Key, type ReactNode } from "react";
import dayjs, { type Dayjs } from "dayjs";
import { Button, DatePicker, Drawer, Dropdown, Form, Input, InputNumber, Modal, message, type MenuProps, type TableColumnsType } from "antd";
import { Download, MoreHorizontal } from "lucide-react";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import FileUploader from "@/components/FileUploader";
import PageHeader from "@/components/PageHeader";
import PrototypeTabs, { type PrototypeTabItem } from "@/components/PrototypeTabs";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import useAuth from "@/components/auth/useAuth";
import { hasAnyPermission } from "@/components/auth/permission";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash } from "@/pages/crm/cCrmShared";
import {
  fetchFinanceInvoiceApplicationDetail,
  fetchFinanceInvoiceApplications,
  fetchFinanceInvoiceExternalRecords,
  fetchMyFinanceInvoiceDetail,
  fetchMyFinanceInvoices,
  issueFinanceInvoiceApplication,
  onlineRedFlushFinanceInvoiceApplication,
  redFlushFinanceInvoiceApplication,
  reissueMyFinanceInvoiceApplication,
  retryAutoIssueFinanceInvoiceApplication,
  retryAutoRedFlushFinanceInvoiceApplication,
  syncFinanceInvoiceApplicationStatus,
  voidFinanceInvoiceApplication,
  type FinanceInvoiceApplication,
  type FinanceInvoiceApplicationItem,
  type FinanceInvoiceApplicationStats,
  type FinanceInvoiceExternalRecord,
} from "@/api/finance";
import { fetchFileAccessUrl, type FileAsset } from "@/api/storage";
import "@/styles/common.css";

const SOURCE_TYPE_LABELS: Record<string, string> = {
  C_ORDER: "成交订单",
  C_ORDER_BATCH: "成交订单批量",
  CONTRACT_UNIFIED: "合同统一开票",
  CHANNEL_UNIFIED: "渠道统一开票",
  RED_FLUSH: "红冲发票",
};

const APPLICATION_MODE_LABELS: Record<string, string> = {
  SINGLE: "单独开票",
  BATCH: "批量开票",
  RED_FLUSH: "红冲",
};

const BATCH_INVOICE_MODE_LABELS: Record<string, string> = {
  INDEPENDENT: "独立开票",
  UNIFIED: "统一开票",
};

const TITLE_TYPE_LABELS: Record<string, string> = {
  PERSONAL: "个人",
  ENTERPRISE: "企业",
};

const TITLE_TYPE_OPTIONS = [
  { label: "个人", value: "PERSONAL" },
  { label: "企业", value: "ENTERPRISE" },
];

const INVOICE_TYPE_OPTIONS = [
  { label: "普票", value: "NORMAL" },
  { label: "专票", value: "SPECIAL" },
];

const TAX_NO_PATTERN = /^[0-9A-Z]{15}$|^[0-9A-Z]{18}$|^[0-9A-Z]{20}$/;
const TAX_NO_FORMAT_MESSAGE = "纳税识别号格式不正确，请输入 15、18 或 20 位大写字母或数字";

const STATUS_VARIANT: Record<string, "info" | "success" | "warning" | "danger"> = {
  PENDING_ISSUE: "warning",
  ISSUED: "success",
  PENDING_RED_FLUSH: "warning",
  PARTIAL_RED_FLUSHED: "warning",
  RED_FLUSHED: "danger",
  VOIDED: "danger",
  EXCEPTION: "danger",
};

const STATUS_FILTERS: Record<string, string[]> = {
  PENDING_ISSUE: ["PENDING_ISSUE"],
  ISSUED: ["ISSUED"],
  PENDING_RED_FLUSH: ["PENDING_RED_FLUSH"],
  RED_FLUSHED: ["RED_FLUSHED", "PARTIAL_RED_FLUSHED"],
};

const EXTERNAL_STATUS_LABELS: Record<string, string> = {
  NOT_SUBMITTED: "未提交",
  SUBMITTING: "提交中",
  PROCESSING: "处理中",
  SUCCEEDED: "处理成功",
  FAILED: "处理失败",
  WAITING_RED_CONFIRM: "等待红字确认",
};

const displayExternalPlatform = (value?: string) => {
  if (!value) return "-";
  return value === "FAPIAOYUN" ? "发票云" : "开票平台";
};

const PDF_STATUS_LABELS: Record<string, string> = {
  NOT_REQUESTED: "未请求",
  PDF_PENDING: "待获取",
  PDF_READY: "已获取",
};

const OPERATION_TYPE_LABELS: Record<string, string> = {
  ISSUE: "开票",
  RED_FLUSH: "红冲",
  VOID: "作废",
  QUERY: "查询",
};

const PAPER_INVOICE_FLAG_LABELS: Record<string, string> = {
  N: "电子发票",
  Y: "纸质发票",
};

const BOOLEAN_LABELS: Record<string, string> = {
  true: "是",
  false: "否",
};

const INVOICE_COLOR = {
  blue: "border-sky-200 bg-sky-50 text-sky-700",
  red: "border-rose-200 bg-rose-50 text-rose-700",
};

const PROCESSING_EXTERNAL_STATUSES = ["SUBMITTING", "PROCESSING", "PDF_PENDING"];

const EMPTY_STATS: FinanceInvoiceApplicationStats = {
  totalCount: 0,
  pendingIssueCount: 0,
  issuedCount: 0,
  pendingRedFlushCount: 0,
  redFlushedCount: 0,
  exceptionCount: 0,
  issuedAmount: 0,
  unissuedAmount: 0,
};

const TAB_STATUS_MAP: Record<string, { status?: string; statuses?: string[] }> = {
  ALL: {},
  PENDING_ISSUE: { status: "PENDING_ISSUE" },
  EXCEPTION: { status: "EXCEPTION" },
  ISSUED: { status: "ISSUED" },
  PENDING_RED_FLUSH: { status: "PENDING_RED_FLUSH" },
  RED_FLUSHED: { statuses: STATUS_FILTERS.RED_FLUSHED },
};

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const ISSUED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type IssuedRangeShortcutKey = (typeof ISSUED_RANGE_OPTIONS)[number]["key"];
type IssuedRangeKey = "all" | IssuedRangeShortcutKey | undefined;

function issuedRangeFor(key: IssuedRangeShortcutKey): DateRangeValue {
  const now = dayjs();
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = now.startOf("day").subtract((now.day() + 6) % 7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") {
    const quarterStartMonth = Math.floor(now.month() / 3) * 3;
    const start = now.month(quarterStartMonth).startOf("month");
    return [start, start.add(2, "month").endOf("month")];
  }
  return [now.startOf("year"), now.endOf("year")];
}

type IssueFormValues = {
  invoiceNo: string;
  invoiceCode?: string;
  issuedAt: Dayjs;
  issuedAmount: number;
  invoiceFiles: FileAsset[];
  remark?: string;
};

type VoidFormValues = {
  reason: string;
  files: FileAsset[];
};

type RedFlushFormValues = {
  amount: number;
  redFlushInvoiceNo: string;
  redFlushFiles: FileAsset[];
  reason: string;
};

type ReissueFormValues = {
  invoiceTitle: string;
  titleType: string;
  taxNo?: string;
  personIdNo?: string;
  invoiceType: string;
  buyerMobile: string;
  buyerEmail?: string;
  buyerAddress?: string;
  buyerPhone?: string;
  buyerBankName?: string;
  buyerBankAccount?: string;
  reason: string;
  remark?: string;
};

type InvoiceApplicationPageMode = "finance" | "mine";

type InvoiceApplicationPageProps = {
  mode?: InvoiceApplicationPageMode;
  title?: string;
};

type InvoiceBatchExportColumn = "名字" | "身份证信息" | "开票主体" | "金额";
type InvoiceBatchExportRow = Record<InvoiceBatchExportColumn, string | number>;

const INVOICE_BATCH_EXPORT_COLUMNS: InvoiceBatchExportColumn[] = ["名字", "身份证信息", "开票主体", "金额"];
const MIN_EXPORT_COLUMN_WIDTH = 10;
const MAX_EXPORT_COLUMN_WIDTH = 56;
const EXPORT_COLUMN_PADDING = 2;

function getItemSnapshotValue(item: FinanceInvoiceApplicationItem, key: string, fallbackKey?: string) {
  const snapshot = item.sourceSnapshot || {};
  return snapshot[key] ?? (fallbackKey ? snapshot[fallbackKey] : undefined);
}

function getItemSnapshotText(item: FinanceInvoiceApplicationItem, key: string, fallbackKey?: string) {
  const value = getItemSnapshotValue(item, key, fallbackKey);
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function getItemSnapshotNumber(item: FinanceInvoiceApplicationItem, key: string, fallbackKey?: string) {
  const value = getItemSnapshotValue(item, key, fallbackKey);
  if (value === undefined || value === null || value === "") return undefined;
  const numberValue = typeof value === "number" ? value : Number(value);
  return Number.isFinite(numberValue) ? numberValue : undefined;
}

function getItemInvoiceInfoValue(item: FinanceInvoiceApplicationItem, key: string) {
  const snapshot = item.sourceSnapshot || {};
  const invoiceInfo = snapshot.invoiceInfo;
  return invoiceInfo && typeof invoiceInfo === "object" ? (invoiceInfo as Record<string, unknown>)[key] : undefined;
}

function getInvoiceOrderName(item: FinanceInvoiceApplicationItem, application: FinanceInvoiceApplication) {
  const value = item.studentNameSnapshot || getItemSnapshotValue(item, "studentName", "student_name") || getItemSnapshotValue(item, "customerName", "customer_name") || application.invoiceTitle;
  return value === undefined || value === null ? "" : String(value);
}

function getInvoiceOrderIdCardNo(item: FinanceInvoiceApplicationItem, application: FinanceInvoiceApplication) {
  const value = item.idCardNo
    || getItemSnapshotValue(item, "personIdNo", "person_id_no")
    || getItemSnapshotValue(item, "idCardNo", "id_card_no")
    || getItemInvoiceInfoValue(item, "personIdNo")
    || getItemInvoiceInfoValue(item, "idCardNo")
    || application.personIdNo;
  return value === undefined || value === null ? "" : String(value);
}

function getExcelDisplayWidth(value: unknown) {
  if (value === null || value === undefined) return 0;
  const lines = String(value).split(/\r?\n/);
  return Math.max(
    ...lines.map((line) =>
      Array.from(line).reduce((width, char) => {
        const codePoint = char.codePointAt(0) ?? 0;
        return width + (codePoint > 0xff ? 2 : 1);
      }, 0),
    ),
  );
}

function buildInvoiceExportColumnWidths(rows: InvoiceBatchExportRow[]) {
  return INVOICE_BATCH_EXPORT_COLUMNS.map((column) => {
    const maxContentWidth = rows.reduce((maxWidth, row) => Math.max(maxWidth, getExcelDisplayWidth(row[column])), getExcelDisplayWidth(column));
    return {
      wch: Math.min(MAX_EXPORT_COLUMN_WIDTH, Math.max(MIN_EXPORT_COLUMN_WIDTH, maxContentWidth + EXPORT_COLUMN_PADDING)),
    };
  });
}

function isLedgerUnifiedInvoiceApplication(record?: FinanceInvoiceApplication | null) {
  if (!record) return false;
  return record.sourceType === "CHANNEL_UNIFIED" || (record.items || []).some((item) => item.itemType === "CHANNEL_LEDGER");
}

/** Return the first downloadable invoice file stored on one invoice application. */
function firstInvoiceDownloadFile(record: FinanceInvoiceApplication) {
  return (record.invoiceFiles || []).find((file) => file.url || file.key);
}

/** Return the invoice subject name from the stored field or historical snapshot. */
function getInvoiceSubjectDisplayName(record: FinanceInvoiceApplication) {
  const snapshot = (record.invoiceSubjectSnapshot || {}) as Record<string, unknown>;
  const value = record.invoiceSubjectName || snapshot.subjectName || snapshot.invoiceSubjectName;
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

type InvoiceFileAsset = FileAsset & { sourceKey?: string };

type InvoiceDownloadChoice = {
  key: string;
  label: string;
  url?: string;
  file?: InvoiceFileAsset;
};

const DIRECT_INVOICE_DOWNLOAD_FIELDS = [
  { field: "invoicePdfFileUrl", label: "PDF" },
  { field: "invoiceImageUrl", label: "图片" },
  { field: "invoiceXmlFileUrl", label: "XML" },
  { field: "invoiceFileUrl", label: "原始文件" },
] as const;

function invoiceFileLabel(file: InvoiceFileAsset, index: number) {
  const sourceKey = file.sourceKey || "";
  if (sourceKey === "invoicePdfFileUrl") return "PDF";
  if (sourceKey === "invoiceImageUrl") return "图片";
  if (sourceKey === "invoiceXmlFileUrl") return "XML";
  if (sourceKey === "invoiceFileUrl") return "原始文件";
  if (sourceKey === "ofdFileUrl") return "OFD";

  const type = (file.type || "").toUpperCase();
  const name = (file.name || "").toLowerCase();
  if (type.includes("PDF") || name.endsWith(".pdf")) return "PDF";
  if (type.includes("IMAGE") || /\.(png|jpg|jpeg|webp|gif)$/.test(name)) return "图片";
  if (type.includes("XML") || name.endsWith(".xml")) return "XML";
  if (type.includes("OFD") || name.endsWith(".ofd")) return "OFD";
  return file.name || `文件${index + 1}`;
}

function getInvoiceDownloadChoices(record: FinanceInvoiceApplication) {
  const choices: InvoiceDownloadChoice[] = [];
  const seen = new Set<string>();

  const addUrlChoice = (key: string, label: string, url?: string) => {
    if (!url || seen.has(url)) return;
    seen.add(url);
    choices.push({ key, label, url });
  };

  DIRECT_INVOICE_DOWNLOAD_FIELDS.forEach(({ field, label }) => {
    addUrlChoice(field, label, record[field]);
  });
  addUrlChoice("eInvoiceUrl", "PDF", record.eInvoiceUrl);

  ((record.invoiceFiles || []) as InvoiceFileAsset[]).forEach((file, index) => {
    const identity = file.url || file.key;
    if (!identity || seen.has(identity)) return;
    seen.add(identity);
    choices.push({
      key: `file-${index}`,
      label: invoiceFileLabel(file, index),
      file,
    });
  });

  return choices;
}

function normalizeTaxNo(value?: string) {
  return (value || "").trim().toUpperCase();
}

function validateTaxNoFormat(value?: string) {
  const taxNo = normalizeTaxNo(value);
  return !taxNo || TAX_NO_PATTERN.test(taxNo);
}

/**
 * Render finance invoice application list and processing actions.
 */
function InvoiceApplicationPage({ mode = "finance", title = "开票申请" }: InvoiceApplicationPageProps) {
  const isMineMode = mode === "mine";
  const [messageApi, contextHolder] = message.useMessage();
  const { user } = useAuth();
  const [items, setItems] = useState<FinanceInvoiceApplication[]>([]);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [statusList, setStatusList] = useState<string[]>();
  const [sourceType, setSourceType] = useState<string>();
  const [issuedRangeKey, setIssuedRangeKey] = useState<IssuedRangeKey>("all");
  const [issuedRange, setIssuedRange] = useState<DateRangeValue>(null);
  const [stats, setStats] = useState<FinanceInvoiceApplicationStats>(EMPTY_STATS);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceInvoiceApplication | null>(null);
  const [relatedDetail, setRelatedDetail] = useState<FinanceInvoiceApplication | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [issuing, setIssuing] = useState<FinanceInvoiceApplication | null>(null);
  const [redFlushing, setRedFlushing] = useState<FinanceInvoiceApplication | null>(null);
  const [reissuing, setReissuing] = useState<FinanceInvoiceApplication | null>(null);
  const [reissueSubmitting, setReissueSubmitting] = useState(false);
  const [retryingRedFlushId, setRetryingRedFlushId] = useState<number | null>(null);
  const [voiding, setVoiding] = useState<FinanceInvoiceApplication | null>(null);
  const [externalRecords, setExternalRecords] = useState<FinanceInvoiceExternalRecord[]>([]);
  const [externalRecordsOpen, setExternalRecordsOpen] = useState(false);
  const [issueForm] = Form.useForm<IssueFormValues>();
  const [redFlushForm] = Form.useForm<RedFlushFormValues>();
  const [reissueForm] = Form.useForm<ReissueFormValues>();
  const [voidForm] = Form.useForm<VoidFormValues>();
  const reissueTitleType = Form.useWatch("titleType", reissueForm);
  const reissueInvoiceType = Form.useWatch("invoiceType", reissueForm);

  async function loadData() {
    setLoading(true);
    try {
      const response = await (isMineMode ? fetchMyFinanceInvoices : fetchFinanceInvoiceApplications)({
        keyword: keyword || undefined,
        sourceType,
        status: statusList ? undefined : status,
        statuses: statusList,
        issuedAtStart: issuedRange?.[0]?.format("YYYY-MM-DD"),
        issuedAtEnd: issuedRange?.[1]?.format("YYYY-MM-DD"),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      setStats(response.stats || EMPTY_STATS);
      setSelectedRowKeys((keys) => keys.filter((key) => response.items.some((item) => item.id === Number(key))));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票申请失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (record: FinanceInvoiceApplication) => {
    setDetail(record);
    try {
      setDetail(await (isMineMode ? fetchMyFinanceInvoiceDetail : fetchFinanceInvoiceApplicationDetail)(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票申请详情失败");
    }
  };

  const openRelatedDetail = async (id: number) => {
    try {
      setRelatedDetail(await (isMineMode ? fetchMyFinanceInvoiceDetail : fetchFinanceInvoiceApplicationDetail)(id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载关联开票详情失败");
    }
  };

  const openIssue = (record: FinanceInvoiceApplication) => {
    setIssuing(record);
    issueForm.setFieldsValue({
      issuedAmount: record.invoiceAmount,
      issuedAt: dayjs(),
      invoiceFiles: [],
    });
  };

  const submitIssue = async () => {
    if (!issuing) return;
    const values = await issueForm.validateFields();
    try {
      await issueFinanceInvoiceApplication(issuing.id, {
        ...values,
        issuedAt: values.issuedAt.toISOString(),
      });
      messageApi.success("已确认开票");
      setIssuing(null);
      issueForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认开票失败");
    }
  };

  const redFlushRemainingAmount = (record: FinanceInvoiceApplication) => {
    const remaining = Number(record.issuedAmount || 0) - Number(record.redFlushedAmount || 0);
    return Math.max(Number(remaining.toFixed(2)), 0);
  };

  const openRedFlush = (record: FinanceInvoiceApplication) => {
    setRedFlushing(record);
    redFlushForm.setFieldsValue({
      amount: redFlushRemainingAmount(record),
      redFlushFiles: [],
    });
  };

  const submitRedFlush = async () => {
    if (!redFlushing) return;
    const values = await redFlushForm.validateFields();
    try {
      await redFlushFinanceInvoiceApplication(redFlushing.id, {
        ...values,
        triggerType: "MANUAL",
      });
      messageApi.success("已登记手动冲红");
      setRedFlushing(null);
      redFlushForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "登记手动冲红失败");
    }
  };

  const submitOnlineRedFlush = async (record: FinanceInvoiceApplication) => {
    const amount = redFlushRemainingAmount(record);
    if (amount <= 0) {
      messageApi.warning("当前发票暂无可红冲金额");
      return;
    }
    Modal.confirm({
      title: "发起线上红冲",
      content: `将向发票云发起线上红冲请求，红冲金额为 ${formatCurrency(amount)}。提交后需等待发票云回调生成红票，确认继续吗？`,
      okText: "确认发起",
      cancelText: "取消",
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await onlineRedFlushFinanceInvoiceApplication(record.id, {
            amount,
            reason: "财务手动发起线上红冲",
          });
          messageApi.success("已发起线上红冲");
          await loadData();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "发起线上红冲失败");
        }
      },
    });
  };

  const submitVoid = async () => {
    if (!voiding) return;
    const values = await voidForm.validateFields();
    try {
      await voidFinanceInvoiceApplication(voiding.id, values);
      messageApi.success("已作废发票");
      setVoiding(null);
      voidForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "作废发票失败");
    }
  };

  const retryAutoIssue = async (record: FinanceInvoiceApplication) => {
    try {
      await retryAutoIssueFinanceInvoiceApplication(record.id);
      messageApi.success("已重新提交自动开票");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "重试自动开票失败");
    }
  };

  const canReissueInvoice = (record: FinanceInvoiceApplication) => (
    isMineMode
    && invoiceColorType(record) === "blue"
    && record.status === "ISSUED"
    && redFlushRemainingAmount(record) === Number(record.issuedAmount || 0)
    && ["C_ORDER", "C_ORDER_BATCH"].includes(record.sourceType)
    && (record.externalPlatform || "").toUpperCase() === "FAPIAOYUN"
    && Boolean(record.externalSerialNo)
  );

  const openReissue = (record: FinanceInvoiceApplication) => {
    setReissuing(record);
    reissueForm.setFieldsValue({
      invoiceTitle: record.invoiceTitle || "",
      titleType: record.titleType || "PERSONAL",
      taxNo: record.taxNo || undefined,
      personIdNo: record.personIdNo || undefined,
      invoiceType: record.invoiceType || "NORMAL",
      buyerMobile: record.buyerMobile || record.studentMobileSnapshot || "",
      buyerEmail: record.buyerEmail || undefined,
      buyerAddress: record.buyerAddress || undefined,
      buyerPhone: record.buyerPhone || undefined,
      buyerBankName: record.buyerBankName || undefined,
      buyerBankAccount: record.buyerBankAccount || undefined,
      reason: "发票信息有误，申请红冲后重开",
      remark: record.remark || undefined,
    });
  };

  const submitReissue = async () => {
    if (!reissuing || reissueSubmitting) return;
    const values = await reissueForm.validateFields();
    setReissueSubmitting(true);
    try {
      await reissueMyFinanceInvoiceApplication(reissuing.id, values);
      messageApi.success("已提交重开，系统将自动红冲原发票并重新开票");
      setReissuing(null);
      reissueForm.resetFields();
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "重开发票失败");
    } finally {
      setReissueSubmitting(false);
    }
  };

  const retryAutoRedFlush = async (record: FinanceInvoiceApplication) => {
    if (retryingRedFlushId) return;
    setRetryingRedFlushId(record.id);
    try {
      await retryAutoRedFlushFinanceInvoiceApplication(record.id);
      messageApi.success("已重新提交自动红冲");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "重试自动红冲失败");
    } finally {
      setRetryingRedFlushId(null);
    }
  };

  const syncStatus = async (record: FinanceInvoiceApplication) => {
    try {
      await syncFinanceInvoiceApplicationStatus(record.id);
      messageApi.success("已同步开票状态");
      await loadData();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步开票状态失败");
    }
  };

  const openExternalRecords = async (record: FinanceInvoiceApplication) => {
    try {
      setExternalRecords(await fetchFinanceInvoiceExternalRecords(record.id));
      setExternalRecordsOpen(true);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载开票调用记录失败");
    }
  };

  const downloadInvoice = async (record: FinanceInvoiceApplication, choice?: InvoiceDownloadChoice) => {
    const target = choice || getInvoiceDownloadChoices(record)[0];
    if (target?.url) {
      window.open(target.url, "_blank", "noopener,noreferrer");
      return;
    }
    const file = target?.file || firstInvoiceDownloadFile(record);
    if (!file) {
      messageApi.warning("当前记录暂无可下载的发票文件");
      return;
    }
    if (file.url) {
      window.open(file.url, "_blank", "noopener,noreferrer");
      return;
    }
    try {
      const response = await fetchFileAccessUrl({
        key: file.key,
        visibility: file.visibility || "PRIVATE",
        expiresSeconds: 600,
        bizType: "finance_invoice",
        bizId: record.id,
      });
      window.open(response.url, "_blank", "noopener,noreferrer");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "获取发票下载地址失败");
    }
  };

  const downloadInvoiceFile = async (record: FinanceInvoiceApplication, file: FileAsset) => {
    if (file.url) {
      window.open(file.url, "_blank", "noopener,noreferrer");
      return;
    }
    if (!file.key) {
      messageApi.warning("当前文件暂无可下载地址");
      return;
    }
    try {
      const response = await fetchFileAccessUrl({
        key: file.key,
        visibility: file.visibility || "PRIVATE",
        expiresSeconds: 600,
        bizType: "finance_invoice",
        bizId: record.id,
      });
      window.open(response.url, "_blank", "noopener,noreferrer");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "获取发票文件失败");
    }
  };

  const renderInvoiceDownloadButton = (record: FinanceInvoiceApplication, primary = false, className?: string) => {
    const choices = getInvoiceDownloadChoices(record);
    if (!choices.length) return null;
    if (choices.length === 1) {
      return (
        <Button
          size="small"
          color={primary ? undefined : "default"}
          variant={primary ? undefined : "filled"}
          type={primary ? "primary" : undefined}
          icon={<Download size={14} />}
          className={className}
          onClick={() => void downloadInvoice(record, choices[0])}
        >
          下载发票
        </Button>
      );
    }
    return (
      <Dropdown
        menu={{
          items: choices.map((choice) => ({ key: choice.key, label: choice.label })),
          onClick: ({ key }) => void downloadInvoice(record, choices.find((choice) => choice.key === key)),
        }}
        trigger={["hover"]}
      >
        <Button
          size="small"
          color={primary ? undefined : "default"}
          variant={primary ? undefined : "filled"}
          type={primary ? "primary" : undefined}
          icon={<Download size={14} />}
          className={className}
        >
          下载发票
        </Button>
      </Dropdown>
    );
  };

  const canSyncExternalStatus = (record: FinanceInvoiceApplication) => {
    const externalStatus = record.externalStatus || "";
    const redInvoicePendingNumber = invoiceColorType(record) === "red" && !record.invoiceNo;
    return Boolean(record.externalSerialNo) && (
      ["SUBMITTING", "PROCESSING", "FAILED", "PDF_PENDING"].includes(externalStatus)
      || redInvoicePendingNumber
    );
  };

  const canRetryAutoIssue = (record: FinanceInvoiceApplication) => (
    ["PENDING_ISSUE", "EXCEPTION"].includes(record.status)
    && ["NOT_SUBMITTED", "FAILED"].includes(record.externalStatus || "")
  );

  const canManualRedFlush = (record: FinanceInvoiceApplication) => (
    invoiceColorType(record) === "blue"
    && ["ISSUED", "PARTIAL_RED_FLUSHED", "PENDING_RED_FLUSH"].includes(record.status)
    && !(record.status === "PENDING_RED_FLUSH" && (record.externalPlatform || "").toUpperCase() === "FAPIAOYUN" && record.externalSerialNo)
    && redFlushRemainingAmount(record) > 0
  );

  const canOnlineRedFlush = (record: FinanceInvoiceApplication) => (
    invoiceColorType(record) === "blue"
    && ["ISSUED", "PARTIAL_RED_FLUSHED"].includes(record.status)
    && redFlushRemainingAmount(record) > 0
    && (record.externalPlatform || "").toUpperCase() === "FAPIAOYUN"
    && Boolean(record.externalSerialNo)
  );

  const hasPermissionCode = (permission: string) => hasAnyPermission(user, [permission]);

  const moreItems = (record: FinanceInvoiceApplication): MenuProps["items"] => {
    const downloadChoices = getInvoiceDownloadChoices(record);
    const items: MenuProps["items"] = [];
    if (displayStatusLabel(record) === "已开票" && downloadChoices.length) {
      if (downloadChoices.length === 1) {
        items.push({ key: `download:${downloadChoices[0].key}`, label: "下载发票" });
      } else {
        items.push({
          key: "download-group",
          label: "下载发票",
          children: downloadChoices.map((choice) => ({ key: `download:${choice.key}`, label: choice.label })),
        });
      }
    }
    if (isMineMode) return items;
    if (hasPermissionCode("finance:invoice-application:external-record")) items.push({ key: "external", label: "开票调用记录" });
    if (canSyncExternalStatus(record) && hasPermissionCode("finance:invoice-application:sync-status")) items.push({ key: "sync", label: "同步状态" });
    if (record.status === "EXCEPTION" && hasPermissionCode("finance:invoice-application:issue")) items.push({ key: "manual-issue", label: "人工登记开票" });
    if (canRetryAutoIssue(record) && hasPermissionCode("finance:invoice-application:retry-auto-issue")) items.push({ key: "retry-auto-issue", label: "重试开票" });
    if (record.status === "PENDING_RED_FLUSH" && hasPermissionCode("finance:invoice-application:retry-auto-red-flush")) {
      items.push({ key: "retry-auto-red-flush", label: retryingRedFlushId === record.id ? "重试中..." : "重试红冲", danger: true, disabled: Boolean(retryingRedFlushId) });
    }
    if (canManualRedFlush(record) && hasPermissionCode("finance:invoice-application:red-flush")) items.push({ key: "red-flush", label: "手动冲红", danger: true });
    return items;
  };

  const handleMore = (record: FinanceInvoiceApplication, key: string) => {
    if (key.startsWith("download:")) {
      const choiceKey = key.replace("download:", "");
      void downloadInvoice(record, getInvoiceDownloadChoices(record).find((choice) => choice.key === choiceKey));
    }
    if (key === "external") void openExternalRecords(record);
    if (key === "sync") void syncStatus(record);
    if (key === "manual-issue") openIssue(record);
    if (key === "retry-auto-issue") void retryAutoIssue(record);
    if (key === "retry-auto-red-flush") void retryAutoRedFlush(record);
    if (key === "red-flush") {
      if (canOnlineRedFlush(record)) {
        void submitOnlineRedFlush(record);
      } else {
        openRedFlush(record);
      }
    }
    if (key === "void") {
      setVoiding(record);
      voidForm.setFieldsValue({ files: [] });
    }
  };

  const subjectSnapshot = (detail?.invoiceSubjectSnapshot || {}) as Record<string, unknown>;
  const textFromSnapshot = (key: string) => {
    const value = subjectSnapshot[key];
    return value === undefined || value === null || value === "" ? "-" : String(value);
  };
  const taxRateText = (() => {
    const value = subjectSnapshot.defaultTaxRate;
    if (value === undefined || value === null || value === "") return "-";
    const numberValue = Number(value);
    return Number.isFinite(numberValue) ? `${(numberValue * 100).toFixed(2)}%` : String(value);
  })();
  const relatedBlueInvoices = detail?.relatedInvoices?.blueInvoices || [];
  const relatedRedInvoices = detail?.relatedInvoices?.redInvoices || [];
  const isRedFlushRecord = detail?.sourceType === "RED_FLUSH";
  const shouldShowBlueRedFlushInfo = Boolean(
    detail && (
      detail.status === "RED_FLUSHED"
      || detail.status === "PARTIAL_RED_FLUSHED"
      || (detail.redFlushStatus && detail.redFlushStatus !== "PENDING_RED_FLUSH")
      || relatedRedInvoices.length
    ),
  );
  const shouldShowRedRecordBlueInfo = Boolean(isRedFlushRecord && relatedBlueInvoices.length);
  const isLedgerUnifiedDetail = isLedgerUnifiedInvoiceApplication(detail);

  const invoiceColorType = (record: FinanceInvoiceApplication) => (record.sourceType === "RED_FLUSH" || record.invoiceAmount < 0 ? "red" : "blue");
  const invoiceColorLabel = (record: FinanceInvoiceApplication) => (invoiceColorType(record) === "red" ? "红票" : "蓝票");
  const displayExternalStatus = (record: FinanceInvoiceApplication) => {
    if (invoiceColorType(record) === "red" && !record.invoiceNo) return "PROCESSING";
    return record.externalStatus || "";
  };
  const isExternalProcessing = (record: FinanceInvoiceApplication) => PROCESSING_EXTERNAL_STATUSES.includes(displayExternalStatus(record));
  const displayStatusLabel = (record: FinanceInvoiceApplication) => {
    if (isExternalProcessing(record)) return EXTERNAL_STATUS_LABELS[displayExternalStatus(record)] || "处理中";
    if (invoiceColorType(record) === "red" && record.status === "RED_FLUSHED") return "已开票";
    return record.statusLabel || record.status;
  };
  const statusVariant = (record: FinanceInvoiceApplication) => {
    if (isExternalProcessing(record)) return "warning";
    return displayStatusLabel(record) === "已开票" ? "success" : STATUS_VARIANT[record.status] || "info";
  };
  const activeTabKey = (() => {
    if (statusList?.join(",") === STATUS_FILTERS.RED_FLUSHED.join(",")) return "RED_FLUSHED";
    return status || "ALL";
  })();
  const handleTabChange = (key: string) => {
    const next = TAB_STATUS_MAP[key] || {};
    setStatus(next.status);
    setStatusList(next.statuses);
    setSelectedRowKeys([]);
    setPage(1);
    setQueryKey((value) => value + 1);
  };
  const tabItems: PrototypeTabItem[] = [
    { key: "ALL", label: "全部", count: stats.totalCount },
    { key: "PENDING_ISSUE", label: "待开票", count: stats.pendingIssueCount },
    { key: "EXCEPTION", label: "异常", count: stats.exceptionCount },
    { key: "ISSUED", label: "已开票", count: stats.issuedCount },
    { key: "PENDING_RED_FLUSH", label: "待红冲", count: stats.pendingRedFlushCount },
    { key: "RED_FLUSHED", label: "已红冲", count: stats.redFlushedCount },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((value) => value + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setSourceType(undefined);
    setStatus(undefined);
    setStatusList(undefined);
    setIssuedRangeKey("all");
    setIssuedRange(null);
    setSelectedRowKeys([]);
    setPage(1);
    setQueryKey((value) => value + 1);
  };
  const exportSelectedRows = async () => {
    const selectedSet = new Set(selectedRowKeys.map(String));
    const rows = items.filter((item) => selectedSet.has(String(item.id)));
    if (rows.length === 0) {
      messageApi.warning("请先选择需要导出的开票申请");
      return;
    }
    setExporting(true);
    try {
      const details = await Promise.all(rows.map((item) => (isMineMode ? fetchMyFinanceInvoiceDetail : fetchFinanceInvoiceApplicationDetail)(item.id)));
      const exportRows: InvoiceBatchExportRow[] = details.flatMap((application) => {
        const orderItems = (application.items || []).filter((item) => item.orderId || item.orderNo);
        if (orderItems.length === 0) {
          return [{
            名字: application.invoiceTitle || "",
            身份证信息: application.personIdNo || "",
            开票主体: getInvoiceSubjectDisplayName(application),
            金额: application.invoiceAmount ?? "",
          }];
        }
        return orderItems.map((item) => ({
          名字: getInvoiceOrderName(item, application),
          身份证信息: getInvoiceOrderIdCardNo(item, application),
          开票主体: getInvoiceSubjectDisplayName(application),
          金额: item.invoiceAmount ?? "",
        }));
      });
      const worksheet = XLSX.utils.json_to_sheet(exportRows, { header: [...INVOICE_BATCH_EXPORT_COLUMNS] });
      worksheet["!cols"] = buildInvoiceExportColumnWidths(exportRows);
      const workbook = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(workbook, worksheet, "开票订单");
      XLSX.writeFile(workbook, `${title}-订单导出-${dayjs().format("YYYYMMDDHHmmss")}.xlsx`);
      messageApi.success(`已导出 ${exportRows.length} 条开票订单信息`);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导出开票订单信息失败");
    } finally {
      setExporting(false);
    }
  };
  const applyIssuedRangeAll = () => {
    setIssuedRangeKey("all");
    setIssuedRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };
  const applyIssuedRangeShortcut = (key: IssuedRangeShortcutKey) => {
    setIssuedRangeKey(key);
    setIssuedRange(issuedRangeFor(key));
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const columns: TableColumnsType<FinanceInvoiceApplication> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", width: 180, fixed: "left" },
      {
        title: "申请人",
        dataIndex: "applicantName",
        width: 140,
        render: (_value: string | undefined, record) => <UserProfilePopover userId={record.applicantId} name={record.applicantName} compact />,
      },
      { title: "来源类型", dataIndex: "sourceType", width: 130, render: (value?: string) => SOURCE_TYPE_LABELS[value || ""] || value || "-" },
      ...(!isMineMode ? [{ title: "来源对象", dataIndex: "sourceNo", width: 180 }] : []),
      { title: "发票抬头", dataIndex: "invoiceTitle", width: 220 },
      {
        title: "开票主体",
        dataIndex: "invoiceSubjectName",
        width: 220,
        render: (_value: string | undefined, record) => (
          <span className="whitespace-nowrap">{getInvoiceSubjectDisplayName(record)}</span>
        ),
      },
      { title: "发票类型", dataIndex: "invoiceTypeLabel", width: 120, render: (_: string, record) => record.invoiceTypeLabel || record.invoiceType },
      {
        title: "红蓝类型",
        key: "invoiceColor",
        width: 110,
        render: (_, record) => (
          <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${INVOICE_COLOR[invoiceColorType(record)]}`}>
            {invoiceColorLabel(record)}
          </span>
        ),
      },
      { title: "发票号码", dataIndex: "invoiceNo", width: 260, render: (value?: string) => <span className="whitespace-nowrap">{value || "-"}</span> },
      {
        title: "开票金额",
        dataIndex: "invoiceAmount",
        width: 130,
        render: (value?: number) => <span className="font-semibold text-slate-900">{formatCurrency(value)}</span>,
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (_value: string, record) => <StatusTag variant={statusVariant(record)} label={displayStatusLabel(record)} />,
      },
      ...(!isMineMode
        ? [{
            title: "审批",
            dataIndex: "approvalInstanceId",
            width: 110,
            render: (value?: number) => value ? (
              <Button size="small" color="default" variant="filled" onClick={() => setApprovalInstanceId(value)}>
                审批详情
              </Button>
            ) : "-",
          }]
        : []),
      ...(!isMineMode ? [{ title: "平台状态", dataIndex: "externalStatus", width: 140, render: (_value: string | undefined, record) => EXTERNAL_STATUS_LABELS[displayExternalStatus(record)] || displayExternalStatus(record) || "-" }] : []),
      ...(!isMineMode ? [{ title: "PDF状态", dataIndex: "pdfStatus", width: 130, render: (value?: string) => PDF_STATUS_LABELS[value || ""] || value || "-" }] : []),
      { title: "红冲原因", dataIndex: "redFlushReason", width: 240, render: (value?: string) => value || "-" },
      { title: "开票时间", dataIndex: "issuedAt", width: 180, render: dateTimeOrDash },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: isMineMode ? 220 : 132,
        fixed: "right",
        render: (_, record) => (
          <div className={isMineMode ? "grid w-[188px] grid-cols-[112px_68px] gap-2 pr-2" : "prototype-table-actions justify-end pr-2"}>
            {isMineMode ? (
              <>
                <div className="flex justify-start">
                  {renderInvoiceDownloadButton(record, false, "w-[112px] justify-center")}
                </div>
                {canReissueInvoice(record) && hasPermissionCode("invoice:my-invoice:reissue") ? (
                  <Button size="small" color="default" variant="filled" className="w-[68px]" onClick={() => openReissue(record)}>
                    重开
                  </Button>
                ) : <span aria-hidden="true" />}
              </>
            ) : (
              <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
                详情
              </Button>
            )}
            {(() => {
              if (isMineMode) return null;
              const rowMoreItems = moreItems(record);
              return rowMoreItems?.length ? (
                <Dropdown menu={{ items: rowMoreItems, onClick: ({ key }) => handleMore(record, key) }} trigger={["hover"]}>
                  <Button
                    aria-label="更多操作"
                    title="更多操作"
                    size="small"
                    color="default"
                    variant="filled"
                    loading={retryingRedFlushId === record.id}
                    icon={<MoreHorizontal size={14} />}
                  >
                    <span className="sr-only">更多操作</span>
                  </Button>
                </Dropdown>
              ) : null;
            })()}
          </div>
        ),
      },
    ],
    [displayExternalStatus, displayStatusLabel, invoiceColorLabel, invoiceColorType, statusVariant, user, retryingRedFlushId],
  );

  const orderDetailItemColumns: TableColumnsType<FinanceInvoiceApplicationItem> = [
    { title: "订单号", dataIndex: "orderNo", width: 170 },
    {
      title: "学员",
      dataIndex: "studentNameSnapshot",
      width: 150,
      render: (_, record) => (
        <StudentProfilePopover studentId={record.studentId} name={record.studentNameSnapshot} phone={record.phoneSnapshot} />
      ),
    },
    { title: "产品", dataIndex: "productNameSnapshot", width: 220 },
    { title: "流水号", dataIndex: "ledgerNo", width: 170 },
    { title: "开票金额", dataIndex: "invoiceAmount", width: 130, render: formatCurrency },
    { title: "已红冲", dataIndex: "redFlushedAmount", width: 130, render: formatCurrency },
    { title: "发票备注", dataIndex: "remark", width: 180, render: (value?: string) => value || "-" },
  ];
  const ledgerDetailItemColumns: TableColumnsType<FinanceInvoiceApplicationItem> = [
    { title: "流水号", dataIndex: "ledgerNo", width: 180, fixed: "left", render: (value?: string) => value || "-" },
    { title: "渠道", width: 180, render: (_, record) => getItemSnapshotText(record, "channelName", "channel_name") },
    { title: "交易对方", width: 180, render: (_, record) => getItemSnapshotText(record, "counterpartyName", "counterparty_name") },
    {
      title: "流水金额",
      width: 130,
      render: (_, record) => {
        const value = getItemSnapshotNumber(record, "ledgerAmount", "ledger_amount");
        return value === undefined ? "-" : formatCurrency(value);
      },
    },
    {
      title: "已开票金额",
      width: 130,
      render: (_, record) => {
        const value = getItemSnapshotNumber(record, "issuedAmount", "issued_amount");
        return value === undefined ? "-" : formatCurrency(value);
      },
    },
    {
      title: "审批中金额",
      width: 130,
      render: (_, record) => {
        const value = getItemSnapshotNumber(record, "approvingAmount", "approving_amount");
        return value === undefined ? "-" : formatCurrency(value);
      },
    },
    {
      title: "可开票金额",
      width: 130,
      render: (_, record) => {
        const value = getItemSnapshotNumber(record, "availableAmount", "available_amount");
        return value === undefined ? "-" : formatCurrency(value);
      },
    },
    { title: "本次开票", dataIndex: "invoiceAmount", width: 130, render: formatCurrency },
    { title: "已红冲", dataIndex: "redFlushedAmount", width: 130, render: formatCurrency },
    { title: "收款时间", width: 170, render: (_, record) => dateTimeOrDash(getItemSnapshotText(record, "occurredAt", "occurred_at")) },
  ];

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title={title} />
      <div className="prototype-filter-card">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="申请号 / 来源 / 抬头 / 税号 / 发票号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={search}
            />
          </div>
          <div>
            <label className="prototype-filter-label">来源类型</label>
            <Select
              allowClear
              placeholder="全部来源"
              value={sourceType}
              onChange={setSourceType}
              options={[
                { label: "成交订单", value: "C_ORDER" },
                { label: "成交订单批量", value: "C_ORDER_BATCH" },
                { label: "合同统一开票", value: "CONTRACT_UNIFIED" },
                { label: "渠道统一开票", value: "CHANNEL_UNIFIED" },
                { label: "红冲发票", value: "RED_FLUSH" },
              ]}
            />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select
              allowClear
              placeholder="全部状态"
              value={status}
              onChange={(value) => {
                setStatus(value);
                setStatusList(undefined);
                setPage(1);
              }}
              options={[
                { label: "待开票", value: "PENDING_ISSUE" },
                { label: "已开票", value: "ISSUED" },
                { label: "待红冲", value: "PENDING_RED_FLUSH" },
                { label: "部分红冲", value: "PARTIAL_RED_FLUSHED" },
                { label: "已红冲", value: "RED_FLUSHED" },
                { label: "异常", value: "EXCEPTION" },
              ]}
            />
          </div>
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button size="small" type={issuedRangeKey === "all" ? "primary" : "default"} onClick={applyIssuedRangeAll}>
            全部
          </Button>
          {ISSUED_RANGE_OPTIONS.map((option) => (
            <Button
              key={option.key}
              size="small"
              type={issuedRangeKey === option.key ? "primary" : "default"}
              onClick={() => applyIssuedRangeShortcut(option.key)}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={issuedRange}
          onChange={(value) => {
            setIssuedRangeKey(value ? undefined : "all");
            setIssuedRange(value as DateRangeValue);
          }}
          placeholder={["开票开始", "开票结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
          <Button color="primary" variant="filled" icon={<Download size={16} />} disabled={selectedRowKeys.length === 0} loading={exporting} onClick={() => void exportSelectedRows()}>
            批量导出
          </Button>
        </div>
      </div>
      <div className="mb-4 grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-emerald-100 bg-white px-5 py-4 shadow-sm">
          <div className="text-sm text-slate-500">已开票金额</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-600">{formatCurrency(stats.issuedAmount)}</div>
        </div>
        <div className="rounded-lg border border-amber-100 bg-white px-5 py-4 shadow-sm">
          <div className="text-sm text-slate-500">未开票金额</div>
          <div className="mt-1 text-2xl font-semibold text-amber-600">{formatCurrency(stats.unissuedAmount)}</div>
        </div>
      </div>
      <PrototypeTabs activeKey={activeTabKey} items={tabItems} onChange={handleTabChange} />
      <DataTable<FinanceInvoiceApplication>
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={items}
        rowSelection={{
          selectedRowKeys,
          onChange: setSelectedRowKeys,
        }}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          onChange: (nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          },
        }}
        scroll={{ x: 2100 }}
      />
      <Drawer
        title="开票申请详情"
        extra={detail ? renderInvoiceDownloadButton(detail, true) : null}
        width={980}
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="space-y-5">
            <DetailSection title="申请信息">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="申请人" value={<UserProfilePopover userId={detail.applicantId} name={detail.applicantName} compact />} />
              <Info label="申请模式" value={APPLICATION_MODE_LABELS[detail.applicationMode] || detail.applicationMode} />
              <Info label="批量方式" value={BATCH_INVOICE_MODE_LABELS[detail.batchInvoiceMode || ""] || detail.batchInvoiceMode || "-"} />
              {!isMineMode ? <Info label="来源类型" value={SOURCE_TYPE_LABELS[detail.sourceType] || detail.sourceType} /> : null}
              {!isMineMode ? <Info label="来源对象" value={detail.sourceNo || "-"} /> : null}
              <Info label="审批状态" value={detail.approvalInstanceId ? "已关联审批" : "-"} />
              {!isMineMode ? <Info label="申请状态" value={displayStatusLabel(detail)} /> : null}
              <Info label="创建时间" value={dateTimeOrDash(detail.createdAt)} />
            </DetailSection>
            <DetailSection title="购方与开票信息">
              <Info label="抬头类型" value={TITLE_TYPE_LABELS[detail.titleType] || detail.titleType} />
              <Info label="发票抬头" value={detail.invoiceTitle || "-"} />
              <Info label="纳税人识别号" value={detail.taxNo || "-"} />
              <Info label="身份证号" value={detail.personIdNo || "-"} />
              <Info label="发票类型" value={detail.invoiceTypeLabel || detail.invoiceType || "-"} />
              <Info label="接收手机" value={detail.buyerMobile || detail.studentMobileSnapshot || "-"} />
              <Info label="购买方电话" value={detail.buyerPhone || "-"} />
              <Info label="开票金额" value={formatCurrency(detail.invoiceAmount)} />
              <Info label="发票备注" value={detail.remark || "-"} />
            </DetailSection>
            <DetailSection title="开票主体">
              <Info label="主体名称" value={detail.invoiceSubjectName || textFromSnapshot("subjectName")} />
              <Info label="主体编码" value={textFromSnapshot("subjectCode")} />
              <Info label="销方纳税人识别号" value={textFromSnapshot("sellerTaxNo")} />
              <Info label="税控用户名" value={textFromSnapshot("taxUserName")} />
              <Info label="税收分类编码" value={textFromSnapshot("goodsCode")} />
              <Info label="默认税率" value={taxRateText} />
              <Info label="普票票种代码" value={textFromSnapshot("normalInvoiceTypeCode")} />
              <Info label="专票票种代码" value={textFromSnapshot("specialInvoiceTypeCode")} />
              <Info label="发票形式" value={PAPER_INVOICE_FLAG_LABELS[textFromSnapshot("paperInvoiceFlag")] || textFromSnapshot("paperInvoiceFlag")} />
              <Info label="自动发送PDF" value={BOOLEAN_LABELS[textFromSnapshot("autoSendPdfToStudent")] || textFromSnapshot("autoSendPdfToStudent")} />
            </DetailSection>
            <DetailSection title="开票平台与票据结果">
              <Info label="开票平台" value={displayExternalPlatform(detail.externalPlatform)} />
              <Info label="平台流水号" value={detail.externalSerialNo || "-"} />
              <Info label="平台请求ID" value={detail.externalRequestId || "-"} />
              {!isMineMode ? <Info label="平台状态" value={EXTERNAL_STATUS_LABELS[detail.externalStatus || ""] || detail.externalStatus || "-"} /> : null}
              <Info label="错误码" value={detail.externalErrorCode || "-"} />
              <Info label="错误信息" value={detail.externalErrorMessage || detail.exceptionReason || "-"} />
              <Info label="发票号码" value={detail.invoiceNo || "-"} />
              <Info label="发票代码" value={detail.invoiceCode || "-"} />
              <Info label="已开票金额" value={formatCurrency(detail.issuedAmount)} />
              <Info label="开票时间" value={dateTimeOrDash(detail.issuedAt)} />
              {!isMineMode ? <Info label="PDF状态" value={PDF_STATUS_LABELS[detail.pdfStatus || ""] || detail.pdfStatus || "-"} /> : null}
              {!isMineMode ? <Info label="PDF获取时间" value={dateTimeOrDash(detail.pdfFetchedAt)} /> : null}
              <Info
                label="电子发票"
                value={detail.eInvoiceUrl ? <a className="text-blue-600 hover:text-blue-700" href={detail.eInvoiceUrl} target="_blank" rel="noreferrer">查看电子发票</a> : "-"}
              />
              <Info label="发票二维码" value={detail.invoiceQrCode || "-"} />
            </DetailSection>
            {shouldShowBlueRedFlushInfo && !isRedFlushRecord ? (
              <DetailSection title="红冲信息">
                <Info label="红冲状态" value={detail.redFlushStatus || (detail.sourceType === "RED_FLUSH" ? "已红冲" : "-")} />
                <Info label="已红冲金额" value={formatCurrency(detail.redFlushedAmount)} />
                <Info label="红冲原因" value={detail.redFlushReason || "-"} />
                <Info label="红票号码" value={detail.redFlushInvoiceNo || "-"} />
                <Info label="红票文件" value={<InvoiceFileLinks files={detail.redFlushFiles || []} record={detail} onDownload={downloadInvoiceFile} />} />
                <Info label="红字确认单UUID" value={detail.redConfirmUuid || "-"} />
                <Info label="红字信息编号" value={detail.redInfoNo || "-"} />
                <Info label="红冲原因编码" value={detail.redIssueReason || "-"} />
                <Info label="关联红票" value={<RelatedInvoiceLinks records={relatedRedInvoices} onView={openRelatedDetail} />} />
              </DetailSection>
            ) : null}
            {shouldShowRedRecordBlueInfo ? (
              <DetailSection title="蓝票信息">
                <Info label="关联蓝票" value={<RelatedInvoiceLinks records={relatedBlueInvoices} onView={openRelatedDetail} />} />
              </DetailSection>
            ) : null}
            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <div className="h-3 w-1 rounded-full bg-slate-700" />
                  <h3 className="text-sm font-semibold text-slate-900">{isLedgerUnifiedDetail ? "开票流水明细" : "开票明细"}</h3>
                </div>
                <span className="text-xs text-slate-400">{detail.items?.length || 0} 项</span>
              </div>
              <DataTable<FinanceInvoiceApplicationItem>
                rowKey="id"
                columns={isLedgerUnifiedDetail ? ledgerDetailItemColumns : orderDetailItemColumns}
                dataSource={detail.items || []}
                pagination={false}
                scroll={{ x: isLedgerUnifiedDetail ? 1390 : 950 }}
              />
            </section>
          </div>
        ) : null}
      </Drawer>
      <Drawer
        title="关联开票详情"
        width={900}
        open={Boolean(relatedDetail)}
        onClose={() => setRelatedDetail(null)}
      >
        {relatedDetail ? <RelatedInvoiceDetail detail={relatedDetail} /> : null}
      </Drawer>
      <Drawer title="开票调用记录" width={1040} open={externalRecordsOpen} onClose={() => setExternalRecordsOpen(false)}>
        <DataTable<FinanceInvoiceExternalRecord>
          rowKey="id"
          pagination={false}
          dataSource={externalRecords}
          columns={[
            { title: "操作", dataIndex: "operationType", width: 78, fixed: "left", render: (value?: string) => OPERATION_TYPE_LABELS[value || ""] || value || "-" },
            { title: "状态", dataIndex: "status", width: 92, render: (value?: string) => EXTERNAL_STATUS_LABELS[value || ""] || value || "-" },
            { title: "流水号", dataIndex: "serialNo", width: 180 },
            { title: "请求ID", dataIndex: "requestId", width: 220 },
            { title: "错误信息", dataIndex: "errorMessage", width: 260, render: (value?: string) => value || "-" },
            { title: "完成时间", dataIndex: "completedAt", width: 180, render: dateTimeOrDash },
            { title: "提交时间", dataIndex: "submittedAt", width: 180, render: dateTimeOrDash },
          ]}
          scroll={{ x: 1190 }}
        />
      </Drawer>
      <Modal title="确认开票" open={Boolean(issuing)} onOk={() => void submitIssue()} onCancel={() => setIssuing(null)} width={640}>
        <Form form={issueForm} layout="vertical">
          <Form.Item label="发票号码" name="invoiceNo" rules={[{ required: true, message: "请输入发票号码" }]}>
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item label="发票代码" name="invoiceCode">
            <Input maxLength={128} />
          </Form.Item>
          <Form.Item label="开票时间" name="issuedAt" rules={[{ required: true, message: "请选择开票时间" }]}>
            <DatePicker showTime className="w-full" />
          </Form.Item>
          <Form.Item label="开票金额" name="issuedAmount" rules={[{ required: true, message: "请输入开票金额" }]}>
            <InputNumber min={0.01} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item label="发票文件" name="invoiceFiles">
            <FileUploader bizType="finance/invoice" maxCount={1} buttonText="上传发票" />
          </Form.Item>
          <Form.Item label="备注" name="remark">
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        title="手动冲红"
        open={Boolean(redFlushing)}
        onOk={() => void submitRedFlush()}
        onCancel={() => {
          setRedFlushing(null);
          redFlushForm.resetFields();
        }}
        width={640}
      >
        <Form form={redFlushForm} layout="vertical">
          <Form.Item label="蓝票号码">
            <Input value={redFlushing?.invoiceNo || "-"} disabled />
          </Form.Item>
          <Form.Item
            label="红冲金额"
            name="amount"
            rules={[
              { required: true, message: "请输入红冲金额" },
              {
                validator: (_, value) => {
                  const maxAmount = redFlushing ? redFlushRemainingAmount(redFlushing) : 0;
                  if (value === undefined || value === null || value === "") return Promise.resolve();
                  if (Number(value) <= 0) return Promise.reject(new Error("红冲金额必须大于 0"));
                  if (Number(value) > maxAmount) return Promise.reject(new Error(`红冲金额不能超过剩余可红冲金额 ${formatCurrency(maxAmount)}`));
                  return Promise.resolve();
                },
              },
            ]}
          >
            <InputNumber min={0.01} max={redFlushing ? redFlushRemainingAmount(redFlushing) : undefined} precision={2} className="w-full" />
          </Form.Item>
          <Form.Item
            label="红票号码"
            name="redFlushInvoiceNo"
            rules={[
              { required: true, message: "请输入红票号码" },
              { max: 128, message: "红票号码不能超过 128 个字符" },
            ]}
          >
            <Input maxLength={128} placeholder="请输入红票号码" />
          </Form.Item>
          <Form.Item
            label="红票文件"
            name="redFlushFiles"
            rules={[
              {
                validator: (_, value?: FileAsset[]) => (value?.length ? Promise.resolve() : Promise.reject(new Error("请上传红票文件"))),
              },
            ]}
          >
            <FileUploader bizType="finance/invoice-red-flush" maxCount={1} buttonText="上传红票文件" />
          </Form.Item>
          <Form.Item label="冲红原因" name="reason" rules={[{ required: true, message: "请输入冲红原因" }, { max: 1000, message: "冲红原因不能超过 1000 个字符" }]}>
            <Input.TextArea rows={3} maxLength={1000} placeholder="请输入冲红原因" />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        title="重开发票"
        open={Boolean(reissuing)}
        onOk={() => void submitReissue()}
        okText="自动红冲并重开"
        cancelText="取消"
        confirmLoading={reissueSubmitting}
        onCancel={() => {
          setReissuing(null);
          reissueForm.resetFields();
        }}
        width={760}
      >
        <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          提交后系统会按原发票全额发起线上红冲，并使用下方信息重新开票。原发票号码：{reissuing?.invoiceNo || "-"}，重开金额：{formatCurrency(reissuing?.issuedAmount)}
        </div>
        <Form form={reissueForm} layout="vertical">
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item
              label="发票类型"
              name="invoiceType"
              rules={[
                { required: true, message: "请选择发票类型" },
                {
                  validator: (_, value) => {
                    if (value === "SPECIAL" && reissueTitleType !== "ENTERPRISE") {
                      return Promise.reject(new Error("专票必须选择企业抬头"));
                    }
                    return Promise.resolve();
                  },
                },
              ]}
            >
              <Select searchMode="off" options={INVOICE_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item
              label="抬头类型"
              name="titleType"
              rules={[
                { required: true, message: "请选择抬头类型" },
                {
                  validator: (_, value) => {
                    if (reissueInvoiceType === "SPECIAL" && value !== "ENTERPRISE") {
                      return Promise.reject(new Error("专票必须选择企业抬头"));
                    }
                    return Promise.resolve();
                  },
                },
              ]}
            >
              <Select searchMode="off" options={TITLE_TYPE_OPTIONS} />
            </Form.Item>
            <Form.Item
              label="发票抬头"
              name="invoiceTitle"
              rules={[
                { required: true, message: "请输入发票抬头" },
                { max: 200, message: "发票抬头不能超过 200 个字符" },
              ]}
            >
              <Input placeholder={reissueTitleType === "ENTERPRISE" ? "请输入单位名称" : "请输入姓名"} />
            </Form.Item>
            {reissueTitleType === "ENTERPRISE" ? (
              <Form.Item
                label="纳税识别号"
                name="taxNo"
                rules={[
                  { required: true, message: "请输入纳税识别号" },
                  { max: 64, message: "纳税识别号不能超过 64 个字符" },
                  {
                    validator: (_, value) => (validateTaxNoFormat(value)
                      ? Promise.resolve()
                      : Promise.reject(new Error(TAX_NO_FORMAT_MESSAGE))),
                  },
                ]}
                normalize={(value) => normalizeTaxNo(value)}
              >
                <Input placeholder="请输入纳税识别号" />
              </Form.Item>
            ) : (
              <Form.Item
                label="身份证号"
                name="personIdNo"
                rules={[{ max: 64, message: "身份证号不能超过 64 个字符" }]}
              >
                <Input placeholder="请输入身份证号" />
              </Form.Item>
            )}
            <Form.Item
              label="接收手机号"
              name="buyerMobile"
              rules={[
                { required: true, message: "请输入接收手机号" },
                { max: 64, message: "手机号不能超过 64 个字符" },
              ]}
            >
              <Input placeholder="请输入接收手机号" />
            </Form.Item>
            <Form.Item label="接收邮箱" name="buyerEmail" rules={[{ type: "email", message: "邮箱格式不正确" }, { max: 200, message: "邮箱不能超过 200 个字符" }]}>
              <Input placeholder="请输入接收邮箱" />
            </Form.Item>
            <Form.Item label="购买方地址" name="buyerAddress" rules={[{ max: 300, message: "购买方地址不能超过 300 个字符" }]}>
              <Input placeholder="请输入购买方地址" />
            </Form.Item>
            <Form.Item label="购买方电话" name="buyerPhone" rules={[{ max: 64, message: "购买方电话不能超过 64 个字符" }]}>
              <Input placeholder="请输入购买方电话" />
            </Form.Item>
            <Form.Item label="开户银行" name="buyerBankName" rules={[{ max: 200, message: "开户银行不能超过 200 个字符" }]}>
              <Input placeholder="请输入开户银行" />
            </Form.Item>
            <Form.Item label="银行账号" name="buyerBankAccount" rules={[{ max: 128, message: "银行账号不能超过 128 个字符" }]}>
              <Input placeholder="请输入银行账号" />
            </Form.Item>
          </div>
          <Form.Item label="重开原因" name="reason" rules={[{ required: true, message: "请输入重开原因" }, { max: 1000, message: "重开原因不能超过 1000 个字符" }]}>
            <Input.TextArea rows={3} maxLength={1000} placeholder="请输入重开原因" />
          </Form.Item>
          <Form.Item label="备注" name="remark" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
            <Input.TextArea rows={2} maxLength={1000} placeholder="可填写本次重开的补充说明" />
          </Form.Item>
        </Form>
      </Modal>
      <Modal title="作废发票" open={Boolean(voiding)} onOk={() => void submitVoid()} onCancel={() => setVoiding(null)} width={640}>
        <Form form={voidForm} layout="vertical">
          <Form.Item label="作废原因" name="reason" rules={[{ required: true, message: "请输入作废原因" }]}>
            <Input.TextArea rows={3} maxLength={1000} />
          </Form.Item>
          <Form.Item label="作废凭证" name="files">
            <FileUploader bizType="finance/invoice-void" maxCount={1} buttonText="上传凭证" />
          </Form.Item>
        </Form>
      </Modal>
      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
    </div>
  );
}

function RelatedInvoiceLinks({
  records,
  onView,
}: {
  records: NonNullable<FinanceInvoiceApplication["relatedInvoices"]>["redInvoices"];
  onView: (id: number) => Promise<void>;
}) {
  if (!records.length) return "-";
  return (
    <div className="space-y-1">
      {records.map((item) => (
        <button
          key={item.id}
          type="button"
          className="block w-full rounded border border-transparent px-1 py-1 text-left text-xs leading-5 hover:border-blue-100 hover:bg-blue-50"
          onClick={() => void onView(item.id)}
        >
          <span className="min-w-0">
            <span className="font-medium">{item.applicationNo}</span>
            <span className="mx-1 text-slate-400">/</span>
            <span>{formatCurrency(item.invoiceAmount)}</span>
            <span className="mx-1 text-slate-400">/</span>
            <span>{item.sourceType === "RED_FLUSH" && item.status === "RED_FLUSHED" ? "已开票" : item.statusLabel || item.status}</span>
          </span>
        </button>
      ))}
    </div>
  );
}

function InvoiceFileLinks({
  files,
  record,
  onDownload,
}: {
  files: FileAsset[];
  record: FinanceInvoiceApplication;
  onDownload: (record: FinanceInvoiceApplication, file: FileAsset) => Promise<void>;
}) {
  if (!files.length) return "-";
  return (
    <div className="space-y-1">
      {files.map((file, index) => (
        <button
          key={file.key || file.url || file.name || index}
          type="button"
          className="block w-full rounded border border-transparent px-1 py-1 text-left text-xs leading-5 text-blue-600 hover:border-blue-100 hover:bg-blue-50"
          onClick={() => void onDownload(record, file)}
        >
          {file.name || `红票文件${index + 1}`}
        </button>
      ))}
    </div>
  );
}

function RelatedInvoiceDetail({ detail }: { detail: FinanceInvoiceApplication }) {
  const subjectSnapshot = (detail.invoiceSubjectSnapshot || {}) as Record<string, unknown>;
  const snapshotText = (key: string) => {
    const value = subjectSnapshot[key];
    return value === undefined || value === null || value === "" ? "-" : String(value);
  };
  const isRed = detail.sourceType === "RED_FLUSH" || detail.invoiceAmount < 0;
  const externalStatus = isRed && !detail.invoiceNo ? "PROCESSING" : detail.externalStatus || "";
  const statusLabel = PROCESSING_EXTERNAL_STATUSES.includes(externalStatus)
    ? EXTERNAL_STATUS_LABELS[externalStatus] || "处理中"
    : isRed && detail.status === "RED_FLUSHED" ? "已开票" : detail.statusLabel || detail.status;
  return (
    <div className="space-y-5">
      <DetailSection title="申请信息">
        <Info label="申请单号" value={detail.applicationNo} />
        <Info label="来源类型" value={SOURCE_TYPE_LABELS[detail.sourceType] || detail.sourceType} />
        <Info label="红蓝类型" value={isRed ? "红票" : "蓝票"} />
        <Info label="申请状态" value={statusLabel} />
        <Info label="创建时间" value={dateTimeOrDash(detail.createdAt)} />
      </DetailSection>
      <DetailSection title="开票信息">
        <Info label="发票抬头" value={detail.invoiceTitle || "-"} />
        <Info label="发票类型" value={detail.invoiceTypeLabel || detail.invoiceType || "-"} />
        <Info label="开票金额" value={formatCurrency(detail.invoiceAmount)} />
        <Info label="开票主体" value={detail.invoiceSubjectName || snapshotText("subjectName")} />
        <Info label="税收分类编码" value={snapshotText("goodsCode")} />
      </DetailSection>
      <DetailSection title="票据结果">
        <Info label="发票号码" value={detail.invoiceNo || "-"} />
        <Info label="发票代码" value={detail.invoiceCode || "-"} />
        <Info label="平台流水号" value={detail.externalSerialNo || "-"} />
        <Info label="开票时间" value={dateTimeOrDash(detail.issuedAt)} />
        <Info
          label="电子发票"
          value={detail.eInvoiceUrl ? <a className="text-blue-600 hover:text-blue-700" href={detail.eInvoiceUrl} target="_blank" rel="noreferrer">查看电子发票</a> : "-"}
        />
      </DetailSection>
    </div>
  );
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <div className="mb-2 flex items-center gap-2">
        <div className="h-3 w-1 rounded-full bg-slate-700" />
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      </div>
      <div className="grid grid-cols-1 gap-3 text-sm md:grid-cols-2 xl:grid-cols-3">{children}</div>
    </section>
  );
}

function Info({ label, value }: { label: string; value?: ReactNode }) {
  const displayValue = value === undefined || value === null || value === "" ? "-" : value;
  return (
    <div className="min-h-[68px] rounded border border-slate-100 bg-slate-50 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 break-words font-medium leading-5 text-slate-900">{displayValue}</div>
    </div>
  );
}

export default InvoiceApplicationPage;
