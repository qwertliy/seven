import { useEffect, useMemo, useState } from "react";
import { Button, Empty, Input, Modal, message } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash } from "@/pages/crm/cCrmShared";
import { fetchMatchableFundLedgers, type COrderItem, type FinanceFundLedgerItem } from "@/api/crm";
import { batchSubmitCOrderFundLedgerApprovalRequest, submitCOrderFundLedgerApprovalRequest } from "@/api/finance";

type Props = {
  open: boolean;
  orders: COrderItem[];
  onClose: () => void;
  onSubmitted?: () => void | Promise<void>;
};

function getOrderLedgerBase(order?: COrderItem | null) {
  if (!order) return 0;
  return order.paymentStatus === "UNPAID"
    ? Math.max(0, Number(order.amount || 0) - Number(order.issuedInvoiceAmount || 0) - Number(order.approvingInvoiceAmount || 0))
    : Math.max(0, Number(order.paidAmount || 0));
}

function COrderFundLedgerApprovalModal({ open, orders, onClose, onSubmitted }: Props) {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [ledgerOptions, setLedgerOptions] = useState<FinanceFundLedgerItem[]>([]);
  const [selectedLedgerId, setSelectedLedgerId] = useState<number>();
  const [remark, setRemark] = useState("");
  const selectedOrders = useMemo(() => orders.filter(Boolean), [orders]);
  const firstOrder = selectedOrders[0] ?? null;
  const isAdvanceLink = firstOrder?.paymentStatus === "UNPAID";
  const receiptAccountIds = useMemo(
    () => Array.from(new Set(selectedOrders.map((item) => item.receiptAccountId).filter(Boolean))),
    [selectedOrders],
  );
  const channelIds = useMemo(
    () => Array.from(new Set(selectedOrders.map((item) => item.channelId).filter(Boolean))),
    [selectedOrders],
  );
  const title = selectedOrders.length > 1 ? `批量关联流水（${selectedOrders.length} 单）` : "关联流水";
  const receiptAccountSummary = useMemo(() => {
    const selectedReceiptAccounts = selectedOrders.map((item) => item.receiptAccountSnapshot).filter(Boolean);
    return selectedReceiptAccounts.length === 1
      ? [selectedReceiptAccounts[0]?.accountName, selectedReceiptAccounts[0]?.bankName, selectedReceiptAccounts[0]?.accountNoMasked].filter(Boolean).join(" / ")
      : "请选择到账账户一致的订单";
  }, [selectedOrders]);
  const channelSummary = useMemo(() => {
    const names = Array.from(new Set(selectedOrders.map((item) => item.channelName).filter(Boolean)));
    if (!selectedOrders.length) return "-";
    return names.length === 1 ? names[0] || "-" : "请选择渠道一致的订单";
  }, [selectedOrders]);
  const baseAmount = selectedOrders.length > 0
    ? selectedOrders.reduce((total, item) => total + getOrderLedgerBase(item), 0)
    : 0;
  const titleHint = isAdvanceLink ? "未支付订单默认按订单金额展示可关联额度" : "已支付订单按已收金额展示可关联额度";

  const loadLedgers = async (nextKeyword = keyword) => {
    if (!selectedOrders.length) {
      setLedgerOptions([]);
      return;
    }
    if (!receiptAccountIds.length || !channelIds.length) {
      setLedgerOptions([]);
      return;
    }
    setLoading(true);
    try {
      const response = await fetchMatchableFundLedgers({
        receiptAccountId: receiptAccountIds.length === 1 ? receiptAccountIds[0] : undefined,
        channelId: channelIds.length === 1 ? channelIds[0] : undefined,
        keyword: nextKeyword || undefined,
        page: 1,
        pageSize: 10,
      });
      setLedgerOptions(response.items);
      setSelectedLedgerId((current) => current ?? response.items[0]?.id);
    } catch (error) {
      setLedgerOptions([]);
      messageApi.error(error instanceof Error ? error.message : "加载可关联流水失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setKeyword("");
    setSelectedLedgerId(undefined);
    setRemark("");
  }, [open]);

  useEffect(() => {
    if (!open || !selectedOrders.length) return;
    setSelectedLedgerId(undefined);
    void loadLedgers("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, selectedOrders.length, receiptAccountIds.length, channelIds.length, isAdvanceLink]);

  const submit = async () => {
    if (!selectedOrders.length) {
      messageApi.warning("请选择订单");
      return;
    }
    if (!selectedLedgerId) {
      messageApi.warning("请选择收款流水");
      return;
    }
    setSubmitting(true);
    try {
      if (selectedOrders.length > 1) {
        await batchSubmitCOrderFundLedgerApprovalRequest({
          orderIds: selectedOrders.map((item) => item.id),
          fundLedgerId: selectedLedgerId,
          remark: remark || undefined,
        });
      } else {
        await submitCOrderFundLedgerApprovalRequest(selectedOrders[0].id, {
          fundLedgerId: selectedLedgerId,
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
              <div className="text-xs text-slate-500">到账账户</div>
              <div className="mt-1 font-medium text-slate-800">{receiptAccountSummary}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">成交渠道</div>
              <div className="mt-1 font-medium text-slate-800">{channelSummary}</div>
            </div>
            <div>
              <div className="text-xs text-slate-500">{isAdvanceLink ? "可开票金额" : "可关联金额"}</div>
              <div className="mt-1 font-medium text-slate-800">{formatCurrency(baseAmount)}</div>
            </div>
            <div className="md:col-span-4">
              <div className="text-xs text-slate-500">说明</div>
              <div className="mt-1 font-medium text-slate-800">{titleHint}</div>
            </div>
          </div>
          <div className="flex gap-2">
            <Input
              allowClear
              placeholder="搜索流水号 / 对方户名 / 交易号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onPressEnter={() => void loadLedgers(keyword)}
            />
            <Button onClick={() => void loadLedgers(keyword)}>搜索</Button>
          </div>
          <Select
            showSearch
            disabled={!selectedOrders.length || loading}
            loading={loading}
            placeholder="请选择收款流水"
            value={selectedLedgerId}
            onChange={(value) => setSelectedLedgerId(Number(value))}
            options={ledgerOptions.map((item) => ({
              value: item.id,
              label: `${item.ledgerNo} / ${item.counterpartyName || "未知对方"} / 剩余 ${formatCurrency(item.unsettledAmount)}`,
            }))}
          />
          <DataTable<FinanceFundLedgerItem>
            rowKey="id"
            size="small"
            columns={[
              { title: "流水号", dataIndex: "ledgerNo", width: 160 },
              { title: "对方户名", dataIndex: "counterpartyName", width: 140, render: (value?: string) => value || "-" },
              { title: "流水金额", dataIndex: "amount", width: 110, render: (value?: number) => formatCurrency(value) },
              { title: "未匹配金额", dataIndex: "unsettledAmount", width: 120, render: (value?: number) => formatCurrency(value) },
              { title: "发生时间", dataIndex: "occurredAt", width: 170, render: dateTimeOrDash },
            ]}
            dataSource={ledgerOptions}
            loading={loading}
            pagination={false}
            scroll={{ x: 850 }}
            locale={{ emptyText: <Empty description={selectedOrders.length ? "请选择一致的到账账户和成交渠道后再搜索流水" : "请先选择订单再进行流水关联"} /> }}
            rowSelection={{
              type: "radio",
              selectedRowKeys: selectedLedgerId ? [selectedLedgerId] : [],
              onChange: (_, rows) => setSelectedLedgerId(rows[0]?.id),
            }}
          />
          <Input.TextArea rows={3} maxLength={500} showCount placeholder="备注" value={remark} onChange={(event) => setRemark(event.target.value)} />
        </div>
      </Modal>
    </>
  );
}

export default COrderFundLedgerApprovalModal;
