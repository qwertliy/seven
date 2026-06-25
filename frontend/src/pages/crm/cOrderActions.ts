import type { COrderItem } from "@/api/crm";

const ACTIVE_REFUND_STATUSES = ["PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"];
const PAYABLE_ORDER_STATUSES = new Set(["PENDING_PAY", "PARTIAL_PAID", "EFFECTIVE_PENDING_PAYMENT"]);
const SIGNABLE_CONTRACT_STATUSES = new Set(["APPROVED", "ACTIVE"]);
const CANCELLED_ORDER_STATUSES = new Set(["CANCELLED", "CANCELED"]);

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
  if (needsCOrderContractSign(order)) return false;
  if (CANCELLED_ORDER_STATUSES.has(order.status || "") || CANCELLED_ORDER_STATUSES.has(order.paymentStatus || "")) return false;
  if (order.status === "FREE_SERVICE") return false;
  if (order.paymentStatus === "PAID" || order.paymentStatus === "FREE_SERVICE") return false;
  if (!PAYABLE_ORDER_STATUSES.has(order.status)) return false;
  return (order.dealPayMethod || "ONLINE") === "ONLINE";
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
    order.orderEffectStatus !== "INVALID" &&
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
    Boolean(order.channelId) &&
    order.orderEffectStatus !== "INVALID" &&
    (order.paymentStatus === "PAID" || order.status === "FREE_SERVICE" || order.status === "EFFECTIVE_PENDING_PAYMENT")
  );
}

/**
 * Return the available invoice amount for a C-end order.
 */
export function availableCOrderInvoiceAmount(order: COrderItem) {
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
    order.orderEffectStatus !== "INVALID" &&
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
    order.orderEffectStatus !== "INVALID" &&
    Number(order.amount || 0) > 0
  );
}

/**
 * Return whether a C-end order can submit any invoice application.
 */
export function canApplyCOrderAnyInvoice(order: COrderItem) {
  return canApplyCOrderInvoice(order) || canApplyCOrderAdvanceInvoice(order);
}

/**
 * Return whether a C-end order can be selected for batch deal-list actions.
 */
export function canSelectCOrderForBatch(order: COrderItem) {
  return order.paymentStatus !== "UNPAID" && !CANCELLED_ORDER_STATUSES.has(order.status || "") && (canApplyCOrderRefund(order) || canApplyCOrderInvoice(order));
}
