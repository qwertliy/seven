import { useEffect, useMemo, useState, type Key } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  DatePicker,
  Descriptions,
  Empty,
  Input,
  Modal,
  QRCode,
  Spin,
  Tooltip,
  message,
  type TableColumnsType,
  type TableProps,
} from "antd";
import MaskedCopyText from "@/components/MaskedCopyText";
import dayjs from "dayjs";
import type { Dayjs } from "dayjs";
import { useLocation, useNavigate } from "react-router-dom";
import {
  batchConfirmOrderTailReceivables,
  confirmCDeal,
  cancelCDealOrder,
  checkCDealPaymentQrCode,
  createBatchCDealPaymentQrCode,
  fetchCFieldOptions,
  fetchCCrmMetaOptions,
  fetchCContractDetail,
  fetchCDealDetail,
  fetchCDealHanlianSyncLogs,
  fetchCDealHanlianSyncLogDetail,
  fetchCDeals,
  fetchCOrderProductChangeCandidates,
  fetchMatchableFundLedgers,
  fetchBusinessSubjectOptions,
  exportCDeals,
  refreshCDealHanlianSync,
  signCContract,
  type BusinessSubjectItem,
  type CContractSignInitiation,
  type CDealQueryParams,
  type CPaymentHanlianSyncRecord,
  type CPaymentHanlianSyncLog,
  type FieldOptionGroups,
  type FinanceFundLedgerItem,
  type COrderItem,
  type COrderProductChangeCandidate,
  type COrderProductChangeApplication,
  type OptionItem,
} from "@/api/crm";
import {
  fetchOrganizationSiteOptions,
  type OrganizationSiteItem,
} from "@/api/auth";
import {
  fetchSystemOrderChannelOptions,
  type SystemOrderChannelOption,
} from "@/api/system";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import RefundApplicationModal from "@/pages/crm/components/RefundApplicationModal";
import OrderLedgerDrawer from "@/pages/crm/components/OrderLedgerDrawer";
import OrderApprovalHistoryDrawer from "@/pages/crm/components/OrderApprovalHistoryDrawer";
import ProductChangeApplicationDrawer from "@/pages/crm/components/ProductChangeApplicationDrawer";
import COrderFundLedgerApprovalModal from "@/pages/crm/components/COrderFundLedgerApprovalModal";
import ProductChangePaymentModal from "@/pages/crm/components/ProductChangePaymentModal";
import StudentReplacementApplicationDrawer from "@/pages/crm/components/StudentReplacementApplicationDrawer";
import COrderActions from "@/pages/crm/components/COrderActions";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import CDealImportModal from "./components/CDealImportModal";
import StudentMaterialModal from "@/pages/education/FireOperatorLifecyclePage/StudentMaterialModal";
import RebateApplicationSubmitDrawer from "@/components/finance/RebateApplicationSubmitDrawer";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import COrderStatusTag from "@/components/COrderStatusTag";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import AcademicTeacherSelect from "@/components/AcademicTeacherSelect";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import FundLedgerExactSearch from "@/components/finance/FundLedgerExactSearch";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import ProductCascadeSelector, {
  type ProductCascadeValue,
} from "@/components/ProductCascadeSelector";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import "./index.css";
import {
  cOrderStatusOptions,
  ConfirmDealModal,
  dateTimeOrDash,
  enumLabel,
  textOrDash,
  userOptions,
} from "../cCrmShared";
import {
  canApplyCOrderInvoice,
  canApplyCOrderAdvanceInvoice,
  canApplyCOrderRefund,
  canSelectCOrderForFundLedgerLink,
  canSelectCOrderForBatch,
  canStartCOrderContractSign,
  orderForAutoOnlinePayment,
} from "../cOrderActions";
import { showCOrderHeadTeacherWechatModal } from "../cOrderEffectiveNotice";

const HIDDEN_DEAL_STATUS_FILTERS = new Set(["CANCELLED", "CANCELED"]);
const DEAL_STATUS_SHORTCUTS = [
  { value: "PENDING_PAY", label: "待支付" },
  { value: "PARTIAL_PAID", label: "部分支付" },
  { value: "PENDING_EXTRA_PAYMENT", label: "产品变更待补款" },
  { value: "PAID", label: "已支付" },
  { value: "PARTIAL_REFUNDED", label: "部分退款" },
  { value: "REFUNDED", label: "已退款" },
  { value: "FREE_SERVICE", label: "免费服务订单" },
] as const;
const DEAL_STATUS_COUNT_COLOR: Record<string, string> = {
  PENDING_PAY: "text-amber-600",
  PARTIAL_PAID: "text-orange-600",
  PENDING_EXTRA_PAYMENT: "text-orange-600",
  PAID: "text-emerald-600",
  PARTIAL_REFUNDED: "text-violet-600",
  REFUNDED: "text-rose-600",
  FREE_SERVICE: "text-sky-600",
};
const INVOICE_STATUS_VARIANT: Record<
  string,
  "info" | "success" | "warning" | "danger"
> = {
  NONE: "info",
  NOT_INVOICED: "info",
  INVOICE_APPROVING: "warning",
  PARTIAL_INVOICED: "warning",
  INVOICED: "success",
};
const INVOICE_STATUS_OPTIONS = [
  { label: "未开票", value: "NOT_INVOICED" },
  { label: "开票审批中", value: "INVOICE_APPROVING" },
  { label: "部分开票", value: "PARTIAL_INVOICED" },
  { label: "已开票", value: "INVOICED" },
];

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

function syncStatusLabel(status?: string) {
  if (status === "SUCCESS") return "成功";
  if (status === "FAILED") return "失败";
  if (status === "PENDING") return "待同步";
  return textOrDash(status);
}

function orderTailAmount(order: COrderItem) {
  return Math.max(
    0,
    Number(
      order.unpaidAmount ??
        Number(order.amount || 0) - Number(order.paidAmount || 0),
    ),
  );
}

function canBatchLinkOrderTail(order: COrderItem) {
  return Boolean(
    order.status === "PARTIAL_PAID" &&
    Number(order.paidAmount || 0) > 0 &&
    orderTailAmount(order) > 0,
  );
}

function orderPaymentSubjectId(order: COrderItem) {
  if (order.receiptAccountId || order.receiptAccountSnapshot) {
    return order.receiptAccountSnapshot?.businessSubjectId;
  }
  return order.paymentBusinessSubjectId;
}

function sameReceiptSubjectAnchor(orders: COrderItem[]) {
  const receiptAccountIds = Array.from(
    new Set(orders.map((order) => order.receiptAccountId).filter(Boolean)),
  );
  const subjectIds = Array.from(
    new Set(orders.map((order) => orderPaymentSubjectId(order)).filter(Boolean)),
  );
  if (subjectIds.length > 1) {
    return { receiptAccountId: undefined, valid: false };
  }
  if (subjectIds.length === 1) {
    return { receiptAccountId: receiptAccountIds[0], valid: true };
  }
  return { receiptAccountId: receiptAccountIds[0], valid: receiptAccountIds.length <= 1 };
}

function orderOnlinePaymentAmount(order: COrderItem) {
  if (Number(order.paidAmount || 0) > 0 && Number(order.unpaidAmount || 0) > 0) {
    return Number(order.unpaidAmount || 0);
  }
  if (order.depositEnabled && Number(order.paidAmount || 0) <= 0) {
    return order.depositAmount || undefined;
  }
  return undefined;
}

function orderOnlinePaymentTitle(order?: COrderItem | null) {
  if (!order) return undefined;
  if (Number(order.paidAmount || 0) > 0 && Number(order.unpaidAmount || 0) > 0) {
    return "尾款支付";
  }
  if (order.depositEnabled && Number(order.paidAmount || 0) <= 0) {
    return "定金支付";
  }
  return undefined;
}

function successLabel(value?: boolean | null) {
  if (value === true) return "成功";
  if (value === false) return "失败";
  return "-";
}

function JsonBlock({ value }: { value: unknown }) {
  if (value === undefined || value === null) return <span>-</span>;
  return (
    <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

function HanlianSyncLogDetail({
  record,
}: {
  record: CPaymentHanlianSyncRecord;
}) {
  return (
    <div className="space-y-4">
      <Descriptions bordered size="small" column={{ xs: 1, sm: 2 }}>
        <Descriptions.Item label="收款编号">
          {textOrDash(record.orderNo)}
        </Descriptions.Item>
        <Descriptions.Item label="学员姓名">
          {textOrDash(record.studentName)}
        </Descriptions.Item>
        <Descriptions.Item label="手机号">
          {textOrDash(record.phone)}
        </Descriptions.Item>
        <Descriptions.Item label="同步场景">
          {textOrDash(record.syncScene)}
        </Descriptions.Item>
        <Descriptions.Item label="同步状态">
          {syncStatusLabel(record.status)}
        </Descriptions.Item>
        <Descriptions.Item label="学员信息">
          {successLabel(record.studentSyncSuccess)}
        </Descriptions.Item>
        <Descriptions.Item label="产品信息">
          {successLabel(record.productSyncSuccess)}
        </Descriptions.Item>
        <Descriptions.Item label="最近同步时间">
          {dateTimeOrDash(record.lastSyncedAt)}
        </Descriptions.Item>
        <Descriptions.Item label="接口地址" span={2}>
          {textOrDash(record.endpointUrl)}
        </Descriptions.Item>
        <Descriptions.Item label="响应编码">
          {textOrDash(record.responseCode)}
        </Descriptions.Item>
        <Descriptions.Item label="响应消息">
          {textOrDash(record.responseMessage)}
        </Descriptions.Item>
        <Descriptions.Item label="失败原因" span={2}>
          {textOrDash(record.lastError)}
        </Descriptions.Item>
        <Descriptions.Item label="备注" span={2}>
          {textOrDash(record.remark)}
        </Descriptions.Item>
      </Descriptions>
      <div>
        <div className="mb-2 text-sm font-medium text-slate-700">请求内容</div>
        <JsonBlock value={record.requestPayload} />
      </div>
      <div>
        <div className="mb-2 text-sm font-medium text-slate-700">响应内容</div>
        <JsonBlock value={record.responsePayload} />
      </div>
    </div>
  );
}

type DealListStats = {
  total: number;
  paidCount: number;
  unpaidCount: number;
  totalAmount: number;
  paidAmount: number;
  statusCounts: Record<string, number>;
};

const CREATED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type CreatedRangeShortcutKey = (typeof CREATED_RANGE_OPTIONS)[number]["key"];
type CreatedRangeKey = "all" | CreatedRangeShortcutKey | undefined;

type DealSearchFilters = {
  keyword?: string;
  status?: string;
  siteId?: number;
  channelId?: number;
  hasInvoice?: boolean;
  invoiceStatus?: string;
  paymentBusinessSubjectId?: number;
  productSelection?: ProductCascadeValue;
  ownerId?: number;
  teacherId?: number;
  createdAtRange: DateRangeValue;
  paidAtRange: DateRangeValue;
};

type DealSearchFilterPatch = Partial<
  Omit<DealSearchFilters, "createdAtRange" | "paidAtRange">
> & {
  createdAtRange?: DateRangeValue;
  paidAtRange?: DateRangeValue;
};

function createdRangeFor(key: CreatedRangeShortcutKey): DateRangeValue {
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

/**
 * Render C-end deal order list. The list is the source of the deal module.
 */
function CDealListPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuth();
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<COrderItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [siteOptions, setSiteOptions] = useState<OrganizationSiteItem[]>([]);
  const [channelOptions, setChannelOptions] = useState<
    SystemOrderChannelOption[]
  >([]);
  const [paymentBusinessSubjects, setPaymentBusinessSubjects] = useState<
    BusinessSubjectItem[]
  >([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [submittedFilters, setSubmittedFilters] = useState<DealSearchFilters>({
    keyword: undefined,
    status: undefined,
    siteId: undefined,
    channelId: undefined,
    hasInvoice: undefined,
    invoiceStatus: undefined,
    paymentBusinessSubjectId: undefined,
    productSelection: undefined,
    ownerId: undefined,
    teacherId: undefined,
    createdAtRange: null,
    paidAtRange: null,
  });
  const [stats, setStats] = useState<DealListStats>({
    total: 0,
    paidCount: 0,
    unpaidCount: 0,
    totalAmount: 0,
    paidAmount: 0,
    statusCounts: {},
  });
  const [statusShortcutCounts, setStatusShortcutCounts] = useState<
    Record<string, number>
  >({});
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [channelId, setChannelId] = useState<number>();
  const [hasInvoice, setHasInvoice] = useState<boolean | undefined>();
  const [invoiceStatus, setInvoiceStatus] = useState<string>();
  const [paymentBusinessSubjectId, setPaymentBusinessSubjectId] =
    useState<number>();
  const [createdRangeKey, setCreatedRangeKey] =
    useState<CreatedRangeKey>("all");
  const [createdAtRange, setCreatedAtRange] = useState<DateRangeValue>(null);
  const [paidAtRange, setPaidAtRange] = useState<DateRangeValue>(null);
  const [productSelection, setProductSelection] =
    useState<ProductCascadeValue>();
  const [ownerId, setOwnerId] = useState<number>();
  const [teacherId, setTeacherId] = useState<number>();
  const [siteId, setSiteId] = useState<number>();
  const [createdAtSortOrder, setCreatedAtSortOrder] = useState<
    "ascend" | "descend" | undefined
  >();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [exporting, setExporting] = useState(false);
  const [approvalOrder, setApprovalOrder] = useState<COrderItem | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [, setPaymentChecking] = useState(false);
  const [refundOrder, setRefundOrder] = useState<COrderItem | null>(null);
  const [productChangeOrder, setProductChangeOrder] =
    useState<COrderItem | null>(null);
  const [productChangeSourceKeyword, setProductChangeSourceKeyword] =
    useState<string>();
  const [productChangeCandidateOpen, setProductChangeCandidateOpen] =
    useState(false);
  const [productChangeCandidateKeyword, setProductChangeCandidateKeyword] =
    useState("");
  const [productChangeCandidateLoading, setProductChangeCandidateLoading] =
    useState(false);
  const [productChangeCandidates, setProductChangeCandidates] = useState<
    COrderProductChangeCandidate[]
  >([]);
  const [
    selectedProductChangeCandidateId,
    setSelectedProductChangeCandidateId,
  ] = useState<number>();
  const [productChangePaying, setProductChangePaying] =
    useState<COrderProductChangeApplication | null>(null);
  const [studentReplacementOrder, setStudentReplacementOrder] =
    useState<COrderItem | null>(null);
  const [ledgerOrder, setLedgerOrder] = useState<COrderItem | null>(null);
  const [detailOrder, setDetailOrder] = useState<COrderItem | null>(null);
  const [materialOrder, setMaterialOrder] = useState<COrderItem | null>(null);
  const [selectedOrderIds, setSelectedOrderIds] = useState<number[]>([]);
  const [selectedOrderMap, setSelectedOrderMap] = useState<Record<number, COrderItem>>({});
  const [batchRefundOpen, setBatchRefundOpen] = useState(false);
  const [batchTailOpen, setBatchTailOpen] = useState(false);
  const [selectedBatchTailLedger, setSelectedBatchTailLedger] =
    useState<FinanceFundLedgerItem | null>(null);
  const [batchTailSubmitting, setBatchTailSubmitting] = useState(false);
  const [batchTailRemark, setBatchTailRemark] = useState("");
  const [batchPaymentOpen, setBatchPaymentOpen] = useState(false);
  const [fundLedgerApprovalOpen, setFundLedgerApprovalOpen] = useState(false);
  const [batchPaymentLoading, setBatchPaymentLoading] = useState(false);
  const [batchPaymentResult, setBatchPaymentResult] = useState<{
    paymentOrderId: number;
    paymentNo: string;
    billNo: string;
    billQRCode?: string;
    expireAt?: string;
    status: string;
    amountCent?: number;
  } | null>(null);
  const [rebateOpen, setRebateOpen] = useState(false);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const [invoiceOrders, setInvoiceOrders] = useState<COrderItem[]>([]);
  const [dealOpen, setDealOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [dealSubmitting, setDealSubmitting] = useState(false);
  const [contractSigningOrderId, setContractSigningOrderId] =
    useState<number>();
  const [syncLogOpen, setSyncLogOpen] = useState(false);
  const [syncLogLoading, setSyncLogLoading] = useState(false);
  const [syncLogData, setSyncLogData] = useState<CPaymentHanlianSyncLog | null>(
    null,
  );
  const [syncLogPage, setSyncLogPage] = useState(1);
  const [syncLogPageSize, setSyncLogPageSize] = useState(10);
  const [syncLogDetailOpen, setSyncLogDetailOpen] = useState(false);
  const [syncLogDetailLoading, setSyncLogDetailLoading] = useState(false);
  const [syncLogDetailData, setSyncLogDetailData] =
    useState<CPaymentHanlianSyncLog | null>(null);
  const syncLogItems = syncLogData?.items || syncLogData?.syncRecords || [];
  const [signInitiation, setSignInitiation] =
    useState<CContractSignInitiation | null>(null);
  const openOrder = (location.state as { openOrder?: COrderItem } | null)
    ?.openOrder;
  const orderStatusFilterOptions = useMemo(
    () =>
      cOrderStatusOptions().filter(
        (option) => !HIDDEN_DEAL_STATUS_FILTERS.has(String(option.value)),
      ),
    [],
  );

  const handleStartContractSign = async (record: COrderItem) => {
    if (!record.contractId) return;
    setContractSigningOrderId(record.id);
    try {
      const response = await signCContract(record.contractId);
      setSignInitiation(response);
      messageApi.success("签署链接已生成");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发起签署失败");
    } finally {
      setContractSigningOrderId(undefined);
    }
  };

  const handleCancelOrder = (record: COrderItem) => {
    let reason = "";
    Modal.confirm({
      title: "取消订单",
      content: (
        <Input.TextArea
          rows={4}
          maxLength={500}
          showCount
          placeholder="请输入取消原因"
          onChange={(event) => {
            reason = event.target.value;
          }}
        />
      ),
      okText: "确认取消",
      cancelText: "返回",
      centered: true,
      onOk: async () => {
        try {
          const normalizedReason = reason.trim();
          if (!normalizedReason) {
            throw new Error("取消原因不能为空");
          }
          await cancelCDealOrder(record.id, { reason: normalizedReason });
          messageApi.success("订单已取消");
          setQueryKey((previous) => previous + 1);
        } catch (error) {
          messageApi.error(
            error instanceof Error ? error.message : "取消订单失败",
          );
          throw error;
        }
      },
    });
  };

  const searchProductChangeCandidates = async () => {
    const normalizedKeyword = productChangeCandidateKeyword.trim();
    if (!normalizedKeyword) {
      messageApi.warning("请输入手机号或身份证号");
      return;
    }
    setProductChangeCandidateLoading(true);
    try {
      const result = await fetchCOrderProductChangeCandidates({
        keyword: normalizedKeyword,
        page: 1,
        pageSize: 10,
      });
      setProductChangeCandidates(result.items || []);
      setSelectedProductChangeCandidateId(undefined);
      if (!result.items?.length) {
        messageApi.info("未找到可匹配的订单");
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "搜索产品变更候选订单失败");
    } finally {
      setProductChangeCandidateLoading(false);
    }
  };

  const openProductChangeFromCandidate = () => {
    const candidate = productChangeCandidates.find((item) => item.id === selectedProductChangeCandidateId);
    if (!candidate) {
      messageApi.warning("请选择需要变更的订单");
      return;
    }
    if (candidate.replaceable === false) {
      messageApi.warning(candidate.blockReason || "当前订单不可变更产品");
      return;
    }
    setProductChangeSourceKeyword(productChangeCandidateKeyword.trim());
    setProductChangeOrder(candidate as COrderItem);
    setProductChangeCandidateOpen(false);
  };

  const handlePushHanlianSync = async (record: COrderItem) => {
    try {
      const response = await refreshCDealHanlianSync(record.id);
      messageApi.success(response.success ? "推送成功" : "推送失败");
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "推送学苑失败");
    }
  };

  const handleOpenHanlianSyncLog = async (record: COrderItem) => {
    setSyncLogOpen(true);
    setSyncLogData(null);
    setSyncLogDetailData(null);
    setSyncLogDetailOpen(false);
    setSyncLogPage(1);
    setSyncLogLoading(true);
    try {
      const response = await fetchCDealHanlianSyncLogs(record.id, {
        page: 1,
        pageSize: 10,
      });
      setSyncLogData(response);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载学苑同步日志失败",
      );
    } finally {
      setSyncLogLoading(false);
    }
  };

  const handleOpenHanlianSyncDetail = async (
    record: CPaymentHanlianSyncRecord,
  ) => {
    if (!syncLogData?.order?.id) return;
    setSyncLogDetailData(null);
    setSyncLogDetailOpen(true);
    setSyncLogDetailLoading(true);
    try {
      const response = await fetchCDealHanlianSyncLogDetail(
        syncLogData.order.id,
        record.id,
      );
      setSyncLogDetailData(response);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载学苑同步详情失败",
      );
    } finally {
      setSyncLogDetailLoading(false);
    }
  };

  const handleSyncLogPageChange = async (
    nextPage: number,
    nextPageSize: number,
  ) => {
    if (!syncLogData?.order?.id) return;
    setSyncLogPage(nextPage);
    setSyncLogPageSize(nextPageSize);
    setSyncLogLoading(true);
    try {
      const response = await fetchCDealHanlianSyncLogs(syncLogData.order.id, {
        page: nextPage,
        pageSize: nextPageSize,
      });
      setSyncLogData(response);
      setSyncLogDetailData(null);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载学苑同步日志失败",
      );
    } finally {
      setSyncLogLoading(false);
    }
  };

  const handleViewSignedContract = async (record: COrderItem) => {
    if (!record.contractId) return;
    try {
      const contract = await fetchCContractDetail(record.contractId);
      setSignInitiation({
        contract,
        signUrl: "",
        expiresAt: contract.signUrlExpiresAt,
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载合同签署信息失败",
      );
    }
  };

  const syncLogPanel = syncLogLoading ? (
    <Spin spinning>
      <div />
    </Spin>
  ) : syncLogItems.length ? (
    <>
      <DataTable<CPaymentHanlianSyncRecord>
        rowKey="id"
        className="prototype-ant-table"
        columns={[
          {
            title: "同步场景",
            dataIndex: "syncScene",
            width: 150,
            render: textOrDash,
          },
          {
            title: "同步状态",
            dataIndex: "status",
            width: 120,
            render: (value?: string) => syncStatusLabel(value),
          },
          {
            title: "学员信息",
            dataIndex: "studentSyncSuccess",
            width: 110,
            render: (value?: boolean | null) => successLabel(value),
          },
          {
            title: "产品信息",
            dataIndex: "productSyncSuccess",
            width: 110,
            render: (value?: boolean | null) => successLabel(value),
          },
          {
            title: "推送时间",
            dataIndex: "lastSyncedAt",
            width: 180,
            render: dateTimeOrDash,
          },
          {
            title: "响应消息",
            dataIndex: "responseMessage",
            width: 220,
            ellipsis: true,
            render: textOrDash,
          },
          {
            title: "失败原因",
            dataIndex: "lastError",
            width: 260,
            ellipsis: true,
            render: textOrDash,
          },
          {
            title: "操作",
            key: "actions",
            width: 100,
            fixed: "right",
            render: (_, record) => (
              <div className="prototype-table-actions">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  loading={syncLogDetailLoading}
                  onClick={() => void handleOpenHanlianSyncDetail(record)}
                >
                  详情
                </Button>
              </div>
            ),
          },
        ]}
        dataSource={syncLogItems}
        pagination={{
          current: syncLogPage,
          pageSize: syncLogPageSize,
          total: syncLogData?.total || 0,
          showSizeChanger: true,
          onChange: (nextPage, nextPageSize) => {
            void handleSyncLogPageChange(nextPage, nextPageSize || 10);
          },
        }}
        scroll={{ x: 1250 }}
      />
    </>
  ) : (
    <Empty description="暂无学苑同步日志" />
  );

  const loadMeta = async () => {
    try {
      const [meta, options, sites, channels, paymentSubjects] =
        await Promise.all([
          fetchCCrmMetaOptions(),
          fetchCFieldOptions(),
          fetchOrganizationSiteOptions(),
          fetchSystemOrderChannelOptions(),
          fetchBusinessSubjectOptions(),
        ]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
      setSiteOptions(sites);
      setChannelOptions(channels);
      setPaymentBusinessSubjects(paymentSubjects);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败",
      );
    }
  };

  const buildSubmittedQueryParams = (): Omit<
    CDealQueryParams,
    "page" | "pageSize"
  > => ({
    keyword: submittedFilters.keyword || undefined,
    siteId: submittedFilters.siteId,
    channelId: submittedFilters.channelId,
    hasInvoice: submittedFilters.hasInvoice,
    paymentBusinessSubjectId: submittedFilters.paymentBusinessSubjectId,
    productId: submittedFilters.productSelection?.productId,
    certificateId: submittedFilters.productSelection?.certificateId,
    workTypeId: submittedFilters.productSelection?.workTypeId,
    workLevelId: submittedFilters.productSelection?.workLevelId,
    workDirectionId: submittedFilters.productSelection?.workDirectionId,
    ownerId: ownerScopeType === "SELF" ? undefined : submittedFilters.ownerId,
    teacherId: submittedFilters.teacherId,
    createdAtStart: submittedFilters.createdAtRange?.[0]
      ?.startOf("day")
      .toISOString(),
    createdAtEnd: submittedFilters.createdAtRange?.[1]
      ?.endOf("day")
      .toISOString(),
    paidAtStart: submittedFilters.paidAtRange?.[0]
      ?.startOf("day")
      .toISOString(),
    paidAtEnd: submittedFilters.paidAtRange?.[1]?.endOf("day").toISOString(),
    invoiceStatus: submittedFilters.invoiceStatus,
    sortField: createdAtSortOrder ? "createdAt" : undefined,
    sortOrder: createdAtSortOrder,
  });

  const downloadBlob = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const baseParams = buildSubmittedQueryParams();
      const [response, statusCountResponse] = await Promise.all([
        fetchCDeals({
          ...baseParams,
          status: submittedFilters.status,
          page,
          pageSize,
        }),
        submittedFilters.status
          ? fetchCDeals({
              ...baseParams,
              page: 1,
              pageSize: 1,
            })
          : Promise.resolve(null),
      ]);
      const statusCounts =
        statusCountResponse?.stats.statusCounts ??
        response.stats.statusCounts ??
        {};
      setItems(response.items);
      setStats({
        ...response.stats,
        statusCounts: response.stats.statusCounts ?? {},
      });
      setStatusShortcutCounts(statusCounts);
      setTotal(response.total);
      setSelectedOrderMap((previous) => {
        const next = { ...previous };
        response.items.forEach((item) => {
          next[item.id] = item;
        });
        return next;
      });
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载成交列表失败",
      );
    } finally {
      setLoading(false);
    }
  };

  const submitSearch = (patch: DealSearchFilterPatch = {}) => {
    const hasPatch = <K extends keyof DealSearchFilterPatch>(key: K) =>
      Object.prototype.hasOwnProperty.call(patch, key);
    const nextFilters: DealSearchFilters = {
      keyword: hasPatch("keyword") ? patch.keyword : keyword || undefined,
      status: hasPatch("status") ? patch.status : status,
      siteId: hasPatch("siteId") ? patch.siteId : siteId,
      channelId: hasPatch("channelId") ? patch.channelId : channelId,
      hasInvoice: hasPatch("hasInvoice") ? patch.hasInvoice : hasInvoice,
      invoiceStatus: hasPatch("invoiceStatus")
        ? patch.invoiceStatus
        : invoiceStatus,
      paymentBusinessSubjectId: hasPatch("paymentBusinessSubjectId")
        ? patch.paymentBusinessSubjectId
        : paymentBusinessSubjectId,
      productSelection: hasPatch("productSelection")
        ? patch.productSelection
        : productSelection,
      ownerId: hasPatch("ownerId") ? patch.ownerId : ownerId,
      teacherId: hasPatch("teacherId") ? patch.teacherId : teacherId,
      createdAtRange: hasPatch("createdAtRange")
        ? patch.createdAtRange
        : createdAtRange,
      paidAtRange: hasPatch("paidAtRange") ? patch.paidAtRange : paidAtRange,
    };
    setSubmittedFilters(nextFilters);
    setSelectedOrderIds([]);
    setSelectedOrderMap({});
    setPage(1);
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    void loadData();
  }, [
    page,
    pageSize,
    queryKey,
    ownerScopeType,
    createdAtSortOrder,
    submittedFilters,
  ]);

  useEffect(() => {
    if (!openOrder?.id) return;
    let active = true;
    const openAndSign = async () => {
      try {
        const latest = await fetchCDealDetail(openOrder.id);
        if (!active) return;
        const nextOrder = {
          ...latest.order,
          paymentBusinessSubjectId: openOrder.paymentBusinessSubjectId,
          paymentBusinessSubjectName: openOrder.paymentBusinessSubjectName,
        };
        setDetailOrder(nextOrder);
        if (nextOrder.contractId) {
          if (nextOrder.signStatus === "SIGNED") {
            await handleViewSignedContract(nextOrder);
          } else if (canStartCOrderContractSign(nextOrder)) {
            await handleStartContractSign(nextOrder);
          } else {
            messageApi.info("合同已生成，待审批通过后再发起签署");
          }
        }
        setQueryKey((previous) => previous + 1);
      } catch (error) {
        if (!active) return;
        messageApi.error(
          error instanceof Error ? error.message : "加载成交详情失败",
        );
      } finally {
        if (active) {
          navigate(location.pathname, { replace: true, state: null });
        }
      }
    };
    void openAndSign();
    return () => {
      active = false;
    };
  }, [location.pathname, navigate, openOrder?.id]);

  const columns: TableColumnsType<COrderItem> = useMemo(() => {
    return [
      {
        title: "订单编号",
        dataIndex: "orderNo",
        fixed: "left",
        width: 180,
        render: (value: string | undefined, record) => (
          <Button
            type="link"
            size="small"
            className="h-auto px-0 text-left"
            onClick={() => navigate(`/crm/deals/${record.id}`)}
          >
            {value || "-"}
          </Button>
        ),
      },
      {
        title: "客户姓名",
        dataIndex: "customerName",
        fixed: "left",
        width: 130,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId}
            name={record.customerName}
            phone={record.phone}
            maskPhone={true}
          />
        ),
      },
      {
        title: "报名项目",
        dataIndex: "productName",
        fixed: "left",
        width: 240,
        ellipsis: { showTitle: false },
        render: (value?: string) => (
          <Tooltip placement="topLeft" title={value || "-"}>
            <span>{value || "-"}</span>
          </Tooltip>
        ),
      },
      {
        title: "班主任",
        dataIndex: "headTeacher",
        width: 150,
        render: (_, record) =>
          record.headTeacher ? (
            <UserProfilePopover
              userId={record.headTeacher.id}
              name={record.headTeacher.name || undefined}
            />
          ) : (
            "-"
          ),
      },
      {
        title: "身份证号",
        dataIndex: "idCardNo",
        fixed: "left",
        width: 190,
        render: (value?: string) => (
          <MaskedCopyText
            value={value}
            masked
            maskType="idCard"
            tooltipTitle="点击复制身份证号"
            copySuccessMessage="身份证号已复制"
            copyErrorMessage="复制身份证号失败"
          />
        ),
      },
      {
        title: "成交金额",
        dataIndex: "amount",
        width: 130,
        render: (value?: number) => (
          <span className="font-semibold text-emerald-600">
            {formatCurrency(value)}
          </span>
        ),
      },
      {
        title: "订单状态",
        dataIndex: "status",
        width: 160,
        render: (value: string | undefined, record) => (
          <COrderStatusTag
            status={value}
            refundStatus={record.refundStatus}
            orderEffectStatus={record.orderEffectStatus}
            orderEffectReason={record.orderEffectReason}
            paidAmount={record.paidAmount}
            refundedAmount={record.refundedAmount}
            depositEnabled={record.depositEnabled}
          />
        ),
      },
      {
        title: "成交渠道",
        dataIndex: "channelName",
        width: 160,
        render: textOrDash,
      },
      {
        title: "成交站点",
        dataIndex: "siteName",
        width: 150,
        render: textOrDash,
      },
      {
        title: "已收金额",
        dataIndex: "paidAmount",
        width: 130,
        render: formatCurrency,
      },
      {
        title: "开票状态",
        dataIndex: "invoiceStatus",
        width: 170,
        render: (_value: string | undefined, record) => {
          const approvingAmount = Number(record.approvingInvoiceAmount || 0);
          const issuedAmount = Number(record.issuedInvoiceAmount || 0);
          const paidAmount = Number(record.paidAmount || 0);
          const baseAmount =
            record.paymentStatus === "UNPAID"
              ? Number(record.amount || 0)
              : paidAmount;
          const availableAmount = Math.max(
            0,
            baseAmount - issuedAmount - approvingAmount,
          );
          const statusValue =
            approvingAmount > 0
              ? "INVOICE_APPROVING"
              : issuedAmount <= 0
                ? "NOT_INVOICED"
                : baseAmount > 0 && issuedAmount >= baseAmount
                  ? "INVOICED"
                  : "PARTIAL_INVOICED";
          const invoiceAmountTooltip =
            issuedAmount > 0 || approvingAmount > 0 ? (
              <div className="flex flex-col gap-1 px-1 py-0.5 text-xs leading-5 text-slate-600">
                <div>已开 {formatCurrency(issuedAmount)}</div>
                <div>审批中 {formatCurrency(approvingAmount)}</div>
                <div>可开 {formatCurrency(availableAmount)}</div>
              </div>
            ) : null;
          const statusTag = (
            <div className="inline-flex">
              <StatusTag
                variant={
                  approvingAmount > 0 && statusValue !== "INVOICED"
                    ? "warning"
                    : INVOICE_STATUS_VARIANT[statusValue] || "info"
                }
                label={
                  approvingAmount > 0 && statusValue === "NOT_INVOICED"
                    ? "开票审批中"
                    : enumLabel({}, "C_INVOICE_STATUS", statusValue)
                }
              />
            </div>
          );
          return invoiceAmountTooltip ? (
            <Tooltip
              placement="topLeft"
              color="#ffffff"
              overlayClassName="c-deal-invoice-tooltip"
              title={invoiceAmountTooltip}
            >
              {statusTag}
            </Tooltip>
          ) : (
            statusTag
          );
        },
      },
      {
        title: "审批",
        dataIndex: "latestApproval",
        width: 180,
        render: (_, record) => {
          if (!record.latestApproval) return "-";
          return (
            <Button
              type="link"
              size="small"
              className="h-auto px-0"
              onClick={() => setApprovalOrder(record)}
            >
              <ApprovalStatusTag
                status={record.latestApproval.status}
                labelPrefix={record.latestApproval.bizTypeLabel || "审批"}
              />
            </Button>
          );
        },
      },
      {
        title: "支付时间",
        dataIndex: "paidAt",
        width: 180,
        render: dateTimeOrDash,
      },
      {
        title: "合同编号",
        dataIndex: "contractNo",
        width: 260,
        render: textOrDash,
      },
      {
        title: "合同状态",
        dataIndex: "contractStatus",
        width: 120,
        render: (value?: string) => enumLabel({}, "C_CONTRACT_STATUS", value),
      },
      {
        title: "签署状态",
        dataIndex: "signStatus",
        width: 120,
        render: (value?: string) => enumLabel({}, "C_SIGN_STATUS", value),
      },
      {
        title: "负责人",
        dataIndex: "ownerName",
        width: 150,
        render: (_, record) => (
          <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
        ),
      },
      {
        title: "创建时间",
        dataIndex: "createdAt",
        width: 180,
        sorter: true,
        sortOrder: createdAtSortOrder,
        render: dateTimeOrDash,
      },
      {
        title: "操作",
        key: "actions",
        width: 150,
        fixed: "right",
        render: (_, record) => (
          <COrderActions
            order={record}
            contractSigningOrderId={contractSigningOrderId}
            onView={setDetailOrder}
            onSign={(order) => void handleStartContractSign(order)}
            onPay={(order) => void openPaymentOrder(order)}
            onCancel={handleCancelOrder}
            onRefund={setRefundOrder}
            onProductChange={setProductChangeOrder}
            onStudentReplacement={setStudentReplacementOrder}
            onLedger={setLedgerOrder}
            onMaterial={() => setMaterialOrder(record)}
            onInvoice={(order) => {
              setInvoiceOrders([order]);
              setInvoiceOpen(true);
            }}
            onHanlianSync={(order) => void handlePushHanlianSync(order)}
            onHanlianSyncLog={(order) => void handleOpenHanlianSyncLog(order)}
          />
        ),
      },
    ];
  }, [createdAtSortOrder, navigate, contractSigningOrderId]);

  const search = () => {
    submitSearch();
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setInvoiceStatus(undefined);
    setSiteId(undefined);
    setChannelId(undefined);
    setHasInvoice(undefined);
    setPaymentBusinessSubjectId(undefined);
    setProductSelection(undefined);
    setCreatedRangeKey("all");
    setCreatedAtRange(null);
    setPaidAtRange(null);
    setOwnerId(undefined);
    setTeacherId(undefined);
    setCreatedAtSortOrder(undefined);
    setPage(1);
    setSelectedOrderIds([]);
    setSelectedOrderMap({});
    setSubmittedFilters({
      keyword: undefined,
      status: undefined,
      siteId: undefined,
      channelId: undefined,
      hasInvoice: undefined,
      invoiceStatus: undefined,
      paymentBusinessSubjectId: undefined,
      productSelection: undefined,
      ownerId: undefined,
      teacherId: undefined,
      createdAtRange: null,
      paidAtRange: null,
    });
  };

  const exportData = async () => {
    setExporting(true);
    try {
      const blob = await exportCDeals({
        ...buildSubmittedQueryParams(),
        status: submittedFilters.status,
      });
      downloadBlob(
        blob,
        `成交订单列表-${new Date().toISOString().slice(0, 10)}.csv`,
      );
      messageApi.success("成交订单列表已导出");
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "导出成交订单列表失败",
      );
    } finally {
      setExporting(false);
    }
  };

  const handleTableChange: TableProps<COrderItem>["onChange"] = (
    pagination,
    _filters,
    sorter,
  ) => {
    const nextSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    setPage(pagination.current || 1);
    setPageSize(pagination.pageSize || 10);
    setCreatedAtSortOrder(
      nextSorter?.field === "createdAt"
        ? (nextSorter.order ?? undefined)
        : undefined,
    );
  };

  const handleSelectedOrdersChange = (keys: Key[], rows: COrderItem[]) => {
    setSelectedOrderIds(keys.map((key) => Number(key)));
    setSelectedOrderMap((previous) => {
      const next = { ...previous };
      rows.forEach((order) => {
        next[order.id] = order;
      });
      return next;
    });
  };

  const clearSelectedOrders = () => {
    setSelectedOrderIds([]);
    setSelectedOrderMap({});
  };

  const applyCreatedRangeAll = () => {
    const nextRange: DateRangeValue = null;
    setCreatedRangeKey("all");
    setCreatedAtRange(nextRange);
    submitSearch({ createdAtRange: nextRange });
  };

  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    const nextRange = createdRangeFor(key);
    setCreatedRangeKey(key);
    setCreatedAtRange(nextRange);
    submitSearch({ createdAtRange: nextRange });
  };

  const selectedOrders = useMemo(
    () => selectedOrderIds.map((id) => selectedOrderMap[id]).filter((order): order is COrderItem => Boolean(order)),
    [selectedOrderIds, selectedOrderMap],
  );
  const selectedOrdersCanRefund = useMemo(
    () =>
      selectedOrders.length > 0 &&
      selectedOrders.every(
        (order) =>
          canApplyCOrderRefund(order) &&
          order.operationScopes?.["crm:c-deal:refund-apply-batch"] === true,
      ),
    [selectedOrders],
  );
  const selectedOrdersCanInvoice = useMemo(
    () =>
      selectedOrders.length > 0 &&
      selectedOrders.every(
        (order) =>
          (canApplyCOrderInvoice(order) ||
            canApplyCOrderAdvanceInvoice(order)) &&
          order.operationScopes?.["crm:c-deal:invoice-apply"] === true,
      ),
    [selectedOrders],
  );
  const selectedOrdersCanBatchTail = useMemo(
    () =>
      submittedFilters.status === "PARTIAL_PAID" &&
      selectedOrders.length > 0 &&
      selectedOrders.every(canBatchLinkOrderTail),
    [selectedOrders, submittedFilters.status],
  );
  const selectedOrdersTailAmount = useMemo(
    () =>
      selectedOrders.reduce(
        (totalAmount, order) => totalAmount + orderTailAmount(order),
        0,
      ),
    [selectedOrders],
  );

  const loadBatchTailLedgers = async (ledgerNo: string) => {
    if (!selectedOrdersCanBatchTail) {
      messageApi.warning("请选择可关联尾款的部分支付订单");
      return [];
    }
    const receiptSubjectAnchor = sameReceiptSubjectAnchor(selectedOrders);
    if (!receiptSubjectAnchor.valid) {
      messageApi.warning("请选择收款主体一致的订单批量关联流水");
      return [];
    }
    if (!receiptSubjectAnchor.receiptAccountId) {
      messageApi.warning("订单未配置到账账户，无法按收款主体查询流水");
      return [];
    }
    const response = await fetchMatchableFundLedgers({
      receiptAccountId: receiptSubjectAnchor.receiptAccountId,
      ledgerNo,
      page: 1,
      pageSize: 10,
    });
    return response.items;
  };

  const openBatchTailModal = () => {
    setBatchTailOpen(true);
    setSelectedBatchTailLedger(null);
    setBatchTailRemark("");
  };

  const submitBatchTailLink = async () => {
    if (!selectedBatchTailLedger) {
      messageApi.warning("请选择要关联的到账流水");
      return;
    }
    setBatchTailSubmitting(true);
    try {
      await batchConfirmOrderTailReceivables({
        orderIds: selectedOrders.map((order) => order.id),
        fundLedgerId: selectedBatchTailLedger.id,
        remark: batchTailRemark || undefined,
      });
      messageApi.success("批量尾款流水已关联");
      setBatchTailOpen(false);
      clearSelectedOrders();
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "批量关联尾款失败",
      );
    } finally {
      setBatchTailSubmitting(false);
    }
  };

  async function openPaymentOrder(order: COrderItem) {
    setPaymentChecking(true);
    try {
      const paymentAmount = orderOnlinePaymentAmount(order);
      await checkCDealPaymentQrCode(order.id, {
        amountCent: paymentAmount ? Math.round(paymentAmount * 100) : undefined,
        expireMinutes: 30,
      });
      setPaymentOrder(order);
      return true;
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "当前订单不支持在线支付");
      return false;
    } finally {
      setPaymentChecking(false);
    }
  }

  const openBatchOnlinePayment = async () => {
    if (!selectedOrdersCanBatchTail) {
      messageApi.warning("请选择可生成尾款支付单的部分支付订单");
      return;
    }
    const subjectIds = Array.from(
      new Set(
        selectedOrders
          .map((order) => orderPaymentSubjectId(order))
          .filter(Boolean),
      ),
    );
    if (subjectIds.length > 1) {
      messageApi.warning("请选择支付主体一致的订单生成同一在线支付单");
      return;
    }
    setBatchPaymentLoading(true);
    setBatchPaymentResult(null);
    try {
      const result = await createBatchCDealPaymentQrCode({
        orderIds: selectedOrders.map((order) => order.id),
        businessSubjectId: subjectIds[0],
        expireMinutes: 30,
        remark: "统一支付尾款",
      });
      setBatchPaymentResult(result);
      setBatchPaymentOpen(true);
      messageApi.success("统一支付码已生成");
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "生成统一支付码失败",
      );
    } finally {
      setBatchPaymentLoading(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="成交列表" />
      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="成交订单" />
        <MetricCard
          value={formatCurrency(stats.totalAmount)}
          label="成交金额"
          accent="text-emerald-600"
        />
        <MetricCard
          value={formatCurrency(stats.paidAmount)}
          label="已收金额"
          accent="text-blue-600"
        />
        <MetricCard
          value={`${stats.unpaidCount}`}
          label="待支付"
          accent="text-amber-600"
        />
      </div>
      <div className="c-deal-page-actions">
        <PermissionControl permission="crm:c-order:product-change-apply">
          <Button className="c-deal-action-button" onClick={() => setProductChangeCandidateOpen(true)}>
            变更产品
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:rebate-apply">
          <Button
            className="c-deal-action-button c-deal-action-rebate"
            onClick={() => setRebateOpen(true)}
          >
            申请返费
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:create">
          <Button
            className="c-deal-action-button c-deal-action-create"
            onClick={() => setDealOpen(true)}
          >
            添加成交
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:import">
          <Button
            className="c-deal-action-button"
            onClick={() => setImportOpen(true)}
          >
            导入成交
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:export">
          <Button
            className="c-deal-action-button c-deal-action-export"
            icon={<i className="bi bi-download" />}
            loading={exporting}
            onClick={exportData}
          >
            导出
          </Button>
        </PermissionControl>
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="c-deal-filter-grid">
          <div className="c-deal-filter-keyword">
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="订单号 / 姓名 / 手机号 / 身份证号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div className="c-deal-filter-status">
            <label className="prototype-filter-label">订单状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
              options={orderStatusFilterOptions}
            />
          </div>
          <div className="c-deal-filter-invoice-status">
            <label className="prototype-filter-label">开票状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部开票状态"
              value={invoiceStatus}
              onChange={setInvoiceStatus}
              options={INVOICE_STATUS_OPTIONS}
            />
          </div>
          <div className="c-deal-filter-site">
            <label className="prototype-filter-label">站点</label>
            <Select
              allowClear
              showSearch
              placeholder="全部站点"
              value={siteId}
              onChange={setSiteId}
              options={siteOptions.map((item) => ({
                value: item.id,
                label: item.siteName,
              }))}
            />
          </div>
          <div className="c-deal-filter-channel">
            <label className="prototype-filter-label">成交渠道</label>
            <Select
              allowClear
              showSearch
              placeholder="全部成交渠道"
              value={channelId}
              onChange={(value) => setChannelId(value as number | undefined)}
              options={channelOptions.map((item) => ({
                value: item.value,
                label: item.label,
              }))}
            />
          </div>
          <div className="c-deal-filter-invoice">
            <label className="prototype-filter-label">是否开票</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部"
              value={hasInvoice}
              onChange={setHasInvoice}
              options={[
                { value: true, label: "是" },
                { value: false, label: "否" },
              ]}
            />
          </div>
          <div className="c-deal-filter-payment-subject">
            <label className="prototype-filter-label">支付主体</label>
            <Select
              allowClear
              showSearch
              placeholder="全部支付主体"
              value={paymentBusinessSubjectId}
              onChange={(value) =>
                setPaymentBusinessSubjectId(value as number | undefined)
              }
              options={paymentBusinessSubjects.map((item) => ({
                value: item.id,
                label: item.subjectName,
              }))}
            />
          </div>
          <div className="c-deal-filter-product">
            <label className="prototype-filter-label">报名项目</label>
            <ProductCascadeSelector
              placeholder="全部报名项目"
              value={productSelection}
              onChange={setProductSelection}
            />
          </div>
          <div className="c-deal-filter-date">
            <label className="prototype-filter-label">支付时间</label>
            <DatePicker.RangePicker
              size="large"
              value={paidAtRange}
              onChange={(value) => setPaidAtRange(value)}
            />
          </div>
          <div className="c-deal-filter-teacher">
            <label className="prototype-filter-label">班主任</label>
            <AcademicTeacherSelect
              allowClear
              value={teacherId}
              onChange={(value) =>
                setTeacherId(Array.isArray(value) ? value[0] : value)
              }
              placeholder="全部班主任"
            />
          </div>
          {ownerScopeType !== "SELF" ? (
            <div className="c-deal-filter-owner">
              <label className="prototype-filter-label">负责人</label>
              <Select
                allowClear
                placeholder="全部负责人"
                value={ownerId}
                onChange={setOwnerId}
                options={userOptions(users)}
              />
            </div>
          ) : null}
        </div>
      </div>
      <div className="c-deal-created-shortcut-bar">
        <div className="c-deal-created-shortcut-left">
          <div className="flex flex-wrap gap-2">
            <Button
              size="small"
              type={createdRangeKey === "all" ? "primary" : "default"}
              onClick={applyCreatedRangeAll}
            >
              全部
            </Button>
            {CREATED_RANGE_OPTIONS.map((option) => (
              <Button
                key={option.key}
                size="small"
                type={createdRangeKey === option.key ? "primary" : "default"}
                onClick={() => applyCreatedRangeShortcut(option.key)}
              >
                {option.label}
              </Button>
            ))}
          </div>
          <DatePicker.RangePicker
            className="c-deal-created-range-picker"
            value={createdAtRange}
            onChange={(value) => {
              setCreatedRangeKey(value ? undefined : "all");
              setCreatedAtRange(value as DateRangeValue);
            }}
            placeholder={["创建开始", "创建结束"]}
          />
        </div>
        <div className="c-deal-shortcut-status-section">
          <div className="c-deal-shortcut-status-row">
            <div className="flex flex-wrap gap-2">
              <Button
                size="small"
                type={!status ? "primary" : "default"}
                onClick={() => {
                  setStatus(undefined);
                  submitSearch({ status: undefined });
                }}
              >
                全部
              </Button>
              {DEAL_STATUS_SHORTCUTS.map((option) => (
                <Button
                  key={option.value}
                  size="small"
                  type={status === option.value ? "primary" : "default"}
                  onClick={() => {
                    setStatus(option.value);
                    submitSearch({ status: option.value });
                  }}
                >
                  {option.label}
                  <span
                    className={`ml-1 text-xs font-medium ${DEAL_STATUS_COUNT_COLOR[option.value] || "text-slate-500"}`}
                  >
                    ({statusShortcutCounts[option.value] || 0})
                  </span>
                </Button>
              ))}
            </div>
            <div className="c-deal-created-shortcut-actions">
              <Button type="primary" onClick={search}>
                查询
              </Button>
              <Button onClick={resetSearch}>重置</Button>
            </div>
          </div>
        </div>
      </div>
      <div className="prototype-table-card">
        {selectedOrders.length > 0 ? (
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-blue-100 bg-blue-50 px-4 py-3">
            <div className="text-sm text-slate-700">
              已选择{" "}
              <span className="font-semibold text-blue-600">
                {selectedOrders.length}
              </span>{" "}
              条成交订单
            </div>
            <div className="flex flex-wrap gap-2">
              <PermissionControl permission="crm:c-deal:refund-apply-batch">
                <Button
                  size="small"
                  disabled={!selectedOrdersCanRefund}
                  onClick={() => setBatchRefundOpen(true)}
                >
                  批量退款
                </Button>
              </PermissionControl>
              <PermissionControl permission="crm:c-deal:invoice-apply-batch">
                <Button
                  size="small"
                  type="primary"
                  disabled={!selectedOrdersCanInvoice}
                  onClick={() => {
                    setInvoiceOrders(selectedOrders);
                    setInvoiceOpen(true);
                  }}
                >
                  批量开票
                </Button>
              </PermissionControl>
              <PermissionControl permission="crm:c-deal:fund-ledger-apply">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  disabled={
                    !selectedOrders.some(
                      (order) =>
                        order.dealPayMethod === "BANK_TRANSFER" &&
                        order.paymentStatus === "UNPAID",
                    )
                  }
                  onClick={() => setFundLedgerApprovalOpen(true)}
                >
                  关联流水
                </Button>
              </PermissionControl>
              {submittedFilters.status === "PARTIAL_PAID" ? (
                <PermissionControl permission="finance:receivable:confirm-income">
                  <Button
                    size="small"
                    type="primary"
                    disabled={!selectedOrdersCanBatchTail}
                    onClick={openBatchTailModal}
                  >
                    批量关联流水
                  </Button>
                </PermissionControl>
              ) : null}
              {submittedFilters.status === "PARTIAL_PAID" ? (
                <PermissionControl permission="crm:c-deal:pay">
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    disabled={!selectedOrdersCanBatchTail}
                    onClick={() => void openBatchOnlinePayment()}
                  >
                    统一支付
                  </Button>
                </PermissionControl>
              ) : null}
              <Button size="small" onClick={clearSelectedOrders}>
                清空选择
              </Button>
            </div>
          </div>
        ) : null}
        <DataTable<COrderItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          rowSelection={{
            selectedRowKeys: selectedOrderIds,
            onChange: handleSelectedOrdersChange,
            getCheckboxProps: (record) => ({
              disabled:
                submittedFilters.status === "PARTIAL_PAID"
                  ? !canBatchLinkOrderTail(record)
                  : !(
                      canSelectCOrderForBatch(record) ||
                      canSelectCOrderForFundLedgerLink(record) ||
                      canApplyCOrderAdvanceInvoice(record) ||
                      canApplyCOrderInvoice(record)
                    ),
            }),
          }}
          scroll={{ x: 2180 }}
          onChange={handleTableChange}
        />
      </div>
      <Modal
        destroyOnHidden
        open={batchTailOpen}
        width={860}
        title="批量关联尾款流水"
        okText="确认关联"
        cancelText="关闭"
        confirmLoading={batchTailSubmitting}
        onCancel={() => setBatchTailOpen(false)}
        onOk={submitBatchTailLink}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-3">
            <div>
              <div className="text-xs text-slate-500">订单数量</div>
              <div className="mt-1 font-medium text-slate-800">
                {selectedOrders.length} 单
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">待关联尾款</div>
              <div className="mt-1 font-medium text-slate-800">
                {formatCurrency(selectedOrdersTailAmount)}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-500">收款主体 / 到账账户</div>
              <div className="mt-1 font-medium text-slate-800">
                {selectedOrders[0]?.receiptAccountSnapshot
                  ? [
                      selectedOrders[0].receiptAccountSnapshot.businessSubjectName,
                      selectedOrders[0].receiptAccountSnapshot.accountName,
                      selectedOrders[0].receiptAccountSnapshot.bankName,
                      selectedOrders[0].receiptAccountSnapshot.accountNoMasked,
                    ]
                      .filter(Boolean)
                      .join(" / ")
                  : "-"}
              </div>
            </div>
          </div>
          <FundLedgerExactSearch
            value={selectedBatchTailLedger}
            onChange={setSelectedBatchTailLedger}
            loadLedgers={loadBatchTailLedgers}
            minUnsettledAmount={selectedOrdersTailAmount}
            disabled={!selectedOrdersCanBatchTail}
            emptyDescription="请输入完整流水号后搜索可批量关联尾款流水"
          />
          <Input.TextArea
            rows={3}
            maxLength={500}
            showCount
            placeholder="备注"
            value={batchTailRemark}
            onChange={(event) => setBatchTailRemark(event.target.value)}
          />
        </div>
      </Modal>
      <Modal
        destroyOnHidden
        open={batchPaymentOpen}
        width={560}
        title="统一支付"
        footer={[
          <Button key="close" onClick={() => setBatchPaymentOpen(false)}>
            关闭
          </Button>,
          <Button
            key="refresh"
            type="primary"
            onClick={() => {
              setBatchPaymentOpen(false);
              clearSelectedOrders();
              setQueryKey((previous) => previous + 1);
            }}
          >
            刷新列表
          </Button>,
        ]}
        onCancel={() => setBatchPaymentOpen(false)}
      >
        <Spin spinning={batchPaymentLoading}>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm">
              <div>
                <div className="text-xs text-slate-500">订单数量</div>
                <div className="mt-1 font-medium text-slate-800">
                  {selectedOrders.length} 单
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付金额</div>
                <div className="mt-1 font-medium text-slate-800">
                  {formatCurrency(
                    (batchPaymentResult?.amountCent ||
                      Math.round(selectedOrdersTailAmount * 100)) / 100,
                  )}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付单号</div>
                <div className="mt-1 font-medium text-slate-800">
                  {batchPaymentResult?.paymentNo || "-"}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">有效期至</div>
                <div className="mt-1 font-medium text-slate-800">
                  {dateTimeOrDash(batchPaymentResult?.expireAt)}
                </div>
              </div>
            </div>
            {batchPaymentResult?.billQRCode ? (
              <div className="flex flex-col items-center gap-3 rounded-[8px] border border-slate-100 bg-white p-4">
                <QRCode value={batchPaymentResult.billQRCode} size={240} />
                <div className="text-sm text-slate-500">
                  学员扫码后将按所选订单尾款自动分摊入账
                </div>
              </div>
            ) : (
              <Empty
                description={
                  batchPaymentLoading ? "正在生成支付码" : "暂无支付码"
                }
              />
            )}
          </div>
        </Spin>
      </Modal>
      <Modal
        destroyOnHidden
        open={productChangeCandidateOpen}
        width={920}
        title="选择产品变更原订单"
        okText="继续变更"
        cancelText="关闭"
        onCancel={() => setProductChangeCandidateOpen(false)}
        onOk={openProductChangeFromCandidate}
      >
        <div className="space-y-4">
          <div className="flex gap-2">
            <Input
              allowClear
              value={productChangeCandidateKeyword}
              placeholder="请输入手机号或身份证号"
              onChange={(event) => setProductChangeCandidateKeyword(event.target.value)}
              onPressEnter={() => void searchProductChangeCandidates()}
            />
            <Button type="primary" loading={productChangeCandidateLoading} onClick={() => void searchProductChangeCandidates()}>
              搜索
            </Button>
          </div>
          <DataTable<COrderProductChangeCandidate>
            rowKey="id"
            size="small"
            className="prototype-ant-table"
            loading={productChangeCandidateLoading}
            columns={[
              { title: "订单编号", dataIndex: "orderNo", width: 170, fixed: "left" },
              { title: "学员", dataIndex: "customerName", width: 120 },
              { title: "手机号", dataIndex: "phone", width: 130 },
              { title: "身份证号", dataIndex: "idCardNo", width: 170, render: (value?: string) => value || "-" },
              { title: "产品", dataIndex: "productName", width: 220 },
              { title: "订单金额", dataIndex: "amount", width: 120, render: (value?: number) => formatCurrency(value) },
              { title: "所属人", dataIndex: "ownerName", width: 120, render: (value?: string, record?: COrderProductChangeCandidate) => record?.ownerId || value ? <UserProfilePopover userId={record?.ownerId} name={value} /> : "-" },
              {
                title: "状态",
                dataIndex: "status",
                width: 160,
                render: (_value?: string, record?: COrderProductChangeCandidate) => record ? (
                  <COrderStatusTag
                    status={record.status}
                    orderEffectStatus={record.orderEffectStatus}
                    orderEffectReason={record.orderEffectReason}
                    paidAmount={record.paidAmount}
                  />
                ) : "-",
              },
              {
                title: "可变更",
                dataIndex: "replaceable",
                width: 160,
                render: (value?: boolean, record?: COrderProductChangeCandidate) => value === false ? (
                  <span className="text-rose-600">{record?.blockReason || "不可变更"}</span>
                ) : (
                  <span className="text-emerald-600">可变更</span>
                ),
              },
            ]}
            dataSource={productChangeCandidates}
            pagination={false}
            scroll={{ x: 1250 }}
            rowSelection={{
              type: "radio",
              selectedRowKeys: selectedProductChangeCandidateId ? [selectedProductChangeCandidateId] : [],
              getCheckboxProps: (record) => ({
                disabled: record.replaceable === false,
              }),
              onChange: (keys) => setSelectedProductChangeCandidateId(Number(keys[0])),
            }}
          />
        </div>
      </Modal>
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        paymentAmount={paymentOrder ? orderOnlinePaymentAmount(paymentOrder) : undefined}
        paymentTitle={orderOnlinePaymentTitle(paymentOrder)}
        onClose={() => setPaymentOrder(null)}
        onViewSignedContract={(order) => void handleViewSignedContract(order)}
        onPaid={async () => {
          await loadData();
          setPaymentOrder(null);
          messageApi.success("订单支付成功");
        }}
      />
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
        onNextPayment={() => setSignInitiation(null)}
      />
      <RefundApplicationModal
        open={Boolean(refundOrder)}
        order={refundOrder}
        onClose={() => setRefundOrder(null)}
        onSubmitted={loadData}
      />
      <RefundApplicationModal
        open={batchRefundOpen}
        order={null}
        orders={selectedOrders}
        onClose={() => setBatchRefundOpen(false)}
        onSubmitted={async () => {
          await loadData();
          clearSelectedOrders();
          setBatchRefundOpen(false);
        }}
      />
      <OrderLedgerDrawer
        open={Boolean(ledgerOrder)}
        order={ledgerOrder}
        onClose={() => setLedgerOrder(null)}
      />
      <ProductChangeApplicationDrawer
        open={Boolean(productChangeOrder)}
        order={productChangeOrder}
        users={users}
        defaultInternalReferrerId={user?.id}
        sourceKeyword={productChangeSourceKeyword}
        onClose={() => {
          setProductChangeOrder(null);
          setProductChangeSourceKeyword(undefined);
        }}
        onSuccess={(item) => {
          setProductChangeOrder(null);
          setProductChangeSourceKeyword(undefined);
          void loadData();
          if (Number(item.extraPaymentAmount || 0) > 0) {
            setProductChangePaying(item);
          }
        }}
      />
      <ProductChangePaymentModal
        open={Boolean(productChangePaying)}
        item={productChangePaying}
        onClose={() => setProductChangePaying(null)}
        onPaid={(item) => {
          setProductChangePaying(null);
          void loadData();
          if (detailOrder?.id === item.orderId) {
            setDetailOrder(null);
          }
        }}
      />
      <StudentReplacementApplicationDrawer
        open={Boolean(studentReplacementOrder)}
        order={studentReplacementOrder}
        onClose={() => setStudentReplacementOrder(null)}
        onSubmitted={loadData}
      />
      <COrderDetailDrawer
        open={Boolean(detailOrder)}
        order={detailOrder}
        onClose={() => setDetailOrder(null)}
        onPay={async (order) => {
          const opened = await openPaymentOrder(order);
          if (opened) {
            setDetailOrder(null);
          }
          return opened;
        }}
      />
      <StudentMaterialModal
        open={Boolean(materialOrder)}
        mode="fill"
        record={materialOrder}
        source="student"
        onClose={() => setMaterialOrder(null)}
      />
      <OrderApprovalHistoryDrawer
        open={Boolean(approvalOrder)}
        order={approvalOrder}
        onClose={() => setApprovalOrder(null)}
      />
      <RebateApplicationSubmitDrawer
        open={rebateOpen}
        onClose={() => setRebateOpen(false)}
        onSubmitted={loadData}
      />
      <InvoiceApprovalSubmitDrawer
        open={invoiceOpen}
        sourceMode="orders"
        orders={invoiceOrders}
        onClose={() => {
          setInvoiceOpen(false);
          setInvoiceOrders([]);
        }}
        onSubmitted={async () => {
          await loadData();
          clearSelectedOrders();
        }}
      />
      <COrderFundLedgerApprovalModal
        open={fundLedgerApprovalOpen}
        orders={selectedOrders.filter(
          (order) => order.dealPayMethod === "BANK_TRANSFER",
        )}
        onClose={() => setFundLedgerApprovalOpen(false)}
        onSubmitted={async () => {
          await loadData();
          setSelectedOrderIds([]);
        }}
      />
      <CDealImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImported={async () => {
          await loadData();
          setImportOpen(false);
        }}
      />
      <Modal
        destroyOnHidden
        open={syncLogOpen}
        width="92vw"
        title="学苑同步日志"
        footer={null}
        onCancel={() => {
          setSyncLogOpen(false);
          setSyncLogDetailOpen(false);
          setSyncLogDetailData(null);
        }}
      >
        {syncLogPanel}
      </Modal>
      <Modal
        destroyOnHidden
        open={syncLogDetailOpen}
        width="72vw"
        title="同步详情"
        footer={null}
        onCancel={() => {
          setSyncLogDetailOpen(false);
          setSyncLogDetailData(null);
        }}
      >
        {syncLogDetailLoading ? (
          <Spin spinning>
            <div />
          </Spin>
        ) : syncLogDetailData?.syncRecord ? (
          <HanlianSyncLogDetail record={syncLogDetailData.syncRecord} />
        ) : (
          <Empty description="暂无同步详情" />
        )}
      </Modal>
      <ConfirmDealModal
        open={dealOpen}
        loading={dealSubmitting}
        sourceType="manual"
        fieldOptions={fieldOptions}
        onCancel={() => setDealOpen(false)}
        onSubmit={async (payload) => {
          setDealSubmitting(true);
          try {
            const result = await confirmCDeal(payload);
            const autoPaymentOrder = hasPermission(user, "crm:c-deal:pay")
              ? orderForAutoOnlinePayment(
                  result.order,
                  payload,
                  result.requiresApproval,
                )
              : null;
            const shouldWaitApproval = Boolean(
              result.requiresApproval || payload.serviceFirst || result.order.serviceFirst,
            );
            showCOrderHeadTeacherWechatModal(result.order);
            messageApi.success(
              shouldWaitApproval
                ? "成交已添加，待审批"
                : autoPaymentOrder
                  ? "成交已添加，已进入在线支付"
                  : "成交已添加",
            );
            setDealOpen(false);
            if (autoPaymentOrder) {
              void openPaymentOrder(autoPaymentOrder);
              setQueryKey((previous) => previous + 1);
            } else if (
              !shouldWaitApproval &&
              result.order.paymentStatus === "PARTIAL" &&
              ["ONLINE", "SCAN_PAY"].includes(result.order.dealPayMethod || payload.dealPayMethod || "ONLINE")
            ) {
              void openPaymentOrder(result.order);
            } else {
              navigate("/crm/deals", {
                state: {
                  openOrder: {
                    ...result.order,
                    paymentBusinessSubjectId:
                      payload.dealPayMethod !== "BANK_TRANSFER" &&
                      payload.dealPayMethod !== "FREE_SERVICE"
                        ? payload.businessSubjectId
                        : undefined,
                  },
                },
              });
            }
          } catch (error) {
            messageApi.error(
              error instanceof Error ? error.message : "添加成交失败",
            );
          } finally {
            setDealSubmitting(false);
          }
        }}
      />
    </div>
  );
}

export default CDealListPage;
