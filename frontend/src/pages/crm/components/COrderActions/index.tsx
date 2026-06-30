import { Button, Dropdown, type MenuProps } from "antd";
import type { COrderItem } from "@/api/crm";
import useAuth from "@/components/auth/useAuth";
import { canAccessCOrderRow, hasPermission } from "@/components/auth/permission";
import {
  canApplyCOrderAnyInvoice,
  canApplyCOrderProductChange,
  canApplyCOrderRefund,
  canApplyCOrderStudentReplacement,
  canCancelCOrder,
  canShowCOrderOnlinePay,
  canStartCOrderContractSign,
} from "@/pages/crm/cOrderActions";

type COrderActionsProps = {
  order: COrderItem;
  contractSigningOrderId?: number;
  onView: (order: COrderItem) => void;
  onSign?: (order: COrderItem) => void;
  onContractPreview?: (order: COrderItem) => void;
  onPay?: (order: COrderItem) => void;
  onCancel?: (order: COrderItem) => void;
  onRefund?: (order: COrderItem) => void;
  onProductChange?: (order: COrderItem) => void;
  onStudentReplacement?: (order: COrderItem) => void;
  onLedger?: (order: COrderItem) => void;
  onMaterial?: (order: COrderItem) => void;
  onInvoice?: (order: COrderItem) => void;
  onHanlianSync?: (order: COrderItem) => void;
  onHanlianSyncLog?: (order: COrderItem) => void;
};

/**
 * Render the shared C-end order operation buttons used by deal and student order lists.
 */
function COrderActions({
  order,
  contractSigningOrderId,
  onView,
  onSign,
  onContractPreview,
  onPay,
  onCancel,
  onRefund,
  onProductChange,
  onStudentReplacement,
  onLedger,
  onMaterial,
  onInvoice,
  onHanlianSync,
  onHanlianSyncLog,
}: COrderActionsProps) {
  const { user } = useAuth();
  const can = (permission: string) => hasPermission(user, permission);
  const canAsSuperAdmin = (permission: string) => can(permission) || Boolean(user?.roleCodes?.includes("SUPER_ADMIN"));
  const canOperate = (permission: string) => order.operationScopes?.[permission] === true;
  const canAccessRow = canAccessCOrderRow(user, order);
  const moreItems: MenuProps["items"] = [];

  if (canAccessRow && onSign && canStartCOrderContractSign(order) && can("crm:c-contract:sign")) {
    moreItems.push({
      key: "sign",
      label: "签署合同",
      disabled: contractSigningOrderId === order.id,
    });
  }
  if (canAccessRow && onContractPreview && order.contractId && can("crm:c-contract:list")) {
    moreItems.push({
      key: "contract-preview",
      label: "合同预览",
    });
  }
  if (canOperate("crm:c-deal:pay") && onPay && canShowCOrderOnlinePay(order) && can("crm:c-deal:pay")) {
    moreItems.push({ key: "pay", label: "在线支付" });
  }
  if (canOperate("crm:c-deal:cancel") && onCancel && canCancelCOrder(order) && can("crm:c-deal:cancel")) {
    moreItems.push({ key: "cancel", label: "取消订单" });
  }
  if (canOperate("crm:c-deal:refund-apply") && onRefund && canApplyCOrderRefund(order) && can("crm:c-deal:refund-apply")) {
    moreItems.push({ key: "refund", label: "申请退款" });
  }
  if (canOperate("crm:c-order:product-change-apply") && onProductChange && canApplyCOrderProductChange(order) && can("crm:c-order:product-change-apply")) {
    moreItems.push({ key: "product-change", label: "变更产品" });
  }
  if (
    canOperate("crm:c-order:student-replacement-apply") &&
    onStudentReplacement &&
    canApplyCOrderStudentReplacement(order) &&
    canAsSuperAdmin("crm:c-order:student-replacement-apply")
  ) {
    moreItems.push({ key: "student-replacement", label: "换人申请" });
  }
  if (canOperate("crm:c-deal:ledger-records") && onLedger && can("crm:c-deal:ledger-records")) {
    moreItems.push({ key: "ledger", label: "订单流水" });
  }
  if (
    onMaterial &&
    Boolean(order.studentId) &&
    (
      (canOperate("crm:c-deal:material:update") && can("crm:c-deal:material:update")) ||
      (canOperate("education:student:material:update") && can("education:student:material:update"))
    )
  ) {
    moreItems.push({ key: "material", label: "资料填写" });
  }
  if (canOperate("crm:c-deal:invoice-apply") && onInvoice && canApplyCOrderAnyInvoice(order) && can("crm:c-deal:invoice-apply")) {
    moreItems.push({ key: "invoice", label: "开票" });
  }
  if (canOperate("crm:c-deal:hanlian-sync") && onHanlianSync && can("crm:c-deal:hanlian-sync")) {
    moreItems.push({ key: "hanlian-sync", label: "推送学苑" });
  }
  if (canOperate("crm:c-deal:hanlian-sync-log") && onHanlianSyncLog && can("crm:c-deal:hanlian-sync-log")) {
    moreItems.push({ key: "hanlian-sync-log", label: "查看同步日志" });
  }

  const onMoreClick: MenuProps["onClick"] = ({ key }) => {
    if (key === "sign") onSign?.(order);
    if (key === "contract-preview") onContractPreview?.(order);
    if (key === "pay") onPay?.(order);
    if (key === "cancel") onCancel?.(order);
    if (key === "refund") onRefund?.(order);
    if (key === "product-change") onProductChange?.(order);
    if (key === "student-replacement") onStudentReplacement?.(order);
    if (key === "ledger") onLedger?.(order);
    if (key === "material") onMaterial?.(order);
    if (key === "invoice") onInvoice?.(order);
    if (key === "hanlian-sync") onHanlianSync?.(order);
    if (key === "hanlian-sync-log") onHanlianSyncLog?.(order);
  };

  return (
    <div className="prototype-table-actions pr-2">
      <Button size="small" color="default" variant="filled" onClick={() => onView(order)}>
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
}

export default COrderActions;
