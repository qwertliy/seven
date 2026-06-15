import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, DatePicker, Dropdown, Input, Tooltip, message, type MenuProps, type TableColumnsType, type TableProps } from "antd";
import dayjs from "dayjs";
import type { Dayjs } from "dayjs";
import { useNavigate } from "react-router-dom";
import {
  confirmCDeal,
  fetchCFieldOptions,
  fetchCCrmMetaOptions,
  fetchCDeals,
  signCContract,
  type CContractSignInitiation,
  type FieldOptionGroups,
  type COrderItem,
  type OptionItem,
} from "@/api/crm";
import { fetchOrganizationSiteOptions, type OrganizationSiteItem } from "@/api/auth";
import { fetchSystemOrderChannelOptions, type SystemOrderChannelOption } from "@/api/system";
import ChinaumsPaymentModal from "@/pages/crm/components/ChinaumsPaymentModal";
import RefundApplicationModal from "@/pages/crm/components/RefundApplicationModal";
import OrderLedgerDrawer from "@/pages/crm/components/OrderLedgerDrawer";
import OrderApprovalHistoryDrawer from "@/pages/crm/components/OrderApprovalHistoryDrawer";
import ProductChangeApplicationDrawer from "@/pages/crm/components/ProductChangeApplicationDrawer";
import StudentReplacementApplicationDrawer from "@/pages/crm/components/StudentReplacementApplicationDrawer";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import RebateApplicationSubmitDrawer from "@/components/finance/RebateApplicationSubmitDrawer";
import InvoiceApprovalSubmitDrawer from "@/components/finance/InvoiceApprovalSubmitDrawer";
import SupplierExpenseApplicationSubmitDrawer from "@/components/finance/SupplierExpenseApplicationSubmitDrawer";
import COrderStatusTag from "@/components/COrderStatusTag";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import StatusTag from "@/components/StatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import useAuth from "@/components/auth/useAuth";
import { hasPermission } from "@/components/auth/permission";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import ProductCascadeSelector, { type ProductCascadeValue } from "@/components/ProductCascadeSelector";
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
import { canShowCOrderOnlinePay, canStartCOrderContractSign } from "../cOrderActions";

const ACTIVE_REFUND_STATUSES = ["PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"];
const HIDDEN_DEAL_STATUS_FILTERS = new Set(["CANCELLED", "CANCELED"]);
const INVOICE_STATUS_VARIANT: Record<string, "info" | "success" | "warning" | "danger"> = {
  NONE: "info",
  NOT_INVOICED: "info",
  INVOICE_APPROVING: "warning",
  PARTIAL_INVOICED: "warning",
  INVOICED: "success",
};

type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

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
  productSelection?: ProductCascadeValue;
  ownerId?: number;
  createdAtRange: DateRangeValue;
  paidAtRange: DateRangeValue;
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
  const [messageApi, contextHolder] = message.useMessage();
  const { user } = useAuth();
  const [items, setItems] = useState<COrderItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [siteOptions, setSiteOptions] = useState<OrganizationSiteItem[]>([]);
  const [channelOptions, setChannelOptions] = useState<SystemOrderChannelOption[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [ownerScopeType, setOwnerScopeType] = useState("SELF");
  const [submittedFilters, setSubmittedFilters] = useState<DealSearchFilters>({
    keyword: undefined,
    status: undefined,
    siteId: undefined,
    channelId: undefined,
    hasInvoice: undefined,
    productSelection: undefined,
    ownerId: undefined,
    createdAtRange: null,
    paidAtRange: null,
  });
  const [stats, setStats] = useState({
    total: 0,
    paidCount: 0,
    unpaidCount: 0,
    totalAmount: 0,
    paidAmount: 0,
  });
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [channelId, setChannelId] = useState<number>();
  const [hasInvoice, setHasInvoice] = useState<boolean | undefined>();
  const [createdRangeKey, setCreatedRangeKey] = useState<CreatedRangeKey>("all");
  const [createdAtRange, setCreatedAtRange] = useState<DateRangeValue>(null);
  const [paidAtRange, setPaidAtRange] = useState<DateRangeValue>(null);
  const [productSelection, setProductSelection] = useState<ProductCascadeValue>();
  const [ownerId, setOwnerId] = useState<number>();
  const [siteId, setSiteId] = useState<number>();
  const [createdAtSortOrder, setCreatedAtSortOrder] = useState<"ascend" | "descend" | undefined>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [approvalOrder, setApprovalOrder] = useState<COrderItem | null>(null);
  const [paymentOrder, setPaymentOrder] = useState<COrderItem | null>(null);
  const [refundOrder, setRefundOrder] = useState<COrderItem | null>(null);
  const [productChangeOrder, setProductChangeOrder] = useState<COrderItem | null>(null);
  const [studentReplacementOrder, setStudentReplacementOrder] = useState<COrderItem | null>(null);
  const [ledgerOrder, setLedgerOrder] = useState<COrderItem | null>(null);
  const [detailOrder, setDetailOrder] = useState<COrderItem | null>(null);
  const [selectedOrderIds, setSelectedOrderIds] = useState<number[]>([]);
  const [batchRefundOpen, setBatchRefundOpen] = useState(false);
  const [rebateOpen, setRebateOpen] = useState(false);
  const [supplierExpenseOpen, setSupplierExpenseOpen] = useState(false);
  const [invoiceOpen, setInvoiceOpen] = useState(false);
  const [invoiceOrders, setInvoiceOrders] = useState<COrderItem[]>([]);
  const [dealOpen, setDealOpen] = useState(false);
  const [dealSubmitting, setDealSubmitting] = useState(false);
  const [contractSigningOrderId, setContractSigningOrderId] = useState<number>();
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const orderStatusFilterOptions = useMemo(
    () => cOrderStatusOptions().filter((option) => !HIDDEN_DEAL_STATUS_FILTERS.has(String(option.value))),
    [],
  );

  const remainingRefundAmount = (record: COrderItem) =>
    Math.max(0, Number(record.paidAmount || 0) - Number(record.refundedAmount || 0));
  const canApplyRefund = (record: COrderItem) =>
    record.status !== "PENDING_PAY" &&
    record.status !== "CANCELLED" &&
    record.status !== "CANCELED" &&
    Number(record.paidAmount || 0) > 0 &&
    remainingRefundAmount(record) > 0 &&
    !ACTIVE_REFUND_STATUSES.includes(record.refundStatus || "");
  const canApplyProductChange = (record: COrderItem) =>
    record.paymentStatus === "PAID" &&
    record.orderEffectStatus !== "INVALID" &&
    !ACTIVE_REFUND_STATUSES.includes(record.refundStatus || "") &&
    !record.hasActiveProductChange;
  const canApplyStudentReplacement = (record: COrderItem) =>
    Boolean(record.studentId) &&
    Boolean(record.channelId) &&
    record.orderEffectStatus !== "INVALID" &&
    (record.paymentStatus === "PAID" || record.status === "FREE_SERVICE" || record.status === "EFFECTIVE_PENDING_PAYMENT");
  const availableInvoiceAmount = (record: COrderItem) =>
    Math.max(0, Number(record.availableInvoiceAmount ?? record.paidAmount ?? 0));
  const canApplyInvoice = (record: COrderItem) =>
    record.paymentStatus === "PAID" &&
    record.status !== "CANCELLED" &&
    record.status !== "CANCELED" &&
    record.orderEffectStatus !== "INVALID" &&
    availableInvoiceAmount(record) > 0;
  const canApplyAdvanceInvoice = (record: COrderItem) =>
    record.paymentStatus === "UNPAID" &&
    record.status !== "CANCELLED" &&
    record.status !== "CANCELED" &&
    record.orderEffectStatus !== "INVALID" &&
    Number(record.amount || 0) > 0;
  const canApplyOrderInvoice = (record: COrderItem) =>
    canApplyInvoice(record) || canApplyAdvanceInvoice(record);
  const canSelectForBatch = (record: COrderItem) =>
    record.paymentStatus !== "UNPAID" && (canApplyRefund(record) || canApplyInvoice(record));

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

  const loadMeta = async () => {
    try {
      const [meta, options, sites, channels] = await Promise.all([
        fetchCCrmMetaOptions(),
        fetchCFieldOptions(),
        fetchOrganizationSiteOptions(),
        fetchSystemOrderChannelOptions(),
      ]);
      setUsers(meta.customerUsers);
      setOwnerScopeType(meta.customerOwnerScopeType);
      setFieldOptions(options);
      setSiteOptions(sites);
      setChannelOptions(channels);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载基础选项失败",
      );
    }
  };

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCDeals({
        keyword: submittedFilters.keyword || undefined,
        status: submittedFilters.status,
        siteId: submittedFilters.siteId,
        channelId: submittedFilters.channelId,
        hasInvoice: submittedFilters.hasInvoice,
        productId: submittedFilters.productSelection?.productId,
        certificateId: submittedFilters.productSelection?.certificateId,
        workTypeId: submittedFilters.productSelection?.workTypeId,
        workLevelId: submittedFilters.productSelection?.workLevelId,
        workDirectionId: submittedFilters.productSelection?.workDirectionId,
        ownerId: ownerScopeType === "SELF" ? undefined : submittedFilters.ownerId,
        createdAtStart: submittedFilters.createdAtRange?.[0]?.startOf("day").toISOString(),
        createdAtEnd: submittedFilters.createdAtRange?.[1]?.endOf("day").toISOString(),
        paidAtStart: submittedFilters.paidAtRange?.[0]?.startOf("day").toISOString(),
        paidAtEnd: submittedFilters.paidAtRange?.[1]?.endOf("day").toISOString(),
        sortField: createdAtSortOrder ? "createdAt" : undefined,
        sortOrder: createdAtSortOrder,
        page,
        pageSize,
      });
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
      const visibleOrderIds = new Set(response.items.map((item) => item.id));
      setSelectedOrderIds((previous) => previous.filter((id) => visibleOrderIds.has(id)));
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载成交列表失败",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadMeta();
  }, []);

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey, ownerScopeType, createdAtSortOrder, submittedFilters]);

  const columns: TableColumnsType<COrderItem> = useMemo(() => {
    const can = (permission: string) => hasPermission(user, permission);
    const canAsSuperAdmin = (permission: string) => can(permission) || Boolean(user?.roleCodes?.includes("SUPER_ADMIN"));

    return [
      {
        title: "订单编号",
        dataIndex: "orderNo",
        fixed: "left",
        width: 240,
        render: (value: string | undefined, record) => (
          <Button type="link" size="small" className="h-auto px-0 text-left" onClick={() => navigate(`/crm/deals/${record.id}`)}>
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
      { title: "身份证号", dataIndex: "idCardNo", fixed: "left", width: 190, render: textOrDash },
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
      { title: "成交渠道", dataIndex: "channelName", width: 160, render: textOrDash },
      { title: "成交站点", dataIndex: "siteName", width: 150, render: textOrDash },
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
        render: (value: string | undefined, record) => {
          const statusValue = !value || value === "NONE" ? "NOT_INVOICED" : value;
          const approvingAmount = Number(record.approvingInvoiceAmount || 0);
          const issuedAmount = Number(record.issuedInvoiceAmount || 0);
          return (
            <div className="flex flex-col items-start gap-1">
              <StatusTag
                variant={approvingAmount > 0 && statusValue !== "INVOICED" ? "warning" : INVOICE_STATUS_VARIANT[statusValue] || "info"}
                label={approvingAmount > 0 && statusValue === "NOT_INVOICED" ? "开票审批中" : enumLabel({}, "C_INVOICE_STATUS", statusValue)}
              />
              {issuedAmount > 0 || approvingAmount > 0 ? (
                <span className="text-xs leading-4 text-slate-500">
                  已开 {formatCurrency(issuedAmount)} / 审批中 {formatCurrency(approvingAmount)}
                </span>
              ) : null}
            </div>
          );
        },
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
          />
        ),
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
        render: (_, record) => {
          const moreItems: MenuProps["items"] = [];
          if (canStartCOrderContractSign(record) && can("crm:c-contract:sign")) {
            moreItems.push({
              key: "sign",
              label: "签署合同",
              disabled: contractSigningOrderId === record.id,
            });
          }
          if (canShowCOrderOnlinePay(record) && can("crm:c-deal:pay")) {
            moreItems.push({ key: "pay", label: "去支付" });
          }
          if (canApplyRefund(record) && can("crm:c-deal:refund-apply")) {
            moreItems.push({ key: "refund", label: "申请退款" });
          }
          if (canApplyProductChange(record) && can("crm:c-order:product-change-apply")) {
            moreItems.push({ key: "product-change", label: "变更产品" });
          }
          const showStudentReplacement = canApplyStudentReplacement(record) && canAsSuperAdmin("crm:c-order:student-replacement-apply");
          if (showStudentReplacement) {
            moreItems.push({ key: "student-replacement", label: "换人申请" });
          }
          if (can("crm:c-deal:ledger-records")) {
            moreItems.push({ key: "ledger", label: "订单流水" });
          }
          if (canApplyOrderInvoice(record) && can("crm:c-deal:invoice-apply")) {
            moreItems.push({ key: "invoice", label: "开票" });
          }
          const onMoreClick: MenuProps["onClick"] = ({ key }) => {
            if (key === "sign") void handleStartContractSign(record);
            if (key === "pay") setPaymentOrder(record);
            if (key === "refund") setRefundOrder(record);
            if (key === "product-change") setProductChangeOrder(record);
            if (key === "student-replacement") setStudentReplacementOrder(record);
            if (key === "ledger") setLedgerOrder(record);
            if (key === "invoice") {
              setInvoiceOrders([record]);
              setInvoiceOpen(true);
            }
          };
          return (
            <div className="prototype-table-actions pr-2">
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => setDetailOrder(record)}
              >
                查看
              </Button>
              {moreItems.length ? (
                <Dropdown menu={{ items: moreItems, onClick: onMoreClick }} trigger={["hover"]}>
                  <Button
                    aria-label="更多操作"
                    title="更多操作"
                    size="small"
                    color="default"
                    variant="filled"
                    icon={<i className="bi bi-three-dots" />}
                  >
                    <span className="sr-only">更多操作</span>
                  </Button>
                </Dropdown>
              ) : null}
            </div>
          );
        },
      },
    ];
  }, [createdAtSortOrder, navigate, user, contractSigningOrderId]);

  const search = () => {
    setSubmittedFilters({
      keyword: keyword || undefined,
      status,
      siteId,
      channelId,
      hasInvoice,
      productSelection,
      ownerId,
      createdAtRange,
      paidAtRange,
    });
    setPage(1);
  };

  const resetSearch = () => {
    setKeyword("");
    setStatus(undefined);
    setSiteId(undefined);
    setChannelId(undefined);
    setHasInvoice(undefined);
    setProductSelection(undefined);
    setCreatedRangeKey("all");
    setCreatedAtRange(null);
    setPaidAtRange(null);
    setOwnerId(undefined);
    setCreatedAtSortOrder(undefined);
    setPage(1);
    setSubmittedFilters({
      keyword: undefined,
      status: undefined,
      siteId: undefined,
      channelId: undefined,
      hasInvoice: undefined,
      productSelection: undefined,
      ownerId: undefined,
      createdAtRange: null,
      paidAtRange: null,
    });
  };

  const handleTableChange: TableProps<COrderItem>["onChange"] = (pagination, _filters, sorter) => {
    const nextSorter = Array.isArray(sorter) ? sorter[0] : sorter;
    setPage(pagination.current || 1);
    setPageSize(pagination.pageSize || 10);
    setCreatedAtSortOrder(nextSorter?.field === "createdAt" ? nextSorter.order ?? undefined : undefined);
  };

  const applyCreatedRangeAll = () => {
    setCreatedRangeKey("all");
    setCreatedAtRange(null);
  };

  const applyCreatedRangeShortcut = (key: CreatedRangeShortcutKey) => {
    setCreatedRangeKey(key);
    setCreatedAtRange(createdRangeFor(key));
  };

  const selectedOrderIdSet = useMemo(() => new Set(selectedOrderIds), [selectedOrderIds]);
  const selectedOrders = useMemo(
    () => items.filter((item) => selectedOrderIdSet.has(item.id)),
    [items, selectedOrderIdSet],
  );
  const selectedOrdersCanRefund = useMemo(
    () => selectedOrders.length > 0 && selectedOrders.every(canApplyRefund),
    [selectedOrders],
  );
  const selectedOrdersCanInvoice = useMemo(
    () => selectedOrders.length > 0 && selectedOrders.every(canApplyInvoice),
    [selectedOrders],
  );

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
        <PermissionControl permission="crm:c-deal:rebate-apply">
          <Button className="c-deal-action-button c-deal-action-rebate" onClick={() => setRebateOpen(true)}>
            申请反费
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:supplier-expense-apply">
          <Button className="c-deal-action-button c-deal-action-supplier" onClick={() => setSupplierExpenseOpen(true)}>
            申请供应商支出
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:create">
          <Button className="c-deal-action-button c-deal-action-create" onClick={() => setDealOpen(true)}>
            添加成交
          </Button>
        </PermissionControl>
        <PermissionControl permission="crm:c-deal:export">
          <Button className="c-deal-action-button c-deal-action-export" icon={<i className="bi bi-download" />}>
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
          <div className="c-deal-filter-site">
            <label className="prototype-filter-label">站点</label>
            <Select
              allowClear
              showSearch
              placeholder="全部站点"
              value={siteId}
              onChange={setSiteId}
              options={siteOptions.map((item) => ({ value: item.id, label: item.siteName }))}
            />
          </div>
          <div className="c-deal-filter-channel">
            <label className="prototype-filter-label">成交渠道</label>
            <Select
              allowClear
              showSearch
              placeholder="全部成交渠道"
              value={channelId}
              onChange={setChannelId}
              options={channelOptions.map((item) => ({ value: item.value, label: item.label }))}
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
        <div className="c-deal-created-shortcut-actions">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        {selectedOrders.length > 0 ? (
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-[8px] border border-blue-100 bg-blue-50 px-4 py-3">
            <div className="text-sm text-slate-700">
              已选择 <span className="font-semibold text-blue-600">{selectedOrders.length}</span> 条成交订单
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
              <Button size="small" onClick={() => setSelectedOrderIds([])}>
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
            onChange: (keys) => setSelectedOrderIds(keys.map((key) => Number(key))),
            getCheckboxProps: (record) => ({
              disabled: !canSelectForBatch(record),
            }),
          }}
          scroll={{ x: 2180 }}
          onChange={handleTableChange}
        />
      </div>
      <ChinaumsPaymentModal
        open={Boolean(paymentOrder)}
        order={paymentOrder}
        onClose={() => setPaymentOrder(null)}
        onPaid={async () => {
          await loadData();
          setPaymentOrder(null);
          messageApi.success("订单支付成功");
        }}
      />
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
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
          setSelectedOrderIds([]);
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
        onClose={() => setProductChangeOrder(null)}
        onSuccess={() => {
          setProductChangeOrder(null);
          void loadData();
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
      <SupplierExpenseApplicationSubmitDrawer
        open={supplierExpenseOpen}
        onClose={() => setSupplierExpenseOpen(false)}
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
          setSelectedOrderIds([]);
        }}
      />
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
            messageApi.success(result.requiresApproval ? "成交已添加，合同待审批" : "成交已添加，电子合同已生成");
            setDealOpen(false);
            navigate(`/crm/deals/${result.order.id}`);
          } catch (error) {
            messageApi.error(error instanceof Error ? error.message : "添加成交失败");
          } finally {
            setDealSubmitting(false);
          }
        }}
      />
    </div>
  );
}

export default CDealListPage;
