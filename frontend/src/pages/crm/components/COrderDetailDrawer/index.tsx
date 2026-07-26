import { useEffect, useState } from "react";
import { Button, Descriptions, Drawer, Empty, Form, Input, InputNumber, Modal, Space, Tag, message } from "antd";
import { ShoppingCart } from "lucide-react";
import { useNavigate } from "react-router-dom";
import {
  fetchCDealDetail,
  cancelCDealOrder,
  fetchCOrderProductChangeApplications,
  fetchFinanceReceivables,
  fetchReceivableMatchLedgers,
  confirmFinanceReceivableIncome,
  signCContract,
  type AppraisalFeeAdvancePaymentItem,
  type CContractSignInitiation,
  type COrderFeeItem,
  type COrderItem,
  type COrderProductChangeRelationSummary,
  type COrderProductChangeApplication,
  type COrderQuestionEntitlementSnapshot,
  type COrderSkuItem,
  type COrderStudentReplacementSummary,
  type FinanceFundLedgerItem,
  type FinanceReceivableItem,
} from "@/api/crm";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PermissionControl from "@/components/auth/PermissionControl";
import FundLedgerExactSearch from "@/components/finance/FundLedgerExactSearch";
import UserProfilePopover from "@/components/UserProfilePopover";
import StudentSkuPurchaseModal from "@/components/StudentSkuPurchaseModal";
import {
  DELIVERY_TEMPLATE_LABELS,
  PRODUCT_TYPE_LABELS,
  SALES_CHANNEL_LABELS,
  SKU_CATEGORY_LABELS,
  SKU_ITEM_TYPE_LABELS,
} from "@/constants/product";
import { formatCurrency, getCOrderFeeStatusTag } from "@/components/crm/crmShared";
import COrderStatusTag from "@/components/COrderStatusTag";
import StatusTag from "@/components/StatusTag";
import AppraisalFeeAdvancePaymentModal from "@/pages/crm/components/AppraisalFeeAdvancePaymentModal";
import ProductChangePaymentModal from "@/pages/crm/components/ProductChangePaymentModal";
import RefundHistoryDrawer from "@/pages/crm/components/RefundHistoryDrawer";
import OrderApprovalHistoryDrawer from "@/pages/crm/components/OrderApprovalHistoryDrawer";
import COrderFundLedgerApprovalModal from "@/pages/crm/components/COrderFundLedgerApprovalModal";
import SignInitiationModal from "@/pages/crm/CContractListPage/SignInitiationModal";
import { dateTimeOrDash, enumLabel, fixedEnumLabels, textOrDash } from "../../cCrmShared";
import { canCancelCOrder, canLinkCOrderReceivable, canShowCOrderOnlinePay, canStartCOrderContractSign } from "../../cOrderActions";

type LabelMap = Record<string, string>;

const FEE_COMPONENT_TYPE_LABELS: LabelMap = {
  COURSE_FEE: "培训费",
  APPRAISAL_FEE: "鉴定费",
  MATERIAL_FEE: "资料费",
  SERVICE_FEE: "服务费",
  OTHER: "其他",
};

function labelOf(labels: LabelMap, value?: string) {
  if (!value) return "-";
  return labels[value] ?? value;
}

function orderSkuEntitlementLabel(status?: string) {
  if (status === "ACTIVE") return "已开通";
  if (status === "CLOSED") return "已关闭";
  return "待开通";
}

function orderSkuEntitlementColor(status?: string) {
  if (status === "ACTIVE") return "green";
  if (status === "CLOSED") return "default";
  return "blue";
}

function productChangeStatusVariant(status?: string) {
  if (status === "APPLIED") return "success" as const;
  if (status === "FAILED" || status === "APPROVAL_REJECTED" || status === "CANCELLED") return "danger" as const;
  if (status === "PENDING_EXTRA_PAYMENT" || status === "EXTRA_PAYMENT_PENDING_CONFIRM" || status === "REFUNDING") return "warning" as const;
  return "info" as const;
}

function productChangeExtraPaymentLabel(item: COrderProductChangeApplication) {
  return item.extraPaymentPaid || item.extraFundLedgerId ? "已补款" : "需补款";
}

const HIDDEN_PRODUCT_CHANGE_STATUSES = new Set(["APPROVAL_REJECTED"]);
const PRODUCT_CHANGE_EXTRA_PAYMENT_STATUSES = new Set(["PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"]);
const CANCELLED_ORDER_STATUSES = new Set(["CANCELLED", "CANCELED"]);

function canLinkTailPaymentOrder(order?: COrderItem | null) {
  return canLinkCOrderReceivable(order);
}

function orderWithRelatedSkuPurchases(response: {
  order: COrderItem;
  relatedSkuPurchaseItems?: COrderSkuItem[];
  questionEntitlementSnapshots?: COrderQuestionEntitlementSnapshot[];
}) {
  return {
    ...response.order,
    relatedSkuPurchaseItems: response.relatedSkuPurchaseItems || response.order.relatedSkuPurchaseItems || [],
    questionEntitlementSnapshots: response.questionEntitlementSnapshots || [],
  };
}

function canOperateRelatedSkuPurchase(sku: COrderSkuItem) {
  if (!sku.purchaseOrderId) return false;
  if (sku.purchasePaymentStatus === "PAID" || sku.purchasePaymentStatus === "FREE_SERVICE") return false;
  if (CANCELLED_ORDER_STATUSES.has(sku.purchaseOrderStatus || "")) return false;
  if (CANCELLED_ORDER_STATUSES.has(sku.purchasePaymentStatus || "")) return false;
  return true;
}

function isVisibleRelatedSkuPurchase(sku: COrderSkuItem) {
  if (CANCELLED_ORDER_STATUSES.has(sku.purchaseOrderStatus || "")) return false;
  if (CANCELLED_ORDER_STATUSES.has(sku.purchasePaymentStatus || "")) return false;
  return true;
}

/**
 * Shared drawer for viewing C-end deal order details from CRM pages.
 */
function COrderDetailDrawer({
  order,
  open,
  payLoading = false,
  onClose,
  onPay,
}: {
  order: COrderItem | null;
  open: boolean;
  payLoading?: boolean;
  onClose: () => void;
  onPay?: (order: COrderItem) => boolean | void | Promise<boolean | void>;
}) {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [paying, setPaying] = useState(false);
  const [refundHistoryOpen, setRefundHistoryOpen] = useState(false);
  const [approvalHistoryOpen, setApprovalHistoryOpen] = useState(false);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [advancePaymentPaying, setAdvancePaymentPaying] = useState<AppraisalFeeAdvancePaymentItem | null>(null);
  const [productChangePaying, setProductChangePaying] = useState<COrderProductChangeApplication | null>(null);
  const [detailOrder, setDetailOrder] = useState<COrderItem | null>(order);
  const [feeItems, setFeeItems] = useState<COrderFeeItem[]>(order?.feeItems || []);
  const [advancePaymentOrders, setAdvancePaymentOrders] = useState<AppraisalFeeAdvancePaymentItem[]>([]);
  const [studentReplacement, setStudentReplacement] = useState<COrderStudentReplacementSummary | null>(null);
  const [productChangeRelation, setProductChangeRelation] = useState<COrderProductChangeRelationSummary | null>(null);
  const [productChangeApplications, setProductChangeApplications] = useState<COrderProductChangeApplication[]>([]);
  const [productChangeListOpen, setProductChangeListOpen] = useState(false);
  const [contractSigning, setContractSigning] = useState(false);
  const [signInitiation, setSignInitiation] = useState<CContractSignInitiation | null>(null);
  const [tailReceivable, setTailReceivable] = useState<FinanceReceivableItem | null>(null);
  const [tailModalOpen, setTailModalOpen] = useState(false);
  const [tailLoading, setTailLoading] = useState(false);
  const [selectedTailLedger, setSelectedTailLedger] = useState<FinanceFundLedgerItem | null>(null);
  const [tailConfirming, setTailConfirming] = useState(false);
  const [fundLedgerApprovalOpen, setFundLedgerApprovalOpen] = useState(false);
  const [skuPurchaseOpen, setSkuPurchaseOpen] = useState(false);
  const [tailForm] = Form.useForm<{ settledAmount?: number; remark?: string }>();
  const product = detailOrder?.productDetail;
  const orderSkuItems = detailOrder?.skuItems ?? [];
  const relatedSkuPurchaseItems = (detailOrder?.relatedSkuPurchaseItems ?? []).filter(isVisibleRelatedSkuPurchase);
  const questionEntitlementSnapshots = detailOrder?.questionEntitlementSnapshots ?? [];
  const skuDetailCount = detailOrder?.sourceType === "SKU_SINGLE_PURCHASE"
    ? orderSkuItems.length
    : (product?.skuItems?.length ?? 0) + relatedSkuPurchaseItems.length;
  const visibleProductChangeApplications = productChangeApplications.filter((item) => !HIDDEN_PRODUCT_CHANGE_STATUSES.has(item.changeStatus));
  const hasProductChangeExtraPayment = visibleProductChangeApplications.some((item) => PRODUCT_CHANGE_EXTRA_PAYMENT_STATUSES.has(item.changeStatus));
  const canLinkTailPayment = canLinkTailPaymentOrder(detailOrder);
  const canPay = canShowCOrderOnlinePay(detailOrder) && !canLinkTailPayment && !hasProductChangeExtraPayment;
  const canStartContractSign = canStartCOrderContractSign(detailOrder);
  const canStartContractSignAction = canStartContractSign && !canLinkTailPayment;
  const canCancel = canCancelCOrder(detailOrder);
  const isFreeServiceOrder = detailOrder?.status === "FREE_SERVICE" || detailOrder?.paymentStatus === "FREE_SERVICE";
  const isServiceFirstOrder = Boolean(detailOrder?.serviceFirst);
  const hasRefundHistory = Number(detailOrder?.refundedAmount || 0) > 0 || detailOrder?.refundStatus === "REFUNDED" || detailOrder?.refundStatus === "PARTIAL_REFUNDED";
  const hasSupplier = Boolean(detailOrder?.supplierId);
  const hasContract = Boolean(detailOrder?.contractId || detailOrder?.contractNo);

  async function refreshDetailOrder(orderId = detailOrder?.id) {
    if (!orderId) return;
    const response = await fetchCDealDetail(orderId);
    setDetailOrder(orderWithRelatedSkuPurchases(response));
    setFeeItems(response.feeItems || response.order.feeItems || []);
    setAdvancePaymentOrders(response.advancePayments || response.advancePaymentOrders || []);
    setStudentReplacement(response.studentReplacement || null);
    setProductChangeRelation(response.productChangeRelation || null);
  }

  useEffect(() => {
    if (!open || !order?.id) {
      setDetailOrder(order);
      setFeeItems(order?.feeItems || []);
      setAdvancePaymentOrders([]);
      setStudentReplacement(null);
      setProductChangeRelation(null);
      setProductChangeApplications([]);
      setTailModalOpen(false);
      setTailReceivable(null);
      setSelectedTailLedger(null);
      return;
    }
    let active = true;
    void Promise.all([
      fetchCDealDetail(order.id),
      fetchCOrderProductChangeApplications(order.id).catch(() => ({ items: [] as COrderProductChangeApplication[] })),
    ])
      .then(([response, productChangeResponse]) => {
        if (!active) return;
        setDetailOrder(orderWithRelatedSkuPurchases(response));
        setFeeItems(response.feeItems || response.order.feeItems || []);
        setAdvancePaymentOrders(response.advancePayments || response.advancePaymentOrders || []);
        setStudentReplacement(response.studentReplacement || null);
        setProductChangeRelation(response.productChangeRelation || null);
        setProductChangeApplications(productChangeResponse.items || []);
      })
      .catch((error) => {
        if (!active) return;
        messageApi.error(error instanceof Error ? error.message : "加载订单详情失败");
        setDetailOrder(order);
        setFeeItems(order?.feeItems || []);
        setAdvancePaymentOrders([]);
        setStudentReplacement(null);
        setProductChangeRelation(null);
        setProductChangeApplications([]);
      });
    return () => {
      active = false;
    };
  }, [messageApi, open, order]);

  useEffect(() => {
    if (!open || !signInitiation || signInitiation.contract.signStatus === "SIGNED") return;
    const timer = window.setInterval(() => {
      if (!detailOrder?.id) return;
      void fetchCDealDetail(detailOrder.id)
        .then((response) => {
          setDetailOrder(orderWithRelatedSkuPurchases(response));
          setFeeItems(response.feeItems || response.order.feeItems || []);
          setAdvancePaymentOrders(response.advancePayments || response.advancePaymentOrders || []);
          setStudentReplacement(response.studentReplacement || null);
          setProductChangeRelation(response.productChangeRelation || null);
          if (response.order.signStatus === "SIGNED") {
            setSignInitiation((current) => current ? { ...current, contract: { ...current.contract, signStatus: "SIGNED" } } : current);
            messageApi.success("合同已签署");
          }
        })
        .catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [detailOrder?.id, messageApi, open, signInitiation]);

  async function handlePay() {
    if (!detailOrder) return;
    setPaying(true);
    try {
      await onPay?.(detailOrder);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "支付失败");
    } finally {
      setPaying(false);
    }
  }

  async function handleRelatedSkuPay(sku: COrderSkuItem) {
    if (!sku.purchaseOrderId) return;
    setPaying(true);
    try {
      const latest = await fetchCDealDetail(sku.purchaseOrderId);
      await onPay?.(orderWithRelatedSkuPurchases(latest));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "支付失败");
    } finally {
      setPaying(false);
    }
  }

  async function loadTailLedgers(receivable: FinanceReceivableItem, ledgerNo: string) {
    const response = await fetchReceivableMatchLedgers(receivable.id, {
      ledgerNo,
      page: 1,
      pageSize: 10,
    });
    return response.items;
  }

  async function openTailPaymentModal() {
    if (!detailOrder?.id) return;
    setTailModalOpen(true);
    setTailLoading(true);
    setSelectedTailLedger(null);
    tailForm.setFieldsValue({ settledAmount: Number(detailOrder.unpaidAmount || 0), remark: undefined });
    try {
      const response = await fetchFinanceReceivables({
        orderId: detailOrder.id,
        receivableType: "C_ORDER",
        page: 1,
        pageSize: 10,
      });
      const receivable =
        response.items.find((item) => item.status !== "SETTLED" && Number(item.outstandingAmount || 0) > 0) ||
        null;
      setTailReceivable(receivable);
      if (receivable) {
        tailForm.setFieldValue("settledAmount", Number(receivable.outstandingAmount || detailOrder.unpaidAmount || 0));
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收失败");
    } finally {
      setTailLoading(false);
    }
  }

  async function submitTailLedgerLink() {
    if (!tailReceivable || !selectedTailLedger) {
      messageApi.warning("请选择要关联的到账流水");
      return;
    }
    const values = await tailForm.validateFields();
    setTailConfirming(true);
    try {
      await confirmFinanceReceivableIncome(tailReceivable.id, {
        fundLedgerId: selectedTailLedger.id,
        settledAmount: Number(values.settledAmount || 0),
        remark: values.remark,
      });
      messageApi.success("应收流水已关联");
      setTailModalOpen(false);
      setTailReceivable(null);
      setSelectedTailLedger(null);
      await refreshDetailOrder();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "关联流水失败");
    } finally {
      setTailConfirming(false);
    }
  }

  async function handleTailOnlinePay() {
    if (!detailOrder) return;
    const handled = await onPay?.(detailOrder);
    if (handled !== false) {
      setTailModalOpen(false);
    }
  }

  async function handleStartContractSign() {
    if (!detailOrder?.contractId) return;
    setContractSigning(true);
    try {
      const response = await signCContract(detailOrder.contractId);
      setSignInitiation(response);
      messageApi.success("签署链接已生成");
      const latest = await fetchCDealDetail(detailOrder.id);
      setDetailOrder(orderWithRelatedSkuPurchases(latest));
      setFeeItems(latest.feeItems || latest.order.feeItems || []);
      setAdvancePaymentOrders(latest.advancePayments || latest.advancePaymentOrders || []);
      setStudentReplacement(latest.studentReplacement || null);
      setProductChangeRelation(latest.productChangeRelation || null);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "发起签署失败");
    } finally {
      setContractSigning(false);
    }
  }

  async function handleCancelRelatedSkuOrder(sku: COrderSkuItem) {
    if (!sku.purchaseOrderId) return;
    let reason = "";
    Modal.confirm({
      title: "取消补购订单",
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
          await cancelCDealOrder(sku.purchaseOrderId!, { reason: normalizedReason });
          messageApi.success("补购订单已取消");
          await refreshDetailOrder();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "取消补购订单失败");
          throw error;
        }
      },
    });
  }

  async function handleCancelOrder() {
    if (!detailOrder) return;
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
          await cancelCDealOrder(detailOrder.id, { reason: normalizedReason });
          messageApi.success("订单已取消");
          const latest = await fetchCDealDetail(detailOrder.id);
          setDetailOrder(orderWithRelatedSkuPurchases(latest));
          setFeeItems(latest.feeItems || latest.order.feeItems || []);
          setAdvancePaymentOrders(latest.advancePayments || latest.advancePaymentOrders || []);
          setStudentReplacement(latest.studentReplacement || null);
          setProductChangeRelation(latest.productChangeRelation || null);
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "取消订单失败");
          throw error;
        }
      },
    });
  }

  return (
    <Drawer
      open={open}
      title="成交订单详情"
      width={760}
      extra={
        <div className="flex items-center gap-2">
          {hasRefundHistory ? (
            <PermissionControl permission="crm:c-deal:refund-history">
              <Button color="default" variant="filled" onClick={() => setRefundHistoryOpen(true)}>
                退款记录
              </Button>
            </PermissionControl>
          ) : null}
          {detailOrder?.latestApproval ? (
            <Button color="default" variant="filled" onClick={() => setApprovalHistoryOpen(true)}>
              审批记录
            </Button>
          ) : null}
          {canStartContractSignAction ? (
            <PermissionControl permission="crm:c-contract:sign">
              <Button color="default" variant="filled" loading={contractSigning} onClick={handleStartContractSign}>
                签署支付
              </Button>
            </PermissionControl>
          ) : null}
          {canLinkTailPayment ? (
            <PermissionControl permission="finance:receivable:confirm-income">
              <Button type="primary" loading={tailLoading} onClick={openTailPaymentModal}>
                关联流水
              </Button>
            </PermissionControl>
          ) : null}
          {["SCAN_PAY", "BANK_TRANSFER"].includes(detailOrder?.dealPayMethod || "") && detailOrder?.paymentStatus === "UNPAID" ? (
            <PermissionControl permission="crm:c-deal:fund-ledger-apply">
              <Button type="primary" onClick={() => setFundLedgerApprovalOpen(true)}>
                关联流水
              </Button>
            </PermissionControl>
          ) : null}
          {canPay ? (
            <PermissionControl permission="crm:c-deal:pay">
              <Button type="primary" loading={payLoading || paying} onClick={handlePay}>
                签署支付
              </Button>
            </PermissionControl>
          ) : null}
          {canCancel ? (
            <PermissionControl permission="crm:c-deal:cancel">
              <Button danger loading={false} onClick={handleCancelOrder}>
                取消订单
              </Button>
            </PermissionControl>
          ) : null}
        </div>
      }
      onClose={onClose}
    >
      {contextHolder}
      <div className="space-y-4">
        {(canPay || canLinkTailPayment) && !isFreeServiceOrder ? (
          <div className="rounded-[8px] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            {canLinkTailPayment ? "当前订单存在待收应收，可关联到账流水完成收款确认。" : "当前订单尚未支付，生成银联商务支付码后可让学员扫码完成付款。"}
          </div>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">订单信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="订单编号">{textOrDash(detailOrder?.orderNo)}</Descriptions.Item>
            <Descriptions.Item label="订单状态">
              <COrderStatusTag
                status={detailOrder?.status}
                refundStatus={detailOrder?.refundStatus}
                orderEffectStatus={detailOrder?.orderEffectStatus}
                orderEffectReason={detailOrder?.orderEffectReason}
                paidAmount={detailOrder?.paidAmount}
                refundedAmount={detailOrder?.refundedAmount}
                depositEnabled={detailOrder?.depositEnabled}
              />
            </Descriptions.Item>
            <Descriptions.Item label="成交金额">{formatCurrency(detailOrder?.amount)}</Descriptions.Item>
            <Descriptions.Item label="定金金额">
              {detailOrder?.depositEnabled ? formatCurrency(detailOrder?.depositAmount) : "-"}
            </Descriptions.Item>
            <Descriptions.Item label="已收金额">{formatCurrency(detailOrder?.paidAmount)}</Descriptions.Item>
            <Descriptions.Item label="返费基数">{formatCurrency(detailOrder?.commissionBaseAmount)}</Descriptions.Item>
            <Descriptions.Item label="计收入金额">{formatCurrency(detailOrder?.revenueAmount)}</Descriptions.Item>
            <Descriptions.Item label="支付方式">{detailOrder?.dealPayMethod ? fixedEnumLabels.DEAL_PAY_METHOD[detailOrder.dealPayMethod] || detailOrder.dealPayMethod : "-"}</Descriptions.Item>
            <Descriptions.Item label="支付状态">
              <StatusTag
                variant={detailOrder?.paymentStatus === "PAID" ? "success" : detailOrder?.paymentStatus === "FREE_SERVICE" ? "info" : "warning"}
                label={detailOrder?.paymentStatus ? fixedEnumLabels.C_PAYMENT_STATUS[detailOrder.paymentStatus] || detailOrder.paymentStatus : "-"}
              />
            </Descriptions.Item>
            {detailOrder?.receiptAccountSnapshot ? (
              <Descriptions.Item label="到账账户" span={2}>
                {[
                  detailOrder.receiptAccountSnapshot.accountName,
                  detailOrder.receiptAccountSnapshot.bankName,
                  detailOrder.receiptAccountSnapshot.accountNoMasked,
                ].filter(Boolean).join(" / ")}
              </Descriptions.Item>
            ) : null}
            {detailOrder?.fundLedgerId ? (
              <>
                <Descriptions.Item label="关联流水">
                  {String(detailOrder.fundLedgerSnapshot?.ledgerNo || detailOrder.fundLedgerId || "-")}
                </Descriptions.Item>
              </>
            ) : null}
            {detailOrder?.latestApproval ? (
              <Descriptions.Item label="审批">
                <Button
                  type="link"
                  size="small"
                  className="h-auto px-0"
                  onClick={() => setApprovalHistoryOpen(true)}
                >
                  <span className="flex items-center gap-2">
                    <ApprovalStatusTag
                      status={detailOrder.latestApproval.status}
                      labelPrefix={detailOrder.latestApproval.bizTypeLabel || "审批"}
                    />
                  </span>
                </Button>
              </Descriptions.Item>
            ) : null}
            {isServiceFirstOrder ? (
              <>
                <Descriptions.Item label="审批通过时间">{dateTimeOrDash(detailOrder?.serviceFirstApprovedAt)}</Descriptions.Item>
                <Descriptions.Item label="申请原因" span={2}>{textOrDash(detailOrder?.serviceFirstReason)}</Descriptions.Item>
              </>
            ) : null}
            <Descriptions.Item label="创建时间">{dateTimeOrDash(detailOrder?.createdAt)}</Descriptions.Item>
            {detailOrder?.cancelReason ? (
              <>
                <Descriptions.Item label="取消时间">{dateTimeOrDash(detailOrder?.canceledAt)}</Descriptions.Item>
                <Descriptions.Item label="取消原因" span={2}>{textOrDash(detailOrder.cancelReason)}</Descriptions.Item>
              </>
            ) : null}
            {hasContract ? (
              <>
                <Descriptions.Item label="合同编号">{textOrDash(detailOrder?.contractNo)}</Descriptions.Item>
                <Descriptions.Item label="签署状态">{enumLabel({}, "C_SIGN_STATUS", detailOrder?.signStatus)}</Descriptions.Item>
              </>
            ) : null}
            <Descriptions.Item label="成交渠道">{textOrDash(detailOrder?.channelName)}</Descriptions.Item>
            <Descriptions.Item label="支付主体">{textOrDash(detailOrder?.paymentBusinessSubjectName)}</Descriptions.Item>
            <Descriptions.Item label="归属公司">{textOrDash(detailOrder?.companyName)}</Descriptions.Item>
            <Descriptions.Item label="备注" span={2}>{textOrDash(detailOrder?.remark)}</Descriptions.Item>
          </Descriptions>
        </section>

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold text-slate-900">订单题库权益</div>
            <span className="text-xs text-slate-400">{questionEntitlementSnapshots.length} 项</span>
          </div>
          {questionEntitlementSnapshots.length ? (
            <div className="space-y-3">
              {questionEntitlementSnapshots.map((item) => (
                <div key={item.id} className="rounded-[8px] border border-blue-100 bg-blue-50/40 px-3 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-slate-900">{item.questionBankName || "-"}</div>
                      <div className="text-xs text-slate-500">{item.skuName || "题库权限"} · {item.questionBankCode || "-"}</div>
                    </div>
                    <Tag color={item.questionScopeType === "SPRINT" ? "orange" : "blue"}>
                      {item.questionScopeType === "SPRINT" ? "冲刺题" : item.questionScopeType === "BOTH" ? "普通题+冲刺题" : "普通题"}
                    </Tag>
                  </div>
                  <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-3">
                    <span>科目：已固化 {item.subjectIds.length} 个</span>
                    <span>章节：已固化 {item.chapterIds.length} 个</span>
                    <span>有效期：{dateTimeOrDash(item.validFrom)} 至 {dateTimeOrDash(item.validTo)}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty description="支付成功后生成题库权益快照" />
          )}
        </section>

        {detailOrder?.orderEffectStatus === "INVALID" && detailOrder?.orderEffectReason === "STUDENT_REPLACED" && studentReplacement ? (
          <section className="rounded-[8px] border border-rose-100 bg-rose-50/40 p-4">
            <div className="mb-3 flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-slate-900">换人后的新订单</div>
                <div className="mt-1 text-xs text-slate-500">
                  原订单已失效，业务已承接到新订单。
                </div>
              </div>
              {studentReplacement.targetOrder?.id ? (
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => {
                    onClose();
                    navigate(`/crm/deals/${studentReplacement.targetOrder?.id}`);
                  }}
                >
                  查看新订单
                </Button>
              ) : null}
            </div>
            <Descriptions column={2} size="small">
              <Descriptions.Item label="换人申请">{textOrDash(studentReplacement.applicationNo)}</Descriptions.Item>
              <Descriptions.Item label="申请状态">{enumLabel({}, "STUDENT_REPLACEMENT_STATUS", studentReplacement.applicationStatus)}</Descriptions.Item>
              <Descriptions.Item label="原学员">{textOrDash(studentReplacement.sourceStudentName)}</Descriptions.Item>
              <Descriptions.Item label="原手机号">{textOrDash(studentReplacement.sourcePhone)}</Descriptions.Item>
              <Descriptions.Item label="新订单编号">{textOrDash(studentReplacement.targetOrder?.orderNo)}</Descriptions.Item>
              <Descriptions.Item label="新订单状态">
                {studentReplacement.targetOrder ? (
                  <COrderStatusTag
                    status={studentReplacement.targetOrder.status}
                    refundStatus={studentReplacement.targetOrder.refundStatus}
                    orderEffectStatus={studentReplacement.targetOrder.orderEffectStatus}
                    orderEffectReason={studentReplacement.targetOrder.orderEffectReason}
                    paidAmount={studentReplacement.targetOrder.paidAmount}
                    refundedAmount={studentReplacement.targetOrder.refundedAmount}
                    depositEnabled={studentReplacement.targetOrder.depositEnabled}
                  />
                ) : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="新学员">{textOrDash(studentReplacement.targetOrder?.customerName || studentReplacement.targetStudentName)}</Descriptions.Item>
              <Descriptions.Item label="新手机号">{textOrDash(studentReplacement.targetOrder?.phone || studentReplacement.targetPhone)}</Descriptions.Item>
              <Descriptions.Item label="成交金额">{formatCurrency(studentReplacement.targetOrder?.amount)}</Descriptions.Item>
              <Descriptions.Item label="已收金额">{formatCurrency(studentReplacement.targetOrder?.paidAmount)}</Descriptions.Item>
              <Descriptions.Item label="生效时间">{dateTimeOrDash(studentReplacement.appliedAt)}</Descriptions.Item>
              <Descriptions.Item label="换人原因" span={2}>{textOrDash(studentReplacement.replacementReason)}</Descriptions.Item>
            </Descriptions>
          </section>
        ) : null}

        {productChangeRelation ? (
          <section className="rounded-[8px] border border-amber-100 bg-amber-50/40 p-4">
            <div className="mb-3 flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-semibold text-slate-900">
                  {productChangeRelation.relationType === "TARGET" ? "来源产品变更订单" : "产品变更后的新订单"}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  原订单保留历史入账流水，新订单承接变更后的产品权益。
                </div>
              </div>
              {productChangeRelation.relationType === "SOURCE" && productChangeRelation.targetOrder?.id && productChangeRelation.targetOrderAccessible ? (
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={async () => {
                    try {
                      await refreshDetailOrder(productChangeRelation.targetOrder?.id);
                    } catch (error) {
                      messageApi.error(error instanceof Error ? error.message : "加载新订单失败");
                    }
                  }}
                >
                  查看新订单
                </Button>
              ) : productChangeRelation.relationType === "TARGET" && productChangeRelation.sourceOrder?.id && productChangeRelation.sourceOrderAccessible ? (
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={async () => {
                    try {
                      await refreshDetailOrder(productChangeRelation.sourceOrder?.id);
                    } catch (error) {
                      messageApi.error(error instanceof Error ? error.message : "加载原订单失败");
                    }
                  }}
                >
                  查看原订单
                </Button>
              ) : null}
            </div>
            <Descriptions column={2} size="small">
              <Descriptions.Item label="变更申请">{textOrDash(productChangeRelation.applicationNo)}</Descriptions.Item>
              <Descriptions.Item label="变更状态">{enumLabel({}, "PRODUCT_CHANGE_STATUS", productChangeRelation.changeStatus)}</Descriptions.Item>
              <Descriptions.Item label="原产品">{textOrDash(productChangeRelation.sourceProductName)}</Descriptions.Item>
              <Descriptions.Item label="新产品">{textOrDash(productChangeRelation.targetProductName)}</Descriptions.Item>
              <Descriptions.Item label="补费金额">{formatCurrency(productChangeRelation.extraPaymentAmount)}</Descriptions.Item>
              <Descriptions.Item label="退费金额">{formatCurrency(productChangeRelation.refundAmount)}</Descriptions.Item>
              <Descriptions.Item label="内部推荐">
                {productChangeRelation.internalReferrerId || productChangeRelation.internalReferrerName ? (
                  <UserProfilePopover userId={productChangeRelation.internalReferrerId} name={productChangeRelation.internalReferrerName} />
                ) : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="生效时间">{dateTimeOrDash(productChangeRelation.appliedAt)}</Descriptions.Item>
              <Descriptions.Item label="原订单">{textOrDash(productChangeRelation.sourceOrder?.orderNo)}</Descriptions.Item>
              <Descriptions.Item label="变更后订单">{textOrDash(productChangeRelation.targetOrder?.orderNo)}</Descriptions.Item>
              <Descriptions.Item label="原订单金额">{formatCurrency(productChangeRelation.sourceOrder?.amount)}</Descriptions.Item>
              <Descriptions.Item label="新订单金额">{formatCurrency(productChangeRelation.targetOrder?.amount)}</Descriptions.Item>
            </Descriptions>
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">客户信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="客户姓名">{textOrDash(detailOrder?.customerName)}</Descriptions.Item>
            <Descriptions.Item label="手机号">{textOrDash(detailOrder?.phone)}</Descriptions.Item>
            <Descriptions.Item label="客户ID">{textOrDash(detailOrder?.customerId)}</Descriptions.Item>
            <Descriptions.Item label="关联线索">{textOrDash(detailOrder?.leadId)}</Descriptions.Item>
            <Descriptions.Item label="关联学员">{textOrDash(detailOrder?.studentId)}</Descriptions.Item>
            <Descriptions.Item label="负责人">
              {detailOrder?.ownerId || detailOrder?.ownerName ? (
                <UserProfilePopover userId={detailOrder.ownerId} name={detailOrder.ownerName} />
              ) : "-"}
            </Descriptions.Item>
          </Descriptions>
        </section>

        {advancePaymentOrders.length ? (
          <section className="rounded-[8px] border border-slate-100 bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="text-sm font-semibold text-slate-900">代缴鉴定费单据</div>
              <span className="text-xs text-slate-400">{advancePaymentOrders.length} 笔</span>
            </div>
            <div className="space-y-3">
              {advancePaymentOrders.map((item) => (
                <div key={item.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-slate-900">{item.advanceNo}</div>
                      <div className="text-xs text-slate-500">{dateTimeOrDash(item.createdAt)}</div>
                    </div>
                    <StatusTag
                      variant={item.paymentStatus === "PAID" ? "success" : "warning"}
                      label={item.paymentStatus ? fixedEnumLabels.C_PAYMENT_STATUS[item.paymentStatus] || item.paymentStatus : "-"}
                    />
                  </div>
                  <div className="mt-2 grid grid-cols-1 gap-2 text-sm text-slate-600 md:grid-cols-3">
                    <div>金额：{formatCurrency(item.amount)}</div>
                    <div>已收：{formatCurrency(item.paidAmount)}</div>
                    <div>备注：{textOrDash(item.remark)}</div>
                  </div>
                  {item.paymentStatus !== "PAID" ? (
                    <div className="mt-3 flex justify-end">
                      <PermissionControl permission="education:lifecycle:fire-operator:appraisal-fee:advance-payment">
                        <Button size="small" type="primary" onClick={() => setAdvancePaymentPaying(item)}>
                          签署支付
                        </Button>
                      </PermissionControl>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          </section>
        ) : null}

        {productChangeApplications.length ? (
          <section className="rounded-[8px] border border-slate-100 bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="text-sm font-semibold text-slate-900">产品变更记录</div>
              <PermissionControl permission="crm:c-order:product-change:list">
                <Button
                  type="link"
                  size="small"
                  className="h-auto px-0 text-xs"
                  onClick={() => setProductChangeListOpen(true)}
                >
                  共 {productChangeApplications.length} 笔
                </Button>
              </PermissionControl>
            </div>
            {visibleProductChangeApplications.length ? (
              <div className="space-y-3">
                {visibleProductChangeApplications.map((item) => {
                  const canPay = item.changeStatus === "PENDING_EXTRA_PAYMENT" || item.changeStatus === "EXTRA_PAYMENT_PENDING_CONFIRM";
                  return (
                    <div key={item.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="font-semibold text-slate-900">{item.applicationNo}</div>
                          <div className="text-xs text-slate-500">{dateTimeOrDash(item.createdAt)}</div>
                        </div>
                        {item.approvalInstanceId ? (
                          <button
                            type="button"
                            className="cursor-pointer border-0 bg-transparent p-0"
                            title="查看审批进程"
                            onClick={() => setApprovalInstanceId(item.approvalInstanceId)}
                          >
                            <StatusTag
                              variant={productChangeStatusVariant(item.changeStatus)}
                              label={enumLabel({}, "PRODUCT_CHANGE_STATUS", item.changeStatus)}
                            />
                          </button>
                        ) : (
                          <StatusTag
                            variant={productChangeStatusVariant(item.changeStatus)}
                            label={enumLabel({}, "PRODUCT_CHANGE_STATUS", item.changeStatus)}
                          />
                        )}
                      </div>
                      <div className="mt-2 grid grid-cols-1 gap-2 text-sm text-slate-600 md:grid-cols-2">
                        <div>原产品：{textOrDash(item.sourceProductName)}</div>
                        <div>新产品：{textOrDash(item.targetProductName)}</div>
                        <div>目标产品价格：{formatCurrency(item.targetTotalAmount)}</div>
                        <div>成交价格：{formatCurrency(item.dealPrice ?? item.targetTotalAmount)}</div>
                        <div>总差价：{formatCurrency(item.totalDiffAmount)}</div>
                        <div>{productChangeExtraPaymentLabel(item)}：{formatCurrency(item.extraPaymentAmount)}</div>
                        <div>需退款：{formatCurrency(item.refundAmount)}</div>
                        <div>内部推荐：{textOrDash(item.internalReferrerName)}</div>
                      </div>
                      {item.failureReason && ["FAILED", "APPROVAL_REJECTED"].includes(item.changeStatus) ? (
                        <div className="mt-2 text-sm text-rose-600">失败原因：{item.failureReason}</div>
                      ) : null}
                      {canPay ? (
                        <div className="mt-3 flex justify-end">
                          <PermissionControl permission="crm:c-order:product-change:pay">
                            <Button size="small" type="primary" onClick={() => setProductChangePaying(item)}>
                              去补款
                            </Button>
                          </PermissionControl>
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : (
              <Empty description="当前无审批通过或处理中的产品变更记录" />
            )}
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">产品信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="产品名称">{textOrDash(product?.productName || detailOrder?.productName)}</Descriptions.Item>
            <Descriptions.Item label="产品编码">{textOrDash(product?.productCode)}</Descriptions.Item>
            <Descriptions.Item label="产品类型">{labelOf(PRODUCT_TYPE_LABELS, product?.productType)}</Descriptions.Item>
            <Descriptions.Item label="销售渠道">{labelOf(SALES_CHANNEL_LABELS, product?.salesChannel)}</Descriptions.Item>
            <Descriptions.Item label="证书">{textOrDash(product?.certificateName || detailOrder?.certificateName || detailOrder?.certificateType)}</Descriptions.Item>
            <Descriptions.Item label="协议价">{product?.isAgreementPrice ? "是" : "否"}</Descriptions.Item>
            <Descriptions.Item label="销售价">{product?.salePrice ? formatCurrency(Number(product.salePrice)) : formatCurrency(detailOrder?.amount)}</Descriptions.Item>
            <Descriptions.Item label="原价">{product?.originalPrice ? formatCurrency(Number(product.originalPrice)) : "-"}</Descriptions.Item>
            <Descriptions.Item label="有效期">{product?.validityDays ? `${product.validityDays}天` : "-"}</Descriptions.Item>
            <Descriptions.Item label="交付摘要" span={2}>{textOrDash(product?.deliverySummary)}</Descriptions.Item>
          </Descriptions>
        </section>

        {hasSupplier ? (
          <section className="rounded-[8px] border border-slate-100 bg-white p-4">
            <div className="mb-3 flex items-center justify-between">
              <div className="text-sm font-semibold text-slate-900">供应商信息</div>
              <PermissionControl permission="system:supplier:detail">
                <Button
                  type="link"
                  size="small"
                  className="h-auto px-0"
                  onClick={() => {
                    onClose();
                    navigate(`/system/suppliers/${detailOrder?.supplierId}`);
                  }}
                >
                  查看供应商
                </Button>
              </PermissionControl>
            </div>
            <Descriptions column={2} size="small">
              <Descriptions.Item label="供应商">{textOrDash(detailOrder?.supplierNameSnapshot)}</Descriptions.Item>
              <Descriptions.Item label="供应产品">{textOrDash(detailOrder?.supplierProductNameSnapshot)}</Descriptions.Item>
              <Descriptions.Item label="供应价格">
                {detailOrder?.supplierPriceSnapshot !== undefined && detailOrder?.supplierPriceSnapshot !== null
                  ? `${formatCurrency(detailOrder.supplierPriceSnapshot)}${detailOrder.supplierPriceUnitSnapshot ? `/${detailOrder.supplierPriceUnitSnapshot}` : ""}`
                  : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="绑定时间">{dateTimeOrDash(detailOrder?.supplierBoundAt)}</Descriptions.Item>
              <Descriptions.Item label="绑定人" span={2}>
                {detailOrder?.supplierBoundBy ? <UserProfilePopover userId={detailOrder.supplierBoundBy} /> : "-"}
              </Descriptions.Item>
            </Descriptions>
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold text-slate-900">费用项明细</div>
            <span className="text-xs text-slate-400">{feeItems.length} 项</span>
          </div>
          {feeItems.length ? (
            <div className="space-y-3">
              {feeItems.map((item) => (
                <div key={item.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-slate-900">{item.componentName}</div>
                      <div className="text-xs text-slate-500">{item.componentCode}</div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Tag>{labelOf(FEE_COMPONENT_TYPE_LABELS, item.componentType)}</Tag>
                      {(() => {
                        const statusTag = getCOrderFeeStatusTag(item);
                        return statusTag ? <Tag color={statusTag.color}>{statusTag.label}</Tag> : null;
                      })()}
                    </div>
                  </div>
                  <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-500 md:grid-cols-4">
                    <span>金额：{formatCurrency(item.amount)}</span>
                    <span>{getCOrderFeeStatusTag(item)?.amountLabel || "-"}</span>
                    <span>已退：{formatCurrency(item.refundedAmount)}</span>
                    <span>计收入：{item.revenueIncluded ? "是" : "否"}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty description="暂无费用项明细" />
          )}
        </section>

        {hasContract ? (
          <section className="rounded-[8px] border border-slate-100 bg-white p-4">
            <div className="mb-3 text-sm font-semibold text-slate-900">合同信息</div>
            <Descriptions column={2} size="small">
              <Descriptions.Item label="合同编号">{textOrDash(detailOrder?.contractNo)}</Descriptions.Item>
              <Descriptions.Item label="合同状态">{enumLabel({}, "C_CONTRACT_STATUS", detailOrder?.contractStatus)}</Descriptions.Item>
              <Descriptions.Item label="签署状态">{enumLabel({}, "C_SIGN_STATUS", detailOrder?.signStatus)}</Descriptions.Item>
            </Descriptions>
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold text-slate-900">SKU 明细</div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-400">
                {skuDetailCount} 项
              </span>
              {detailOrder?.certificateId && detailOrder.sourceType !== "SKU_SINGLE_PURCHASE" ? (
                <PermissionControl permission="crm:c-order:sku-purchase:create">
                  <Button size="small" icon={<ShoppingCart size={14} />} onClick={() => setSkuPurchaseOpen(true)}>
                    购买单项服务
                  </Button>
                </PermissionControl>
              ) : null}
            </div>
          </div>
          {detailOrder?.sourceType === "SKU_SINGLE_PURCHASE" ? (
            orderSkuItems.length ? (
              <div className="space-y-3">
                {orderSkuItems.map((sku: COrderSkuItem) => (
                  <div key={sku.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-semibold text-slate-900">{sku.skuName || "-"}</div>
                        <div className="text-xs text-slate-500">{sku.skuCode || "-"}</div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Tag>{labelOf(SKU_CATEGORY_LABELS, sku.category)}</Tag>
                        <Tag color={orderSkuEntitlementColor(sku.entitlementStatus)}>
                          {orderSkuEntitlementLabel(sku.entitlementStatus)}
                        </Tag>
                      </div>
                    </div>
                    <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-4">
                      <span>交付：{labelOf(DELIVERY_TEMPLATE_LABELS, sku.deliveryTemplate)}</span>
                      <span>数量：{sku.quantity ?? 1}</span>
                      <span>金额：{formatCurrency(sku.amount)}</span>
                      <span>已付：{formatCurrency(sku.paidAmount)}</span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <Empty description="暂无 SKU 明细" />
            )
          ) : product?.skuItems?.length || relatedSkuPurchaseItems.length ? (
            <div className="space-y-4">
              {product?.skuItems?.length ? (
                <div className="space-y-3">
                  {relatedSkuPurchaseItems.length ? (
                    <div className="text-xs font-semibold text-slate-500">产品包含 SKU</div>
                  ) : null}
                  {product.skuItems.map((sku) => (
                    <div key={sku.skuId} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="font-semibold text-slate-900">{sku.displayName || sku.skuName}</div>
                          <div className="text-xs text-slate-500">{sku.skuCode}</div>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <Tag>{labelOf(SKU_CATEGORY_LABELS, sku.category)}</Tag>
                          <Tag color={sku.skuItemType === "GIFT" ? "blue" : "green"}>
                            {labelOf(SKU_ITEM_TYPE_LABELS, sku.skuItemType)}
                          </Tag>
                        </div>
                      </div>
                      <div className="mt-2 grid grid-cols-1 gap-2 text-xs text-slate-500 md:grid-cols-3">
                        <span>交付：{labelOf(DELIVERY_TEMPLATE_LABELS, sku.deliveryTemplate)}</span>
                        <span>数量：{sku.quantity ?? 1}</span>
                        <span>限制次数：{sku.limitCount ?? "-"}</span>
                      </div>
                      {sku.displayDescription ? (
                        <div className="mt-2 text-xs leading-6 text-slate-600">{sku.displayDescription}</div>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : null}
              {relatedSkuPurchaseItems.length ? (
                <div className="space-y-3">
                  <div className="text-xs font-semibold text-slate-500">补购 SKU</div>
                  {relatedSkuPurchaseItems.map((sku: COrderSkuItem) => {
                    const canOperate = canOperateRelatedSkuPurchase(sku);
                    return (
                      <div
                        key={`${sku.purchaseOrderId || sku.orderId}-${sku.id}`}
                        className="overflow-hidden rounded-[8px] border border-blue-100 bg-blue-50/50 px-3 py-3"
                      >
                        <div className="flex min-w-0 items-start justify-between gap-3">
                          <div className="min-w-0">
                            <div className="truncate whitespace-nowrap font-semibold text-slate-900">{sku.skuName || "-"}</div>
                            <div className="truncate whitespace-nowrap text-xs text-slate-500">{sku.purchaseOrderNo || "-"}</div>
                          </div>
                          <div className="flex shrink-0 flex-nowrap items-center gap-2">
                            <Tag color="blue">补购</Tag>
                            <Tag>{labelOf(SKU_CATEGORY_LABELS, sku.category)}</Tag>
                            <Tag color={orderSkuEntitlementColor(sku.entitlementStatus)}>
                              {orderSkuEntitlementLabel(sku.entitlementStatus)}
                            </Tag>
                            {canOperate ? (
                              <>
                                <PermissionControl permission="crm:c-deal:pay">
                                  <Button
                                    size="small"
                                    type="primary"
                                    loading={paying}
                                    onClick={() => void handleRelatedSkuPay(sku)}
                                  >
                                    去支付
                                  </Button>
                                </PermissionControl>
                                <PermissionControl permission="crm:c-deal:cancel">
                                  <Button
                                    size="small"
                                    danger
                                    onClick={() => void handleCancelRelatedSkuOrder(sku)}
                                  >
                                    取消订单
                                  </Button>
                                </PermissionControl>
                              </>
                            ) : null}
                          </div>
                        </div>
                        <div className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-xs text-slate-500 lg:grid-cols-4">
                          <span className="whitespace-nowrap">SKU编码：{sku.skuCode || "-"}</span>
                          <span className="whitespace-nowrap">
                            支付状态：
                            {sku.purchasePaymentStatus
                              ? fixedEnumLabels.C_PAYMENT_STATUS[sku.purchasePaymentStatus] || sku.purchasePaymentStatus
                              : "-"}
                          </span>
                          <span className="whitespace-nowrap">数量：{sku.quantity ?? 1}</span>
                          <span className="whitespace-nowrap">金额：{formatCurrency(sku.amount)}</span>
                          <span className="whitespace-nowrap">已付：{formatCurrency(sku.paidAmount)}</span>
                          <span className="whitespace-nowrap">开通：{dateTimeOrDash(sku.activatedAt)}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ) : (
            <Empty description="暂无 SKU 明细" />
          )}
        </section>
      </div>
      <RefundHistoryDrawer
        open={refundHistoryOpen}
        order={detailOrder}
        onClose={() => setRefundHistoryOpen(false)}
      />
      <OrderApprovalHistoryDrawer
        open={approvalHistoryOpen}
        order={detailOrder}
        onClose={() => setApprovalHistoryOpen(false)}
      />
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
      <COrderFundLedgerApprovalModal
        open={fundLedgerApprovalOpen}
        orders={detailOrder ? [detailOrder] : []}
        onClose={() => setFundLedgerApprovalOpen(false)}
        onSubmitted={async () => {
          await refreshDetailOrder();
        }}
      />
      <Modal
        destroyOnHidden
        open={productChangeListOpen}
        title="产品变更申请记录"
        width={760}
        footer={null}
        onCancel={() => setProductChangeListOpen(false)}
      >
        {productChangeApplications.length ? (
          <div className="max-h-[70vh] space-y-3 overflow-y-auto pr-1">
            {productChangeApplications.map((item) => {
              const canPay = item.changeStatus === "PENDING_EXTRA_PAYMENT" || item.changeStatus === "EXTRA_PAYMENT_PENDING_CONFIRM";
              return (
                <div key={item.id} className="rounded-[8px] border border-slate-100 bg-slate-50 px-3 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-slate-900">{item.applicationNo}</div>
                      <div className="text-xs text-slate-500">{dateTimeOrDash(item.createdAt)}</div>
                    </div>
                    {item.approvalInstanceId ? (
                      <button
                        type="button"
                        className="cursor-pointer border-0 bg-transparent p-0"
                        title="查看审批进程"
                        onClick={() => setApprovalInstanceId(item.approvalInstanceId)}
                      >
                        <StatusTag
                          variant={productChangeStatusVariant(item.changeStatus)}
                          label={enumLabel({}, "PRODUCT_CHANGE_STATUS", item.changeStatus)}
                        />
                      </button>
                    ) : (
                      <StatusTag
                        variant={productChangeStatusVariant(item.changeStatus)}
                        label={enumLabel({}, "PRODUCT_CHANGE_STATUS", item.changeStatus)}
                      />
                    )}
                  </div>
                  <div className="mt-2 grid grid-cols-1 gap-2 text-sm text-slate-600 md:grid-cols-2">
                    <div>原产品：{textOrDash(item.sourceProductName)}</div>
                    <div>新产品：{textOrDash(item.targetProductName)}</div>
                    <div>目标产品价格：{formatCurrency(item.targetTotalAmount)}</div>
                    <div>成交价格：{formatCurrency(item.dealPrice ?? item.targetTotalAmount)}</div>
                    <div>总差价：{formatCurrency(item.totalDiffAmount)}</div>
                    <div>{productChangeExtraPaymentLabel(item)}：{formatCurrency(item.extraPaymentAmount)}</div>
                    {Number(item.extraPaymentAmount || 0) > 0 ? (
                      <div>补款方式：{enumLabel({}, "DEAL_PAY_METHOD", item.dealPayMethod)}</div>
                    ) : null}
                    <div>需退款：{formatCurrency(item.refundAmount)}</div>
                    <div>内部推荐：{textOrDash(item.internalReferrerName)}</div>
                  </div>
                  {item.failureReason && ["FAILED", "APPROVAL_REJECTED"].includes(item.changeStatus) ? (
                    <div className="mt-2 text-sm text-rose-600">失败原因：{item.failureReason}</div>
                  ) : null}
                  {canPay ? (
                    <div className="mt-3 flex justify-end">
                      <PermissionControl permission="crm:c-order:product-change:pay">
                        <Button
                          size="small"
                          type="primary"
                          onClick={() => {
                            setProductChangeListOpen(false);
                            setProductChangePaying(item);
                          }}
                        >
                          去补款
                        </Button>
                      </PermissionControl>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : (
          <Empty description="暂无产品变更申请" />
        )}
      </Modal>
      <AppraisalFeeAdvancePaymentModal
        open={Boolean(advancePaymentPaying)}
        item={advancePaymentPaying}
        onClose={() => setAdvancePaymentPaying(null)}
        onPaid={(paidItem) => {
          setAdvancePaymentOrders((items) => items.map((item) => (item.id === paidItem.id ? paidItem : item)));
          setAdvancePaymentPaying(null);
        }}
      />
      <ProductChangePaymentModal
        open={Boolean(productChangePaying)}
        item={productChangePaying}
        onClose={() => setProductChangePaying(null)}
        onPaid={(paidItem) => {
          setProductChangeApplications((items) => items.map((item) => (item.id === paidItem.id ? paidItem : item)));
          setProductChangePaying(null);
          if (detailOrder?.id) {
            void fetchCDealDetail(detailOrder.id).then((response) => {
              setDetailOrder(orderWithRelatedSkuPurchases(response));
              setFeeItems(response.feeItems || response.order.feeItems || []);
              setAdvancePaymentOrders(response.advancePayments || response.advancePaymentOrders || []);
              setStudentReplacement(response.studentReplacement || null);
            });
          }
        }}
      />
      <Modal
        destroyOnHidden
        open={tailModalOpen}
        width={860}
        title="关联应收流水"
        confirmLoading={tailConfirming}
        okText="确认关联"
        cancelText="关闭"
        onCancel={() => setTailModalOpen(false)}
        onOk={submitTailLedgerLink}
        footer={(_, { OkBtn, CancelBtn }) => (
          <div className="flex flex-wrap items-center justify-between gap-2">
            {canShowCOrderOnlinePay(detailOrder) ? (
              <PermissionControl permission="crm:c-deal:pay">
                <Button onClick={() => void handleTailOnlinePay()}>在线支付</Button>
              </PermissionControl>
            ) : <span />}
            <Space>
              <CancelBtn />
              <OkBtn />
            </Space>
          </div>
        )}
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-500">订单编号</div>
              <div className="mt-1 font-medium text-slate-800">{textOrDash(detailOrder?.orderNo)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">已收金额</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(detailOrder?.paidAmount)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">待收金额</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(tailReceivable?.outstandingAmount ?? detailOrder?.unpaidAmount)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">到账账户</div>
              <div className="mt-1 font-medium text-slate-800">
                {detailOrder?.receiptAccountSnapshot
                  ? [
                      detailOrder.receiptAccountSnapshot.accountName,
                      detailOrder.receiptAccountSnapshot.bankName,
                      detailOrder.receiptAccountSnapshot.accountNoMasked,
                    ].filter(Boolean).join(" / ")
                  : "-"}
              </div>
            </div>
          </div>
          {tailReceivable ? (
            <>
              <FundLedgerExactSearch
                value={selectedTailLedger}
                onChange={(ledger) => {
                  setSelectedTailLedger(ledger);
                  if (ledger) {
                    tailForm.setFieldValue(
                      "settledAmount",
                      Math.min(Number(tailReceivable.outstandingAmount || 0), Number(ledger.unsettledAmount || 0)),
                    );
                  }
                }}
                loadLedgers={(ledgerNo) => loadTailLedgers(tailReceivable, ledgerNo)}
                minUnsettledAmount={Number(tailReceivable.outstandingAmount || 0)}
                emptyDescription="请输入完整流水号后搜索可关联应收流水"
              />
              <Form form={tailForm} layout="vertical">
                <Form.Item label="关联金额" name="settledAmount" rules={[{ required: true, message: "请输入关联金额" }]}>
                  <InputNumber min={0.01} precision={2} className="w-full" placeholder="请输入关联金额" />
                </Form.Item>
                <Form.Item label="备注" name="remark" rules={[{ max: 500, message: "备注不能超过 500 个字符" }]}>
                  <Input.TextArea rows={3} placeholder="请输入备注" />
                </Form.Item>
              </Form>
            </>
          ) : (
            <Empty description={tailLoading ? "正在加载应收" : "未找到该订单未结清的应收"} />
          )}
        </div>
      </Modal>
      <SignInitiationModal
        value={signInitiation}
        onClose={() => setSignInitiation(null)}
      />
      <StudentSkuPurchaseModal
        open={skuPurchaseOpen}
        order={detailOrder}
        onClose={() => setSkuPurchaseOpen(false)}
        onCreated={refreshDetailOrder}
      />
    </Drawer>
  );
}

export default COrderDetailDrawer;
