import type { COrderItem } from "@/api/crm";

const PAYABLE_ORDER_STATUSES = new Set(["PENDING_PAY", "EFFECTIVE_PENDING_PAYMENT"]);
const SIGNABLE_CONTRACT_STATUSES = new Set(["APPROVED", "ACTIVE"]);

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
  if (order.status === "CANCELLED" || order.status === "CANCELED" || order.status === "FREE_SERVICE") return false;
  if (order.paymentStatus === "PAID" || order.paymentStatus === "FREE_SERVICE") return false;
  if (!PAYABLE_ORDER_STATUSES.has(order.status)) return false;
  return (order.dealPayMethod || "ONLINE") === "ONLINE";
}
