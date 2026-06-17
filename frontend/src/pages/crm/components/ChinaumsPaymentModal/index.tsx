import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Input, Modal, QRCode, Spin, Steps, message } from "antd";
import { Copy, RefreshCw } from "lucide-react";
import {
  createCDealPaymentQrCode,
  fetchCDealPaymentStatus,
  simulateCDealPayment,
  syncCDealPaymentStatus,
  type ChinaumsPaymentOrderStatus,
  type COrderItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import { enumLabel, textOrDash } from "../../cCrmShared";

type ChinaumsPaymentModalProps = {
  order: COrderItem | null;
  open: boolean;
  onClose: () => void;
  onPaid?: (order: COrderItem) => Promise<void> | void;
  onViewSignedContract?: (order: COrderItem) => void;
};

function paymentStatusVariant(status?: string) {
  if (status === "PAID") return "success";
  if (status === "CLOSED" || status === "EXPIRED") return "danger";
  if (status === "REFUNDING" || status === "REFUNDED") return "warning";
  return "info";
}

/**
 * Render the Chinaums QR payment modal and local status polling controls.
 */
function ChinaumsPaymentModal({
  order,
  open,
  onClose,
  onPaid,
  onViewSignedContract,
}: ChinaumsPaymentModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [payment, setPayment] = useState<ChinaumsPaymentOrderStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [simulating, setSimulating] = useState(false);

  const paymentUrl = payment?.billQRCode || "";
  const paid = payment?.status === "PAID" || payment?.order?.paymentStatus === "PAID";
  const signed = order?.signStatus === "SIGNED";
  const canViewSignedContract = Boolean(signed && order?.contractId && onViewSignedContract);
  const isChannelDeal = Boolean(order?.channelId);
  const isDev = import.meta.env.DEV;
  const expireText = useMemo(
    () => (payment?.expireAt ? formatDateTime(payment.expireAt) : "-"),
    [payment?.expireAt],
  );

  useEffect(() => {
    if (!open || !order) {
      setPayment(null);
      setLoading(false);
      setSyncing(false);
      return;
    }
    let ignore = false;

    async function createPayment() {
      setLoading(true);
      try {
        const result = await createCDealPaymentQrCode(order.id, { expireMinutes: 30 });
        if (!ignore) {
          setPayment(result);
          if (result.status === "PAID") {
            await onPaid?.(result.order);
          }
        }
      } catch (error) {
        if (!ignore) {
          messageApi.error(error instanceof Error ? error.message : "生成支付码失败");
        }
      } finally {
        if (!ignore) {
          setLoading(false);
        }
      }
    }

    void createPayment();
    return () => {
      ignore = true;
    };
  }, [open, order?.id]);

  useEffect(() => {
    if (!open || !order || paid) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await fetchCDealPaymentStatus(order.id);
        setPayment(result);
        if (result.status === "PAID" || result.order.paymentStatus === "PAID") {
          await onPaid?.(result.order);
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [open, order?.id, paid]);

  async function handleSync() {
    if (!order) return;
    setSyncing(true);
    try {
      const result = await syncCDealPaymentStatus(order.id);
      setPayment(result);
      if (result.status === "PAID" || result.order.paymentStatus === "PAID") {
        messageApi.success("支付已确认");
        await onPaid?.(result.order);
      } else {
        messageApi.success("支付状态已同步");
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步支付状态失败");
    } finally {
      setSyncing(false);
    }
  }

  async function handleSimulatePayment() {
    if (!order) return;
    setSimulating(true);
    try {
      const result = await simulateCDealPayment(order.id);
      const nextPayment = await fetchCDealPaymentStatus(order.id).catch(() => null);
      if (nextPayment) {
        setPayment(nextPayment);
      }
      messageApi.success("模拟支付已完成");
      await onPaid?.(nextPayment?.order || result.order);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "模拟支付失败");
    } finally {
      setSimulating(false);
    }
  }

  async function copyPaymentUrl() {
    if (!paymentUrl) return;
    await navigator.clipboard.writeText(paymentUrl);
    messageApi.success("支付链接已复制");
  }

  return (
    <Modal
      destroyOnHidden
      open={open}
      title="银联商务支付"
      width={560}
      footer={null}
      onCancel={onClose}
    >
      {contextHolder}
      <Spin spinning={loading}>
        <div className="space-y-4">
          <div className="rounded-[8px] border border-slate-100 bg-white p-3">
            <Steps
              current={1}
              items={[
                {
                  title: "签署合同",
                  description: signed
                    ? isChannelDeal
                      ? "已签署渠道合同"
                      : "合同已完成签署"
                    : isChannelDeal
                      ? "已签署渠道合同"
                      : "请先完成合同签署",
                },
                {
                  title: "发起付款",
                  description: paid ? "订单已完成支付" : "当前正在发起付款",
                },
              ]}
            />
            {canViewSignedContract && order ? (
              <div className="mt-3 flex justify-end">
                <Button size="small" color="default" variant="filled" onClick={() => onViewSignedContract?.(order)}>
                  返回上一级查看合同签署
                </Button>
              </div>
            ) : null}
          </div>
          <div className="rounded-[8px] border border-slate-100 bg-slate-50 p-3">
            <div className="grid grid-cols-1 gap-3 text-sm md:grid-cols-2">
              <div>
                <div className="text-xs text-slate-500">订单编号</div>
                <div className="mt-1 font-medium text-slate-900">{textOrDash(order?.orderNo)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">应付金额</div>
                <div className="mt-1 font-semibold text-emerald-600">{formatCurrency(order?.amount)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">客户</div>
                <div className="mt-1 text-slate-900">{textOrDash(order?.customerName)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付状态</div>
                <div className="mt-1">
                  <StatusTag
                    variant={paymentStatusVariant(payment?.status)}
                    label={enumLabel({}, "C_PAYMENT_ORDER_STATUS", payment?.status)}
                  />
                </div>
              </div>
            </div>
          </div>

          {paid ? (
            <Alert type="success" showIcon message="订单已支付" />
          ) : (
            <div className="flex flex-col items-center gap-4">
              <div className="rounded-[8px] border border-slate-100 bg-white p-4">
                <QRCode value={paymentUrl || " "} size={220} status={paymentUrl ? "active" : "loading"} />
              </div>
              <div className="w-full text-center text-sm text-slate-600">
                请让学员使用微信或支付宝扫码完成支付
              </div>
            </div>
          )}

          <div className="rounded-[8px] bg-slate-50 p-3 text-sm text-slate-700">
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              <span>支付单号：{textOrDash(payment?.paymentNo)}</span>
              <span>银联账单号：{textOrDash(payment?.billNo)}</span>
              <span>账单日期：{textOrDash(payment?.billDate)}</span>
              <span>过期时间：{expireText}</span>
            </div>
            <Input.TextArea className="mt-3" readOnly autoSize value={paymentUrl} placeholder="支付链接生成后显示" />
            <div className="mt-3 flex flex-wrap justify-end gap-2">
              <Button icon={<Copy size={15} />} disabled={!paymentUrl} onClick={copyPaymentUrl}>
                复制链接
              </Button>
              <Button icon={<RefreshCw size={15} />} loading={syncing} onClick={handleSync}>
                同步状态
              </Button>
              {isDev && !paid ? (
                <Button type="primary" loading={simulating} onClick={handleSimulatePayment}>
                  模拟支付
                </Button>
              ) : null}
            </div>
          </div>
        </div>
      </Spin>
    </Modal>
  );
}

export default ChinaumsPaymentModal;
