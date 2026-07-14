import type { CConfirmDealPayload, COrderItem } from "@/api/crm";

const ACTIVE_REFUND_STATUSES = ["PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"];
const PAYABLE_ORDER_STATUSES = new Set(["PENDING_PAY", "PARTIAL_PAID", "EFFECTIVE_PENDING_PAYMENT", "PENDING_EXTRA_PAYMENT"]);
const PRODUCT_CHANGE_EXTRA_PAYMENT_STATUSES = new Set(["PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"]);
const SIGNABLE_CONTRACT_STATUSES = new Set(["APPROVED", "ACTIVE"]);
const CANCELLED_ORDER_STATUSES = new Set(["CANCELLED", "CANCELED"]);

function hasEffectiveOrderStatus(order?: COrderItem | null) {
  return !order?.orderEffectStatus || order.orderEffectStatus === "VALID";
}

function canUseFinancialActions(order?: COrderItem | null) {
  return Boolean(
    order &&
    (hasEffectiveOrderStatus(order) || (order.orderEffectStatus === "INVALID" && order.orderEffectReason === "PRODUCT_CHANGED")),
  );
}

/**
 * Return whether a C-end order still needs the customer contract to be signed.
 */
export function needsCOrderContractSign(order?: COrderItem | null) {
  return Boolean(order?.contractId && order.signStatus !== "SIGNED");
}

/**
 * Return whether a C-end order can start the electronic contract signing flow.
 */
export function canStartCOrderContractSign(order?: COrderItem | null) {
  return Boolean(
    needsCOrderContractSign(order) &&
    SIGNABLE_CONTRACT_STATUSES.has(order?.contractStatus || ""),
  );
}

/**
 * Return whether a C-end order should expose the online payment action.
 */
export function canShowCOrderOnlinePay(order?: COrderItem | null) {
  if (!order) return false;
  if (PRODUCT_CHANGE_EXTRA_PAYMENT_STATUSES.has(order.latestProductChangeStatus || "")) return false;
  if (needsCOrderContractSign(order)) return false;
  if (CANCELLED_ORDER_STATUSES.has(order.status || "") || CANCELLED_ORDER_STATUSES.has(order.paymentStatus || "")) return false;
  if (order.status === "FREE_SERVICE") return false;
  if (order.paymentStatus === "PAID" || order.paymentStatus === "FREE_SERVICE") return false;
  if (!PAYABLE_ORDER_STATUSES.has(order.status)) return false;
  if (order.status === "EFFECTIVE_PENDING_PAYMENT" && !order.dealPayMethod) return false;
  return (order.dealPayMethod || "ONLINE") === "ONLINE";
}

/**
 * Return the outstanding amount that can be matched by receivable ledger confirmation.
 */
export function cOrderReceivableAmount(order?: COrderItem | null) {
  if (!order) return 0;
  return Math.max(
    0,
    Number(
      order.unpaidAmount ??
        Number(order.amount || 0) - Number(order.paidAmount || 0),
    ),
  );
}

/**
 * Return whether a C-end order can confirm its receivable by matching a fund ledger.
 */
export function canLinkCOrderReceivable(order?: COrderItem | null) {
  if (!order) return false;
  const outstandingAmount = cOrderReceivableAmount(order);
  if (outstandingAmount <= 0) return false;
  if (order.status === "PARTIAL_PAID" && Number(order.paidAmount || 0) > 0) return true;
  return (
    order.status === "EFFECTIVE_PENDING_PAYMENT" &&
    ["UNPAID", "PARTIAL"].includes(order.paymentStatus || "")
  );
}

/**
 * Return an order that should open the online payment modal after deal creation.
 */
export function orderForAutoOnlinePayment(order: COrderItem, payload: CConfirmDealPayload, requiresApproval = false) {
  const dealPayMethod = payload.dealPayMethod || "ONLINE";
  if (requiresApproval || payload.serviceFirst || order.serviceFirst) return null;
  const nextOrder = {
    ...order,
    dealPayMethod,
    paymentBusinessSubjectId:
      !["SCAN_PAY", "BANK_TRANSFER", "FREE_SERVICE"].includes(dealPayMethod)
        ? payload.businessSubjectId || order.paymentBusinessSubjectId
        : order.paymentBusinessSubjectId,
  };
  if (dealPayMethod !== "ONLINE") return null;
  return canShowCOrderOnlinePay(nextOrder) ? nextOrder : null;
}

/**
 * Return whether a C-end order has become effective and can show head teacher contact.
 */
export function isEffectiveCOrder(order?: COrderItem | null) {
  if (!order) return false;
  if (!hasEffectiveOrderStatus(order)) return false;
  if (!order.studentId) return false;
  if (order.paymentStatus === "PAID") return true;
  if (order.paymentStatus === "FREE_SERVICE" && order.freeServiceApprovalStatus === "APPROVED") return true;
  if (order.status === "FREE_SERVICE" && order.freeServiceApprovalStatus === "APPROVED") return true;
  if (order.serviceFirst && order.serviceFirstApprovalStatus === "APPROVED") return true;
  if (order.status === "EFFECTIVE_PENDING_PAYMENT" || order.status === "PENDING_EXTRA_PAYMENT") return true;
  return false;
}

/**
 * Return whether a C-end order can be canceled.
 */
export function canCancelCOrder(order?: COrderItem | null) {
  if (!order) return false;
  if (CANCELLED_ORDER_STATUSES.has(order.status || "") || CANCELLED_ORDER_STATUSES.has(order.paymentStatus || "")) return false;
  if (order.paymentStatus === "PAID" || order.paymentStatus === "PARTIAL" || order.paymentStatus === "FREE_SERVICE") return false;
  return PAYABLE_ORDER_STATUSES.has(order.status) || order.status === "EFFECTIVE_PENDING_PAYMENT";
}

/**
 * Return the remaining refundable amount for a C-end order.
 */
export function remainingCOrderRefundAmount(order: COrderItem) {
  return Math.max(0, Number(order.paidAmount || 0) - Number(order.refundedAmount || 0));
}

/**
 * Return whether a C-end order can submit a refund application.
 */
export function canApplyCOrderRefund(order: COrderItem) {
  return (
    canUseFinancialActions(order) &&
    order.status !== "PENDING_PAY" &&
    order.status !== "CANCELLED" &&
    order.status !== "CANCELED" &&
    Number(order.paidAmount || 0) > 0 &&
    remainingCOrderRefundAmount(order) > 0 &&
    !ACTIVE_REFUND_STATUSES.includes(order.refundStatus || "")
  );
}

/**
 * Return whether a C-end order can submit a product-change application.
 */
export function canApplyCOrderProductChange(order: COrderItem) {
  return (
    order.paymentStatus === "PAID" &&
    hasEffectiveOrderStatus(order) &&
    !ACTIVE_REFUND_STATUSES.includes(order.refundStatus || "") &&
    !order.hasActiveProductChange
  );
}

/**
 * Return whether a C-end order can submit a student replacement application.
 */
export function canApplyCOrderStudentReplacement(order: COrderItem) {
  return (
    Boolean(order.studentId) &&
    hasEffectiveOrderStatus(order) &&
    (order.paymentStatus === "PAID" || order.status === "FREE_SERVICE" || order.status === "EFFECTIVE_PENDING_PAYMENT")
  );
}

/**
 * Return the available invoice amount for a C-end order.
 */
export function availableCOrderInvoiceAmount(order: COrderItem) {
  if (order.paymentStatus === "UNPAID") {
    return Math.max(
      0,
      Number(order.amount || 0) - Number(order.issuedInvoiceAmount || 0) - Number(order.approvingInvoiceAmount || 0),
    );
  }
  return Math.max(0, Number(order.availableInvoiceAmount ?? order.paidAmount ?? 0));
}

/**
 * Return whether a paid C-end order can submit a normal invoice application.
 */
export function canApplyCOrderInvoice(order: COrderItem) {
  return (
    order.paymentStatus === "PAID" &&
    order.status !== "CANCELLED" &&
    order.status !== "CANCELED" &&
    canUseFinancialActions(order) &&
    availableCOrderInvoiceAmount(order) > 0
  );
}

/**
 * Return whether an unpaid C-end order can submit an advance invoice application.
 */
export function canApplyCOrderAdvanceInvoice(order: COrderItem) {
  return (
    order.paymentStatus === "UNPAID" &&
    order.status !== "CANCELLED" &&
    order.status !== "CANCELED" &&
    canUseFinancialActions(order) &&
    availableCOrderInvoiceAmount(order) > 0
  );
}

/**
 * Return whether a C-end order can submit any invoice application.
 */
export function canApplyCOrderAnyInvoice(order: COrderItem) {
  return canApplyCOrderInvoice(order) || canApplyCOrderAdvanceInvoice(order);
}

/**
 * Return whether a C-end order can be selected for fund-ledger link actions.
 */
export function canSelectCOrderForFundLedgerLink(order: COrderItem) {
  return ["SCAN_PAY", "BANK_TRANSFER"].includes(order.dealPayMethod || "") && order.paymentStatus === "UNPAID" && !CANCELLED_ORDER_STATUSES.has(order.status || "");
}

/**
 * Return whether a C-end order can be selected for batch deal-list actions.
 */
export function canSelectCOrderForBatch(order: COrderItem) {
  return (
    !CANCELLED_ORDER_STATUSES.has(order.status || "") &&
    (canApplyCOrderRefund(order) || canApplyCOrderInvoice(order) || canApplyCOrderAdvanceInvoice(order))
  );
}
