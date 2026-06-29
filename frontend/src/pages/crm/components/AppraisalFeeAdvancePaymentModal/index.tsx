import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Input, Modal, QRCode, Spin, message } from "antd";
import { Copy, RefreshCw } from "lucide-react";
import {
  createAppraisalFeeAdvancePaymentQrCode,
  fetchAppraisalFeeAdvancePaymentStatus,
  simulateAppraisalFeeAdvancePayment,
  syncAppraisalFeeAdvancePaymentStatus,
  type AppraisalFeeAdvancePaymentItem,
  type AppraisalFeeAdvancePaymentOrderStatus,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatCurrency } from "@/components/crm/crmShared";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import { enumLabel, textOrDash } from "../../cCrmShared";

type AppraisalFeeAdvancePaymentModalProps = {
  item: AppraisalFeeAdvancePaymentItem | null;
  open: boolean;
  onClose: () => void;
  onPaid?: (item: AppraisalFeeAdvancePaymentItem) => Promise<void> | void;
};

function paymentStatusVariant(status?: string) {
  if (status === "PAID") return "success";
  if (status === "CLOSED" || status === "EXPIRED") return "danger";
  return "info";
}

/**
 * Render the dedicated payment modal for appraisal fee advance documents.
 */
function AppraisalFeeAdvancePaymentModal({
  item,
  open,
  onClose,
  onPaid,
}: AppraisalFeeAdvancePaymentModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [payment, setPayment] = useState<AppraisalFeeAdvancePaymentOrderStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const paymentUrl = payment?.billQRCode || "";
  const paid = payment?.status === "PAID" || payment?.advancePayment?.paymentStatus === "PAID" || item?.paymentStatus === "PAID";
  const isDev = import.meta.env.DEV;
  const expireText = useMemo(() => (payment?.expireAt ? formatDateTime(payment.expireAt) : "-"), [payment?.expireAt]);

  useEffect(() => {
    if (!open || !item) {
      setPayment(null);
      setLoading(false);
      setSyncing(false);
      return;
    }
    let ignore = false;
    async function createPayment() {
      setLoading(true);
      try {
        const result = await createAppraisalFeeAdvancePaymentQrCode(item.id, { expireMinutes: 30 });
        if (!ignore) {
          setPayment(result);
          if (result.status === "PAID") {
            await onPaid?.(result.advancePayment);
          }
        }
      } catch (error) {
        if (!ignore) {
          messageApi.error(error instanceof Error ? error.message : "生成支付码失败");
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    void createPayment();
    return () => {
      ignore = true;
    };
  }, [open, item?.id]);

  useEffect(() => {
    if (!open || !item || paid) return;
    const timer = window.setInterval(async () => {
      try {
        const result = await fetchAppraisalFeeAdvancePaymentStatus(item.id);
        setPayment(result);
        if (result.status === "PAID" || result.advancePayment.paymentStatus === "PAID") {
          await onPaid?.(result.advancePayment);
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [open, item?.id, paid]);

  async function handleSync() {
    if (!item) return;
    setSyncing(true);
    try {
      const result = await syncAppraisalFeeAdvancePaymentStatus(item.id);
      setPayment(result);
      if (result.status === "PAID" || result.advancePayment.paymentStatus === "PAID") {
        messageApi.success("支付已确认");
        await onPaid?.(result.advancePayment);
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
    if (!item) return;
    setSimulating(true);
    try {
      await simulateAppraisalFeeAdvancePayment(item.id);
      const nextPayment = await fetchAppraisalFeeAdvancePaymentStatus(item.id);
      setPayment(nextPayment);
      messageApi.success("模拟支付已完成");
      await onPaid?.(nextPayment.advancePayment);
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
    <Modal destroyOnHidden open={open} title="代缴鉴定费支付" width={560} footer={null} onCancel={onClose}>
      {contextHolder}
      <Spin spinning={loading}>
        <div className="space-y-4">
          <div className="rounded-[8px] border border-slate-100 bg-slate-50 p-3">
            <div className="grid grid-cols-1 gap-3 text-sm md:grid-cols-2">
              <div>
                <div className="text-xs text-slate-500">代缴单号</div>
                <div className="mt-1 font-medium text-slate-900">{textOrDash(item?.advanceNo)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">代缴金额</div>
                <div className="mt-1 font-semibold text-emerald-600">{formatCurrency(item?.amount)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">学员</div>
                <div className="mt-1 text-slate-900">{textOrDash(item?.studentName)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付状态</div>
                <div className="mt-1">
                  <StatusTag
                    variant={paymentStatusVariant(payment?.status || item?.paymentStatus)}
                    label={enumLabel({}, "C_PAYMENT_ORDER_STATUS", payment?.status || item?.paymentStatus)}
                  />
                </div>
              </div>
            </div>
          </div>

          {paid ? (
            <Alert type="success" showIcon message="代缴鉴定费已支付" />
          ) : (
            <div className="flex flex-col items-center gap-4">
              <div className="rounded-[8px] border border-slate-100 bg-white p-4">
                <QRCode value={paymentUrl || " "} size={220} status={paymentUrl ? "active" : "loading"} />
              </div>
              <div className="w-full text-center text-sm text-slate-600">请让学员扫码完成代缴鉴定费支付</div>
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
              <PermissionControl permission="education:lifecycle:fire-operator:appraisal-fee:advance-payment">
                <Button icon={<RefreshCw size={15} />} loading={syncing} onClick={handleSync}>
                  同步状态
                </Button>
              </PermissionControl>
              {isDev && !paid ? (
                <PermissionControl permission="education:lifecycle:fire-operator:appraisal-fee:advance-payment">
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

export default AppraisalFeeAdvancePaymentModal;
