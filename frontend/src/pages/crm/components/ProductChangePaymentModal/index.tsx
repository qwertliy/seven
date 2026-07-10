import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Input, Modal, QRCode, Select, Spin, message } from "antd";
import { Copy, RefreshCw } from "lucide-react";
import {
  confirmProductChangeBankTransferPayment,
  createProductChangePaymentQrCode,
  fetchMatchableFundLedgers,
  simulateProductChangePayment,
  syncProductChangePaymentStatus,
  type COrderProductChangeApplication,
  type FinanceFundLedgerItem,
  type ProductChangePaymentOrderStatus,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatCurrency } from "@/components/crm/crmShared";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import { enumLabel, textOrDash } from "../../cCrmShared";

type ProductChangePaymentModalProps = {
  item: COrderProductChangeApplication | null;
  open: boolean;
  onClose: () => void;
  onPaid?: (item: COrderProductChangeApplication) => Promise<void> | void;
};

function paymentStatusVariant(status?: string) {
  if (status === "PAID") return "success";
  if (status === "CLOSED" || status === "EXPIRED") return "danger";
  return "info";
}

function snapshotText(snapshot: Record<string, unknown> | undefined, key: string) {
  const value = snapshot?.[key];
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function receiptAccountLabel(snapshot: Record<string, unknown> | undefined) {
  const accountName = snapshotText(snapshot, "accountName");
  const accountNoMasked = snapshotText(snapshot, "accountNoMasked");
  const bankName = snapshotText(snapshot, "bankName");
  if (!accountName && !accountNoMasked && !bankName) return undefined;
  return [accountName, bankName, accountNoMasked].filter(Boolean).join(" / ");
}

/**
 * Render the product-change extra payment QR code and payment sync controls.
 */
function ProductChangePaymentModal({
  item,
  open,
  onClose,
  onPaid,
}: ProductChangePaymentModalProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [payment, setPayment] = useState<ProductChangePaymentOrderStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [fundLedgerOptions, setFundLedgerOptions] = useState<FinanceFundLedgerItem[]>([]);
  const [selectedFundLedgerId, setSelectedFundLedgerId] = useState<number>();

  const paymentUrl = payment?.billQRCode || "";
  const latestApplication = payment?.productChangeApplication || item;
  const applied = latestApplication?.changeStatus === "APPLIED";
  const paid = payment?.status === "PAID" || applied;
  const isBankTransfer = item?.dealPayMethod === "BANK_TRANSFER";
  const receiptAccountText = receiptAccountLabel(item?.receiptAccountSnapshot);
  const isDev = import.meta.env.DEV;
  const expireText = useMemo(() => (payment?.expireAt ? formatDateTime(payment.expireAt) : "-"), [payment?.expireAt]);

  useEffect(() => {
    if (!open || !item) {
      setPayment(null);
      setLoading(false);
      setSyncing(false);
      setFundLedgerOptions([]);
      setSelectedFundLedgerId(undefined);
      return;
    }
    let ignore = false;

    async function createPayment() {
      setLoading(true);
      try {
        if (item.dealPayMethod === "BANK_TRANSFER") {
          if (item.receiptAccountId) {
            const response = await fetchMatchableFundLedgers({ receiptAccountId: item.receiptAccountId, page: 1, pageSize: 10 });
            if (!ignore) setFundLedgerOptions(response.items);
          }
          return;
        }
        const result = await createProductChangePaymentQrCode(item.id, { expireMinutes: 30 });
        if (!ignore) {
          setPayment(result);
          if (result.status === "PAID" || result.productChangeApplication.changeStatus === "APPLIED") {
            await onPaid?.(result.productChangeApplication);
          }
        }
      } catch (error) {
        if (!ignore) {
          messageApi.error(error instanceof Error ? error.message : "生成补款支付码失败");
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }

    void createPayment();
    return () => {
      ignore = true;
    };
  }, [open, item?.dealPayMethod, item?.id, item?.receiptAccountId]);

  async function handleConfirmBankTransfer() {
    if (!item || !selectedFundLedgerId) {
      messageApi.warning("请选择收款流水");
      return;
    }
    setSyncing(true);
    try {
      const result = await confirmProductChangeBankTransferPayment(item.id, { fundLedgerId: selectedFundLedgerId });
      messageApi.success(result.changeStatus === "APPLIED" ? "补款已确认，产品变更已生效" : "补款已确认，已进入后续审批");
      await onPaid?.(result);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "确认补款失败");
    } finally {
      setSyncing(false);
    }
  }

  async function handleSync() {
    if (!item) return;
    setSyncing(true);
    try {
      const result = await syncProductChangePaymentStatus(item.id);
      setPayment(result);
      if (result.status === "PAID" || result.productChangeApplication.changeStatus === "APPLIED") {
        messageApi.success(
          result.productChangeApplication.changeStatus === "APPLIED"
            ? "补款已确认，产品变更已生效"
            : "补款已确认，已发起审批，审批通过后自动生效",
        );
        await onPaid?.(result.productChangeApplication);
      } else {
        messageApi.success("补款状态已同步");
      }
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "同步补款状态失败");
    } finally {
      setSyncing(false);
    }
  }

  async function copyPaymentUrl() {
    if (!paymentUrl) return;
    await navigator.clipboard.writeText(paymentUrl);
    messageApi.success("支付链接已复制");
  }

  async function handleSimulatePayment() {
    if (!item) return;
    setSimulating(true);
    try {
      const result = await simulateProductChangePayment(item.id);
      setPayment(result);
      messageApi.success(
        result.productChangeApplication.changeStatus === "APPLIED"
          ? "模拟补款已完成，产品变更已生效"
          : "模拟补款已完成，已发起审批，审批通过后自动生效",
      );
      await onPaid?.(result.productChangeApplication);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "模拟补款失败");
    } finally {
      setSimulating(false);
    }
  }

  return (
    <Modal destroyOnHidden open={open} title="产品变更补款" width={560} footer={null} onCancel={onClose}>
      {contextHolder}
      <Spin spinning={loading}>
        <div className="space-y-4">
          <div className="rounded-[8px] border border-slate-100 bg-slate-50 p-3">
            <div className="grid grid-cols-1 gap-3 text-sm md:grid-cols-2">
              <div>
                <div className="text-xs text-slate-500">申请单号</div>
                <div className="mt-1 font-medium text-slate-900">{textOrDash(item?.applicationNo)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">补款金额</div>
                <div className="mt-1 font-semibold text-emerald-600">{formatCurrency(item?.extraPaymentAmount)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">目标产品</div>
                <div className="mt-1 text-slate-900">{textOrDash(item?.targetProductName)}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付状态</div>
                <div className="mt-1">
                  <StatusTag
                    variant={paymentStatusVariant(payment?.status)}
                    label={isBankTransfer && !paid ? "待确认流水" : enumLabel({}, "C_PAYMENT_ORDER_STATUS", payment?.status)}
                  />
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500">支付方式</div>
                <div className="mt-1 text-slate-900">{textOrDash(enumLabel({}, "DEAL_PAY_METHOD", item?.dealPayMethod))}</div>
              </div>
              <div>
                <div className="text-xs text-slate-500">到账账户</div>
                <div className="mt-1 text-slate-900">{textOrDash(receiptAccountText || item?.paymentBusinessSubjectName)}</div>
              </div>
            </div>
          </div>

          {paid ? (
            <Alert
              type="success"
              showIcon
              message={applied ? "产品变更补款已完成并生效" : "产品变更补款已完成，已发起审批，审批通过后自动生效"}
            />
          ) : isBankTransfer ? (
            <div className="space-y-3">
              <Alert
                type="info"
                showIcon
                message="当前产品变更选择对公转账补款，请选择到账流水确认补款。"
              />
              <SelectFundLedger
                items={fundLedgerOptions}
                value={selectedFundLedgerId}
                onChange={setSelectedFundLedgerId}
              />
              <div className="flex justify-end">
                <PermissionControl permission="crm:c-order:product-change:pay">
                  <Button type="primary" loading={syncing} onClick={handleConfirmBankTransfer}>
                    确认补款
                  </Button>
                </PermissionControl>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-4">
              <div className="rounded-[8px] border border-slate-100 bg-white p-4">
                <QRCode value={paymentUrl || " "} size={220} status={paymentUrl ? "active" : "loading"} />
              </div>
              <div className="w-full text-center text-sm text-slate-600">请让学员扫码完成产品变更补款</div>
            </div>
          )}

          {!isBankTransfer ? (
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
                <PermissionControl permission="crm:c-order:product-change:pay">
                  <Button icon={<RefreshCw size={15} />} loading={syncing} onClick={handleSync}>
                    同步状态
                  </Button>
                </PermissionControl>
                {isDev && !paid ? (
                  <PermissionControl permission="crm:c-order:product-change:pay">
                    <Button type="primary" loading={simulating} onClick={handleSimulatePayment}>
                      模拟支付
                    </Button>
                  </PermissionControl>
                ) : null}
              </div>
            </div>
          ) : null}
        </div>
      </Spin>
    </Modal>
  );
}

function SelectFundLedger({
  items,
  value,
  onChange,
}: {
  items: FinanceFundLedgerItem[];
  value?: number;
  onChange: (value?: number) => void;
}) {
  return (
    <div>
      <div className="mb-1 text-xs text-slate-500">收款流水</div>
      <Select
        allowClear
        showSearch
        className="w-full"
        placeholder="请选择收款流水"
        value={value}
        optionFilterProp="label"
        onChange={(nextValue) => onChange(nextValue)}
        options={items.map((item) => ({
          value: item.id,
          label: `${item.ledgerNo} / 剩余${formatCurrency(item.unsettledAmount)} / ${item.counterpartyName || "-"}`,
        }))}
      />
    </div>
  );
}

export default ProductChangePaymentModal;
