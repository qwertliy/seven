import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Descriptions, Drawer, Empty, Tag, message } from "antd";
import type { COrderItem } from "@/api/crm";
import ApprovalStatusTag from "@/components/approval/ApprovalStatusTag";
import PermissionControl from "@/components/auth/PermissionControl";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  DELIVERY_TEMPLATE_LABELS,
  PRODUCT_TYPE_LABELS,
  SALES_CHANNEL_LABELS,
  SKU_CATEGORY_LABELS,
  SKU_ITEM_TYPE_LABELS,
} from "@/constants/product";
import { formatCurrency } from "@/components/crm/crmShared";
import COrderStatusTag from "@/components/COrderStatusTag";
import StatusTag from "@/components/StatusTag";
import RefundHistoryDrawer from "@/pages/crm/components/RefundHistoryDrawer";
import OrderApprovalHistoryDrawer from "@/pages/crm/components/OrderApprovalHistoryDrawer";
import { dateTimeOrDash, enumLabel, textOrDash } from "../../cCrmShared";

type LabelMap = Record<string, string>;

function labelOf(labels: LabelMap, value?: string) {
  if (!value) return "-";
  return labels[value] ?? value;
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
  onPay?: (order: COrderItem) => void;
}) {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [paying, setPaying] = useState(false);
  const [refundHistoryOpen, setRefundHistoryOpen] = useState(false);
  const [approvalHistoryOpen, setApprovalHistoryOpen] = useState(false);
  const product = order?.productDetail;
  const unpaid = order?.status === "PENDING_PAY";
  const isFreeServiceOrder = order?.status === "FREE_SERVICE" || order?.paymentStatus === "FREE_SERVICE";
  const isServiceFirstOrder = Boolean(order?.serviceFirst);
  const hasRefundHistory = Number(order?.refundedAmount || 0) > 0 || order?.refundStatus === "REFUNDED" || order?.refundStatus === "PARTIAL_REFUNDED";
  const hasSupplier = Boolean(order?.supplierId);

  async function handlePay() {
    if (!order) return;
    setPaying(true);
    try {
      onPay?.(order);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "支付失败");
    } finally {
      setPaying(false);
    }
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
          {order?.latestApproval ? (
            <Button color="default" variant="filled" onClick={() => setApprovalHistoryOpen(true)}>
              审批记录
            </Button>
          ) : null}
          {unpaid ? (
            <PermissionControl permission="crm:c-deal:pay">
              <Button type="primary" loading={payLoading || paying} onClick={handlePay}>
                去支付
              </Button>
            </PermissionControl>
          ) : null}
        </div>
      }
      onClose={onClose}
    >
      {contextHolder}
      <div className="space-y-4">
        {unpaid && !isFreeServiceOrder ? (
          <div className="rounded-[8px] border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            当前订单尚未支付，生成银联商务支付码后可让学员扫码完成付款。
          </div>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">订单信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="订单编号">{textOrDash(order?.orderNo)}</Descriptions.Item>
            <Descriptions.Item label="订单状态">
              <COrderStatusTag
                status={order?.status}
                refundStatus={order?.refundStatus}
                orderEffectStatus={order?.orderEffectStatus}
                orderEffectReason={order?.orderEffectReason}
                paidAmount={order?.paidAmount}
                refundedAmount={order?.refundedAmount}
              />
            </Descriptions.Item>
            <Descriptions.Item label="成交金额">{formatCurrency(order?.amount)}</Descriptions.Item>
            <Descriptions.Item label="已收金额">{formatCurrency(order?.paidAmount)}</Descriptions.Item>
            <Descriptions.Item label="支付方式">{enumLabel({}, "DEAL_PAY_METHOD", order?.dealPayMethod)}</Descriptions.Item>
            <Descriptions.Item label="支付状态">
              <StatusTag
                variant={order?.paymentStatus === "PAID" ? "success" : order?.paymentStatus === "FREE_SERVICE" ? "info" : "warning"}
                label={enumLabel({}, "C_PAYMENT_STATUS", order?.paymentStatus)}
              />
            </Descriptions.Item>
            {order?.receiptAccountSnapshot ? (
              <Descriptions.Item label="到账账户" span={2}>
                {[
                  order.receiptAccountSnapshot.accountName,
                  order.receiptAccountSnapshot.bankName,
                  order.receiptAccountSnapshot.accountNoMasked,
                ].filter(Boolean).join(" / ")}
              </Descriptions.Item>
            ) : null}
            {order?.fundLedgerId ? (
              <>
                <Descriptions.Item label="关联流水">
                  {String(order.fundLedgerSnapshot?.ledgerNo || order.fundLedgerId || "-")}
                </Descriptions.Item>
              </>
            ) : null}
            {order?.latestApproval ? (
              <Descriptions.Item label="审批">
                <Button
                  type="link"
                  size="small"
                  className="h-auto px-0"
                  onClick={() => setApprovalHistoryOpen(true)}
                >
                  <span className="flex items-center gap-2">
                    <ApprovalStatusTag status={order.latestApproval.status} />
                    <span className="text-xs text-slate-500">
                      {order.latestApproval.bizTypeLabel || "审批"}
                    </span>
                  </span>
                </Button>
              </Descriptions.Item>
            ) : null}
            {isServiceFirstOrder ? (
              <>
                <Descriptions.Item label="审批通过时间">{dateTimeOrDash(order?.serviceFirstApprovedAt)}</Descriptions.Item>
                <Descriptions.Item label="申请原因" span={2}>{textOrDash(order?.serviceFirstReason)}</Descriptions.Item>
              </>
            ) : null}
            <Descriptions.Item label="创建时间">{dateTimeOrDash(order?.createdAt)}</Descriptions.Item>
            <Descriptions.Item label="合同编号">{textOrDash(order?.contractNo)}</Descriptions.Item>
            <Descriptions.Item label="签署状态">{enumLabel({}, "C_SIGN_STATUS", order?.signStatus)}</Descriptions.Item>
            <Descriptions.Item label="成交渠道">{textOrDash(order?.channelName)}</Descriptions.Item>
            <Descriptions.Item label="备注" span={2}>{textOrDash(order?.remark)}</Descriptions.Item>
          </Descriptions>
        </section>

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">客户信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="客户姓名">{textOrDash(order?.customerName)}</Descriptions.Item>
            <Descriptions.Item label="手机号">{textOrDash(order?.phone)}</Descriptions.Item>
            <Descriptions.Item label="客户ID">{textOrDash(order?.customerId)}</Descriptions.Item>
            <Descriptions.Item label="关联线索">{textOrDash(order?.leadId)}</Descriptions.Item>
            <Descriptions.Item label="关联学员">{textOrDash(order?.studentId)}</Descriptions.Item>
            <Descriptions.Item label="负责人">{textOrDash(order?.ownerName)}</Descriptions.Item>
          </Descriptions>
        </section>

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">产品信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="产品名称">{textOrDash(product?.productName || order?.productName)}</Descriptions.Item>
            <Descriptions.Item label="产品编码">{textOrDash(product?.productCode)}</Descriptions.Item>
            <Descriptions.Item label="产品类型">{labelOf(PRODUCT_TYPE_LABELS, product?.productType)}</Descriptions.Item>
            <Descriptions.Item label="销售渠道">{labelOf(SALES_CHANNEL_LABELS, product?.salesChannel)}</Descriptions.Item>
            <Descriptions.Item label="证书">{textOrDash(product?.certificateName || order?.certificateName || order?.certificateType)}</Descriptions.Item>
            <Descriptions.Item label="协议价">{product?.isAgreementPrice ? "是" : "否"}</Descriptions.Item>
            <Descriptions.Item label="销售价">{product?.salePrice ? formatCurrency(Number(product.salePrice)) : formatCurrency(order?.amount)}</Descriptions.Item>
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
                    navigate(`/system/suppliers/${order?.supplierId}`);
                  }}
                >
                  查看供应商
                </Button>
              </PermissionControl>
            </div>
            <Descriptions column={2} size="small">
              <Descriptions.Item label="供应商">{textOrDash(order?.supplierNameSnapshot)}</Descriptions.Item>
              <Descriptions.Item label="供应产品">{textOrDash(order?.supplierProductNameSnapshot)}</Descriptions.Item>
              <Descriptions.Item label="供应价格">
                {order?.supplierPriceSnapshot !== undefined && order?.supplierPriceSnapshot !== null
                  ? `${formatCurrency(order.supplierPriceSnapshot)}${order.supplierPriceUnitSnapshot ? `/${order.supplierPriceUnitSnapshot}` : ""}`
                  : "-"}
              </Descriptions.Item>
              <Descriptions.Item label="绑定时间">{dateTimeOrDash(order?.supplierBoundAt)}</Descriptions.Item>
              <Descriptions.Item label="绑定人" span={2}>
                {order?.supplierBoundBy ? <UserProfilePopover userId={order.supplierBoundBy} /> : "-"}
              </Descriptions.Item>
            </Descriptions>
          </section>
        ) : null}

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 text-sm font-semibold text-slate-900">合同信息</div>
          <Descriptions column={2} size="small">
            <Descriptions.Item label="合同编号">{textOrDash(order?.contractNo)}</Descriptions.Item>
            <Descriptions.Item label="合同状态">{enumLabel({}, "C_CONTRACT_STATUS", order?.contractStatus)}</Descriptions.Item>
            <Descriptions.Item label="签署状态">{enumLabel({}, "C_SIGN_STATUS", order?.signStatus)}</Descriptions.Item>
          </Descriptions>
        </section>

        <section className="rounded-[8px] border border-slate-100 bg-white p-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="text-sm font-semibold text-slate-900">SKU 明细</div>
            <span className="text-xs text-slate-400">{product?.skuItems?.length ?? 0} 项</span>
          </div>
          {product?.skuItems?.length ? (
            <div className="space-y-3">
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
          ) : (
            <Empty description="暂无 SKU 明细" />
          )}
        </section>
      </div>
      <RefundHistoryDrawer
        open={refundHistoryOpen}
        order={order}
        onClose={() => setRefundHistoryOpen(false)}
      />
      <OrderApprovalHistoryDrawer
        open={approvalHistoryOpen}
        order={order}
        onClose={() => setApprovalHistoryOpen(false)}
      />
    </Drawer>
  );
}

export default COrderDetailDrawer;
