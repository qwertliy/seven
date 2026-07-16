import { useEffect, useMemo, useState } from "react";
import { Empty, Input, Modal, message } from "antd";
import FundLedgerExactSearch from "@/components/finance/FundLedgerExactSearch";
import { formatCurrency } from "@/components/crm/crmShared";
import { fetchMatchableFundLedgers, type COrderItem, type FinanceFundLedgerItem } from "@/api/crm";
import { batchLinkCOrderFundLedger, linkCOrderFundLedger } from "@/api/finance";

type Props = {
  open: boolean;
  orders: COrderItem[];
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

function getOrderLedgerBase(order?: COrderItem | null) {
  if (!order) return 0;
  if (order.paymentStatus === "UNPAID") {
    const depositAmount = Number(order.depositAmount || 0);
    if (order.depositEnabled && Number(order.paidAmount || 0) <= 0 && depositAmount > 0) {
      return depositAmount;
    }
    return Math.max(0, Number(order.amount || 0));
  }
  return Math.max(0, Number(order.paidAmount || 0));
}

function orderLedgerBaseHint(order?: COrderItem | null) {
  if (!order) return "请选择订单后搜索流水";
  if (order.paymentStatus === "UNPAID" && order.depositEnabled && Number(order.paidAmount || 0) <= 0 && Number(order.depositAmount || 0) > 0) {
    return "未支付定金订单按定金金额关联流水";
  }
  if (order.paymentStatus === "UNPAID") return "未支付订单按订单金额关联流水";
  return "已支付订单按已收金额展示可关联额度";
}

function orderReceiptSubjectId(order: COrderItem) {
  if (order.receiptAccountId || order.receiptAccountSnapshot) {
    return order.receiptAccountSnapshot?.businessSubjectId;
  }
  return order.paymentBusinessSubjectId;
}

function normalizeReceiptAccountType(value?: string) {
  return value === "BANK" || !value ? "BANK_TRANSFER" : value;
}

function COrderFundLedgerApprovalModal({ open, orders, onClose, onSubmitted }: Props) {
  const [messageApi, contextHolder] = message.useMessage();
  const [submitting, setSubmitting] = useState(false);
  const [selectedLedger, setSelectedLedger] = useState<FinanceFundLedgerItem | null>(null);
  const [remark, setRemark] = useState("");
  const selectedOrders = useMemo(() => orders.filter(Boolean), [orders]);
  const firstOrder = selectedOrders[0] ?? null;
  const isAdvanceLink = firstOrder?.paymentStatus === "UNPAID";
  const receiptAccountIds = useMemo(
    () => Array.from(new Set(selectedOrders.map((item) => item.receiptAccountId).filter(Boolean))),
    [selectedOrders],
  );
  const receiptSubjectIds = useMemo(
    () => Array.from(new Set(selectedOrders.map((item) => orderReceiptSubjectId(item)).filter(Boolean))),
    [selectedOrders],
  );
  const receiptAccountTypes = useMemo(
    () =>
      Array.from(
        new Set(
          selectedOrders
            .map((item) => normalizeReceiptAccountType(item.receiptAccountSnapshot?.accountType))
            .filter(Boolean),
        ),
      ),
    [selectedOrders],
  );
  const canUseReceiptSubject =
    receiptAccountTypes.length <= 1 &&
    (receiptSubjectIds.length === 1 || (receiptSubjectIds.length === 0 && receiptAccountIds.length <= 1));
  const receiptAccountAnchorId = receiptAccountIds[0];
  const title = selectedOrders.length > 1 ? `批量关联流水（${selectedOrders.length} 单）` : "关联流水";
  const receiptAccountSummary = useMemo(() => {
    const selectedReceiptAccounts = selectedOrders.map((item) => item.receiptAccountSnapshot).filter(Boolean);
    const subjectNames = Array.from(new Set(selectedReceiptAccounts.map((item) => item?.businessSubjectName).filter(Boolean)));
    if (!selectedOrders.length) return "-";
    if (receiptAccountTypes.length > 1) return "请选择支付方式账户类型一致的订单";
    if (subjectNames.length > 1) return "请选择收款主体一致的订单";
    if (subjectNames.length === 1) {
      const accountCount = new Set(selectedReceiptAccounts.map((item) => item?.id || item?.accountNoMasked || item?.accountName).filter(Boolean)).size;
      return `${subjectNames[0]}${accountCount > 1 ? `（${accountCount} 个到账账户）` : ""}`;
    }
    return selectedReceiptAccounts.length === 1
      ? [selectedReceiptAccounts[0]?.accountName, selectedReceiptAccounts[0]?.bankName, selectedReceiptAccounts[0]?.accountNoMasked].filter(Boolean).join(" / ")
      : "请选择收款主体一致的订单";
  }, [receiptAccountTypes.length, selectedOrders]);
  const channelSummary = useMemo(() => {
    const names = Array.from(new Set(selectedOrders.map((item) => item.channelName).filter(Boolean)));
    if (!selectedOrders.length) return "-";
    return names.length === 1 ? names[0] || "-" : "多渠道订单";
  }, [selectedOrders]);
  const baseAmount = selectedOrders.length > 0
    ? selectedOrders.reduce((total, item) => total + getOrderLedgerBase(item), 0)
    : 0;
  const titleHint = selectedOrders.length === 1
    ? orderLedgerBaseHint(firstOrder)
    : isAdvanceLink
      ? "批量关联时按各订单本次应收金额合计关联流水"
      : "已支付订单按已收金额展示可关联额度";

  const loadLedgers = async (ledgerNo: string) => {
    if (!selectedOrders.length) {
      return [];
    }
    if (!receiptAccountAnchorId || !canUseReceiptSubject) {
      return [];
    }
    const response = await fetchMatchableFundLedgers({
      receiptAccountId: receiptAccountAnchorId,
      ledgerNo,
      page: 1,
      pageSize: 10,
    });
    return response.items;
  };

  useEffect(() => {
    if (!open) return;
    setSelectedLedger(null);
    setRemark("");
  }, [open]);

  const submit = async () => {
    if (!selectedOrders.length) {
      messageApi.warning("请选择订单");
      return;
    }
    if (!selectedLedger) {
      messageApi.warning("请选择收款流水");
      return;
    }
    setSubmitting(true);
    try {
      if (selectedOrders.length > 1) {
        await batchLinkCOrderFundLedger({
          orderIds: selectedOrders.map((item) => item.id),
          fundLedgerId: selectedLedger.id,
          remark: remark || undefined,
        });
      } else {
        await linkCOrderFundLedger(selectedOrders[0].id, {
          fundLedgerId: selectedLedger.id,
          remark: remark || undefined,
        });
      }
      messageApi.success("流水已关联");
      await onSubmitted?.();
      onClose();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "关联流水失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      {contextHolder}
      <Modal
        destroyOnHidden
        open={open}
        width={980}
        title={title}
        okText="确认关联"
        cancelText="关闭"
        confirmLoading={submitting}
        okButtonProps={{ disabled: !selectedOrders.length || submitting }}
        onCancel={onClose}
        onOk={() => void submit()}
      >
        <div className="space-y-4">
          {!selectedOrders.length ? (
            <Empty description="请先选择订单再进行流水关联" />
          ) : null}
          <div className="grid grid-cols-1 gap-3 rounded-[8px] border border-slate-100 bg-slate-50 p-3 text-sm md:grid-cols-4">
            <div>
              <div className="text-xs text-slate-500">订单数量</div>
              <div className="mt-1 font-medium text-slate-800">{selectedOrders.length} 单</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">收款主体 / 到账账户</div>
              <div className="mt-1 font-medium text-slate-800">{receiptAccountSummary}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">成交渠道</div>
              <div className="mt-1 font-medium text-slate-800">{channelSummary}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">本次关联金额</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(baseAmount)}</div>
            </div>
            <div className="md:col-span-4">
              <div className="text-xs text-slate-500">说明</div>
              <div className="mt-1 font-medium text-slate-800">{titleHint}</div>
            </div>
          </div>
          <FundLedgerExactSearch
            value={selectedLedger}
            onChange={setSelectedLedger}
            loadLedgers={loadLedgers}
            minUnsettledAmount={baseAmount}
            disabled={!selectedOrders.length || !receiptAccountAnchorId || !canUseReceiptSubject}
            emptyDescription={selectedOrders.length ? "请输入完整流水号后搜索可关联流水" : "请先选择订单再进行流水关联"}
          />
          <Input.TextArea rows={3} maxLength={500} showCount placeholder="备注" value={remark} onChange={(event) => setRemark(event.target.value)} />
        </div>
      </Modal>
    </>
  );
}

export default COrderFundLedgerApprovalModal;
