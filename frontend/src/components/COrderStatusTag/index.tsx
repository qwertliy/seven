import StatusTag from "@/components/StatusTag";
import { enumLabel } from "@/pages/crm/cCrmShared";

type COrderStatusTagProps = {
  status?: string | null;
  refundStatus?: string | null;
  orderEffectStatus?: string | null;
  orderEffectReason?: string | null;
  paidAmount?: number | null;
  refundedAmount?: number | null;
  depositEnabled?: boolean | null;
};

function orderStatusVariant(status?: string | null, refundedAmount?: number | null, paidAmount?: number | null) {
  if (status === "INVALID") return "danger" as const;
  if (status === "PENDING_APPROVAL") return "warning" as const;
  if (paidAmount && refundedAmount !== null && refundedAmount !== undefined && Number(refundedAmount) >= Number(paidAmount)) {
    return "danger" as const;
  }
  if (status === "PAID") return "success" as const;
  if (status === "PARTIAL_PAID") return "warning" as const;
  if (status === "FREE_SERVICE") return "info" as const;
  if (status === "EFFECTIVE_PENDING_PAYMENT") return "warning" as const;
  if (status === "PENDING_EXTRA_PAYMENT") return "warning" as const;
  if (status === "PARTIAL_REFUNDED") return "warning" as const;
  if (status === "REFUNDED") return "danger" as const;
  if (status === "CANCELLED" || status === "CANCELED") return "danger" as const;
  return "info" as const;
}

function refundProgressTag(refundStatus?: string | null) {
  if (["PENDING_APPROVAL", "APPROVING"].includes(refundStatus || "")) {
    return <StatusTag variant="warning" label="退费审批中" />;
  }
  if (["PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"].includes(refundStatus || "")) {
    return <StatusTag variant="warning" label="退费中" />;
  }
  if (refundStatus === "SUPPLIER_REFUND_PENDING") {
    return <StatusTag variant="warning" label="待确认供应商退款" />;
  }
  return null;
}

/**
 * Render the unified C-end order status with refund and invalid-order context.
 */
function COrderStatusTag({
  status,
  refundStatus,
  orderEffectStatus,
  orderEffectReason,
  paidAmount,
  refundedAmount,
  depositEnabled,
}: COrderStatusTagProps) {
  const isInvalidOrder = orderEffectStatus === "INVALID";
  const isPendingEffectiveApproval = orderEffectStatus === "PENDING_APPROVAL";
  const effectLabel = enumLabel({}, "ORDER_EFFECT_REASON", orderEffectReason) || "订单失效";
  const displayStatus =
    isInvalidOrder
      ? "INVALID"
      : isPendingEffectiveApproval
      ? "PENDING_APPROVAL"
      : refundStatus === "REFUNDED" || refundStatus === "PARTIAL_REFUNDED"
      ? refundStatus
      : paidAmount && refundedAmount !== null && refundedAmount !== undefined && Number(refundedAmount) >= Number(paidAmount)
      ? "REFUNDED"
      : status;
  const isDepositPartialPaid = displayStatus === "PARTIAL_PAID" && Boolean(depositEnabled);
  const statusLabel =
    displayStatus === "INVALID"
      ? "已失效"
      : displayStatus === "PENDING_APPROVAL"
      ? "待审批生效"
      : isDepositPartialPaid
      ? "定金已付"
      : enumLabel({}, "C_ORDER_STATUS", displayStatus);
  const displayLabel =
    isInvalidOrder && effectLabel
      ? `${statusLabel}（${effectLabel}）`
      : isPendingEffectiveApproval && effectLabel
        ? `${statusLabel}（${effectLabel}）`
      : isDepositPartialPaid
        ? "定金已付，待付尾款"
        : statusLabel;

  return (
    <div className="flex flex-wrap gap-1">
      <StatusTag
        variant={orderStatusVariant(displayStatus, refundedAmount, paidAmount)}
        label={displayLabel}
      />
      {refundProgressTag(refundStatus)}
    </div>
  );
}

export default COrderStatusTag;
