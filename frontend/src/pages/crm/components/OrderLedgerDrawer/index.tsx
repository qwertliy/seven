import { useEffect, useMemo, useState } from "react";
import { Drawer, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import DataTable from "@/components/DataTable";
import StatusTag from "@/components/StatusTag";
import {
  fetchCOrderLedgerRecords,
  type COrderItem,
  type COrderLedgerRecordItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel, textOrDash } from "../../cCrmShared";

type OrderLedgerDrawerProps = {
  open: boolean;
  order: COrderItem | null;
  onClose: () => void;
};

function statusLabel(record: COrderLedgerRecordItem) {
  const statusCodesByType: Record<string, string[]> = {
    FUND_LEDGER: ["FUND_CONFIRM_STATUS", "FUND_MATCH_STATUS"],
    APPRAISAL_FEE_ADVANCE: ["C_PAYMENT_STATUS", "C_PAYMENT_ORDER_STATUS"],
    SUPPLIER_EXPENSE: ["SUPPLIER_EXPENSE_PAYMENT_STATUS"],
    REBATE_APPLICATION: ["REBATE_PAYMENT_STATUS"],
    APPRAISAL_FEE_APPLICATION: ["APPRAISAL_PAYMENT_STATUS", "REBATE_PAYMENT_STATUS"],
    PAYMENT_RECORD: ["C_PAYMENT_STATUS"],
    RECEIVABLE: ["RECEIVABLE_STATUS"],
  };
  const codes = statusCodesByType[record.recordType] || ["FUND_CONFIRM_STATUS", "RECEIVABLE_STATUS"];
  for (const code of codes) {
    const label = enumLabel({}, code, record.status);
    if (label !== record.status && label !== "-") return label;
  }
  return record.status || "-";
}

function netAmount(items: COrderLedgerRecordItem[]) {
  return items.reduce((total, item) => {
    const amount = Number(item.amount || 0);
    return item.direction === "EXPENSE" ? total - amount : total + amount;
  }, 0);
}

/**
 * Show order-related finance ledger records.
 */
function OrderLedgerDrawer({ open, order, onClose }: OrderLedgerDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<COrderLedgerRecordItem[]>([]);
  const [loadedOrderId, setLoadedOrderId] = useState<number | null>(null);

  useEffect(() => {
    if (!open || !order) return;
    let active = true;
    fetchCOrderLedgerRecords(order.id)
      .then((response) => {
        if (!active) return;
        setItems(response.items);
        setLoadedOrderId(order.id);
      })
      .catch((error) => {
        if (!active) return;
        setItems([]);
        setLoadedOrderId(order.id);
        messageApi.error(error instanceof Error ? error.message : "加载订单流水失败");
      });
    return () => {
      active = false;
    };
  }, [messageApi, open, order]);

  const columns: ColumnsType<COrderLedgerRecordItem> = useMemo(
    () => [
      {
        title: "类型",
        dataIndex: "recordTypeLabel",
        width: 130,
        render: (_: unknown, record) => record.paymentPhaseLabel || record.recordTypeLabel,
      },
      { title: "单号", dataIndex: "recordNo", width: 180, render: textOrDash },
      {
        title: "方向",
        dataIndex: "direction",
        width: 90,
        render: (value?: string) => <StatusTag variant={value === "EXPENSE" ? "warning" : "success"} label={enumLabel({}, "FUND_DIRECTION", value)} />,
      },
      { title: "金额", dataIndex: "amount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "状态", dataIndex: "status", width: 120, render: (_: unknown, record) => statusLabel(record) },
      { title: "往来方", dataIndex: "counterpartyName", width: 160, render: textOrDash },
      { title: "来源单号", dataIndex: "sourceNo", width: 160, render: textOrDash },
      { title: "发生时间", dataIndex: "occurredAt", width: 180, render: dateTimeOrDash },
      { title: "备注", dataIndex: "remark", width: 220, render: textOrDash },
    ],
    [],
  );

  const financialItems = useMemo(() => {
    const hasOrderPaymentLedger = items.some(
      (item) => item.recordType === "FUND_LEDGER" && item.paymentPhase,
    );
    return items.filter((item) => {
      if (item.recordType === "PAYMENT_RECORD") return !hasOrderPaymentLedger;
      return item.recordType === "FUND_LEDGER" || item.recordType === "APPRAISAL_FEE_ADVANCE" || item.recordType === "SUPPLIER_EXPENSE" || item.recordType === "REBATE_APPLICATION" || item.recordType === "APPRAISAL_FEE_APPLICATION" || item.recordType === "RECEIVABLE";
    });
  }, [items]);
  const summaryAmount = useMemo(() => netAmount(financialItems), [financialItems]);
  const loading = Boolean(open && order && loadedOrderId !== order.id);

  return (
    <Drawer
      open={open}
      title={order ? `订单流水 - ${order.orderNo}` : "订单流水"}
      width={1040}
      onClose={onClose}
    >
      {contextHolder}
      <div className="mb-3 flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-2 text-sm">
        <span className="text-slate-500">流水净额</span>
        <span className="font-semibold text-slate-900">{formatCurrency(summaryAmount)}</span>
      </div>
      <DataTable<COrderLedgerRecordItem>
        rowKey="id"
        size="small"
        loading={loading}
        columns={columns}
        dataSource={financialItems}
        pagination={false}
        scroll={{ x: 1360 }}
      />
    </Drawer>
  );
}

export default OrderLedgerDrawer;
