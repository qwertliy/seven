import { useEffect, useMemo, useRef, useState } from "react";
import { Alert, Button, Input, Modal, QRCode, Spin, Steps, message } from "antd";
import { Copy, RefreshCw } from "lucide-react";
import {
  createCDealPaymentQrCode,
  fetchCDealPaymentStatus,
  fetchPaymentBusinessSubjectOptions,
  refreshCDealPaymentQrCode,
  simulateCDealPayment,
  syncCDealPaymentStatus,
  type BusinessSubjectItem,
  type ChinaumsPaymentOrderStatus,
  type COrderItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatCurrency } from "@/components/crm/crmShared";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import { showCOrderHeadTeacherWechatModal } from "../../cOrderEffectiveNotice";
import { enumLabel, textOrDash } from "../../cCrmShared";

type ChinaumsPaymentModalProps = {
  order: COrderItem | null;
  open: boolean;
  onClose: () => void;
  onPaid?: (order: COrderItem) => Promise<void> | void;
  onViewSignedContract?: (order: COrderItem) => void;
  paymentAmount?: number;
  paymentTitle?: string;
};

function paymentStatusVariant(status?: string) {
  if (status === "PAID") return "success";
  if (status === "CLOSED" || status === "EXPIRED") return "danger";
  if (status === "REFUNDING" || status === "REFUNDED") return "warning";
  return "info";
}

function receiptAccountSubjectId(order?: COrderItem | null) {
  const value = order?.receiptAccountSnapshot?.businessSubjectId;
  return value ? Number(value) : undefined;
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
  paymentAmount,
  paymentTitle,
}: ChinaumsPaymentModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [payment, setPayment] = useState<ChinaumsPaymentOrderStatus | null>(null);
  const [businessSubjects, setBusinessSubjects] = useState<BusinessSubjectItem[]>([]);
  const [selectedBusinessSubjectId, setSelectedBusinessSubjectId] = useState<number | undefined>();
  const [subjectLoaded, setSubjectLoaded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const createPaymentRequestKeyRef = useRef<string | null>(null);
  const onPaidRef = useRef(onPaid);

  const paymentUrl = payment?.billQRCode || "";
  const paid = payment?.status === "PAID" || payment?.order?.paymentStatus === "PAID";
  const orderId = order?.id;
  const orderPaymentBusinessSubjectId = order?.paymentBusinessSubjectId;
  const signed = order?.signStatus === "SIGNED";
  const canViewSignedContract = Boolean(signed && order?.contractId && onViewSignedContract);
  const isChannelDeal = Boolean(order?.channelId);
  const hasContract = Boolean(order?.contractId);
  const paymentStepItems = useMemo(
    () =>
      hasContract
        ? [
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
          ]
        : [
            {
              title: "发起付款",
              description: paid ? "订单已完成支付" : "当前正在发起付款",
            },
          ],
    [hasContract, isChannelDeal, paid, signed],
  );
  const isDev = import.meta.env.DEV;
  const selectedBusinessSubjectName = businessSubjects.find((item) => item.id === selectedBusinessSubjectId)?.subjectName;
  const receiptSubjectId = receiptAccountSubjectId(order);
  const receiptSubjectName = order?.receiptAccountSnapshot?.businessSubjectName;
  const hasReceiptAccount = Boolean(order?.receiptAccountId || order?.receiptAccountSnapshot);
  const fixedBusinessSubjectId = hasReceiptAccount ? receiptSubjectId : orderPaymentBusinessSubjectId;
  const fixedBusinessSubjectName = hasReceiptAccount ? receiptSubjectName : order?.paymentBusinessSubjectName;
  const canSelectBusinessSubject = !fixedBusinessSubjectId && !hasReceiptAccount;
  const requestBusinessSubjectId = fixedBusinessSubjectId || (canSelectBusinessSubject ? selectedBusinessSubjectId : undefined);
  const paymentBusinessSubjectName =
    payment?.order?.paymentBusinessSubjectName ||
    selectedBusinessSubjectName ||
    fixedBusinessSubjectName ||
    order?.paymentBusinessSubjectName;
  const currentPaymentAmount = paymentAmount ?? Math.max(0, Number(order?.amount ?? 0) - Number(order?.paidAmount ?? 0));
  const paymentAmountCent = Math.round(currentPaymentAmount * 100);
  const paymentRequestKey = open && orderId && subjectLoaded && (requestBusinessSubjectId || hasReceiptAccount)
    ? `${orderId}:${requestBusinessSubjectId || "receipt-account"}:${paymentAmountCent}`
    : "";
  const expireText = useMemo(
    () => (payment?.expireAt ? formatDateTime(payment.expireAt) : "-"),
    [payment?.expireAt],
  );

  useEffect(() => {
    onPaidRef.current = onPaid;
  }, [onPaid]);

  useEffect(() => {
    if (!open || !orderId) {
      setPayment(null);
      setBusinessSubjects([]);
      setSelectedBusinessSubjectId(undefined);
      setSubjectLoaded(false);
      setLoading(false);
      setSyncing(false);
      setRefreshing(false);
      createPaymentRequestKeyRef.current = null;
      return;
    }
    let ignore = false;
    setPayment(null);
    setSubjectLoaded(false);
    fetchPaymentBusinessSubjectOptions()
      .then((items) => {
        if (ignore) return;
        setBusinessSubjects(items);
        const orderSubjectAvailable = items.some((item) => item.id === fixedBusinessSubjectId);
        const initialSubjectId =
          (orderSubjectAvailable ? fixedBusinessSubjectId : undefined) ||
          (hasReceiptAccount ? undefined : items.find((item) => item.isDefault)?.id || items[0]?.id);
        setSelectedBusinessSubjectId(initialSubjectId);
      })
      .catch(() => {
        if (ignore) return;
        setBusinessSubjects([]);
        setSelectedBusinessSubjectId(undefined);
      })
      .finally(() => {
        if (!ignore) {
          setSubjectLoaded(true);
        }
      });
    return () => {
      ignore = true;
    };
  }, [open, orderId, orderPaymentBusinessSubjectId, receiptSubjectId, hasReceiptAccount]);

  async function handlePaidOrder(paidOrder: COrderItem) {
    showCOrderHeadTeacherWechatModal(paidOrder);
    await onPaidRef.current?.(paidOrder);
  }

  useEffect(() => {
    if (!open || !orderId || !subjectLoaded || payment || !paymentRequestKey) {
      return;
    }
    if (createPaymentRequestKeyRef.current === paymentRequestKey) {
      return;
    }
    let ignore = false;
    createPaymentRequestKeyRef.current = paymentRequestKey;

    async function createPayment() {
      setLoading(true);
      try {
        const result = await createCDealPaymentQrCode(orderId, {
          expireMinutes: 30,
          businessSubjectId: requestBusinessSubjectId,
          amountCent: paymentAmountCent,
        });
        if (!ignore) {
          setPayment(result);
          if (result.status === "PAID") {
            await handlePaidOrder(result.order);
          }
        }
      } catch (error) {
        if (createPaymentRequestKeyRef.current === paymentRequestKey) {
          createPaymentRequestKeyRef.current = null;
        }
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
  }, [messageApi, open, orderId, payment, paymentAmountCent, paymentRequestKey, requestBusinessSubjectId, subjectLoaded]);

  useEffect(() => {
    if (!open || !orderId || paid) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await fetchCDealPaymentStatus(orderId);
        setPayment(result);
        if (result.status === "PAID" || result.order.paymentStatus === "PAID") {
          await handlePaidOrder(result.order);
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [open, orderId, paid]);

  async function handleSync() {
    if (!order) return;
    setSyncing(true);
    try {
      const result = await syncCDealPaymentStatus(order.id);
      setPayment(result);
      if (result.status === "PAID" || result.order.paymentStatus === "PAID") {
        messageApi.success("支付已确认");
        await handlePaidOrder(result.order);
      } else {
        messageApi.success("支付状态已同步");
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步支付状态失败");
    } finally {
      setSyncing(false);
    }
  }

  async function handleRefreshPaymentQrCode() {
    if (!order) return;
    setRefreshing(true);
    try {
      const result = await refreshCDealPaymentQrCode(order.id, {
        expireMinutes: 30,
        businessSubjectId: requestBusinessSubjectId,
        amountCent: paymentAmountCent,
      });
      setPayment(result);
      messageApi.success("支付二维码已刷新");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "刷新支付二维码失败");
    } finally {
      setRefreshing(false);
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
      await handlePaidOrder(nextPayment?.order || result.order);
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
      title={paymentTitle || "银联商务支付"}
      width={560}
      footer={null}
      onCancel={onClose}
    >
      {contextHolder}
      <Spin spinning={loading}>
        <div className="space-y-4">
          <div className="rounded-[8px] border border-slate-100 bg-white p-3">
            <Steps
              current={Math.max(paymentStepItems.length - 1, 0)}
              items={paymentStepItems}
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
                <div className="mt-1 font-semibold text-emerald-600">{formatCurrency(currentPaymentAmount)}</div>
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
              <div className="md:col-span-2">
                <div className="text-xs text-slate-500">支付主体</div>
                {payment ? (
                  <div className="mt-1 font-medium text-slate-900">{textOrDash(paymentBusinessSubjectName)}</div>
                ) : fixedBusinessSubjectId ? (
                  <div className="mt-1 font-medium text-slate-900">{textOrDash(fixedBusinessSubjectName || selectedBusinessSubjectName || order?.receiptAccountSnapshot?.accountName)}</div>
                ) : hasReceiptAccount ? (
                  <div className="mt-1 font-medium text-slate-900">{textOrDash(order?.receiptAccountSnapshot?.accountName || "按到账账户匹配")}</div>
                ) : (
                  <Select
                    showSearch
                    className="mt-1 w-full"
                    placeholder="请选择支付主体"
                    disabled={!subjectLoaded || businessSubjects.length === 0}
                    notFoundContent="暂无已配置在线支付的主体"
                    value={selectedBusinessSubjectId}
                    onChange={(value) => setSelectedBusinessSubjectId(value ? Number(value) : undefined)}
                    options={businessSubjects.map((item) => ({
                      value: item.id,
                      label: item.isDefault ? `${item.subjectName}（默认）` : item.subjectName,
                    }))}
                  />
                )}
              </div>
            </div>
          </div>
          {subjectLoaded && businessSubjects.length === 0 ? (
            <Alert type="warning" showIcon message="暂无可用支付主体，请先在主体管理中为主体配置并启用在线支付参数" />
          ) : null}

          {paid ? (
            <Alert type="success" showIcon message={Number(order?.amount ?? 0) > Number(order?.paidAmount ?? 0) ? "定金已支付，待付尾款" : "订单已支付"} />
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
              <PermissionControl permission="crm:c-deal:pay-refresh">
                <Button icon={<RefreshCw size={15} />} loading={refreshing} onClick={handleRefreshPaymentQrCode}>
                  刷新二维码
                </Button>
              </PermissionControl>
              <PermissionControl permission="crm:c-deal:pay-sync">
                <Button icon={<RefreshCw size={15} />} loading={syncing} onClick={handleSync}>
                  同步状态
                </Button>
              </PermissionControl>
              {isDev && !paid ? (
                <PermissionControl permission="crm:c-deal:pay">
                  <Button type="primary" loading={simulating} onClick={handleSimulatePayment}>
                    模拟支付
                  </Button>
                </PermissionControl>
              ) : null}
            </div>
          </div>
        </div>
      </Spin>
    </Modal>
  );
}

export default ChinaumsPaymentModal;
