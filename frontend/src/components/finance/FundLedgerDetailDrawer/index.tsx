import { useEffect, useState, type ReactNode } from "react";
import { Button, Drawer, message, type TableColumnsType } from "antd";
import {
  fetchFinanceFundLedgerAllocations,
  fetchFinanceFundLedgerDetail,
  type COrderItem,
  type FinanceFundLedgerAllocationItem,
  type FinanceFundLedgerItem,
} from "@/api/crm";
import { fetchSystemOrderChannelOptions, type SystemOrderChannelOption } from "@/api/system";
import DataTable from "@/components/DataTable";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";

type FundLedgerDetailDrawerProps = {
  open: boolean;
  ledgerId?: number;
  initialLedger?: FinanceFundLedgerItem | null;
  onClose: () => void;
};

function Info({
  label,
  value,
  action,
}: {
  label: string;
  value?: ReactNode;
  action?: ReactNode;
}) {
  const displayValue = value === null || value === undefined || value === "" ? "-" : value;
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 flex items-center gap-2 font-medium text-slate-800">
        <span>{displayValue}</span>
        {action}
      </div>
    </div>
  );
}

/**
 * Shared detail drawer for finance fund ledgers.
 */
function FundLedgerDetailDrawer({
  open,
  ledgerId,
  initialLedger,
  onClose,
}: FundLedgerDetailDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [detail, setDetail] = useState<FinanceFundLedgerItem | null>(initialLedger || null);
  const [allocations, setAllocations] = useState<FinanceFundLedgerAllocationItem[]>([]);
  const [channelOptions, setChannelOptions] = useState<SystemOrderChannelOption[]>([]);
  const [orderDetail, setOrderDetail] = useState<COrderItem | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    setDetail(initialLedger || null);
    const targetId = ledgerId || initialLedger?.id;
    if (!targetId) {
      setAllocations([]);
      return;
    }
    Promise.all([
      fetchFinanceFundLedgerDetail(targetId),
      fetchFinanceFundLedgerAllocations(targetId),
    ])
      .then(([nextDetail, nextAllocations]) => {
        setDetail(nextDetail);
        setAllocations(nextAllocations);
      })
      .catch((error) => {
        messageApi.error(error instanceof Error ? error.message : "加载资金流水详情失败");
      });
  }, [initialLedger, ledgerId, messageApi, open]);

  useEffect(() => {
    if (!open) {
      return;
    }
    fetchSystemOrderChannelOptions()
      .then(setChannelOptions)
      .catch(() => setChannelOptions([]));
  }, [open]);

  const openSourceOrder = (item: FinanceFundLedgerItem) => {
    if (!item.sourceOrderId) return;
    setOrderDetail({
      id: item.sourceOrderId,
      orderNo: item.sourceOrderNo || String(item.sourceOrderId),
    } as COrderItem);
  };

  const allocationColumns: TableColumnsType<FinanceFundLedgerAllocationItem> = [
    { title: "对象类型", dataIndex: "targetType", width: 120, render: (value?: string) => enumLabel({}, "FUND_ALLOCATION_TARGET_TYPE", value) || value || "-" },
    { title: "对象编号", dataIndex: "targetNo", width: 160 },
    { title: "分配金额", dataIndex: "allocatedAmount", width: 120, render: (value?: number) => formatCurrency(value) },
    { title: "来源", dataIndex: "allocationSourceType", width: 160, render: (value?: string) => enumLabel({}, "FUND_ALLOCATION_SOURCE_TYPE", value) || value || "-" },
    { title: "分配时间", dataIndex: "allocatedAt", width: 170, render: dateTimeOrDash },
  ];

  return (
    <>
      {contextHolder}
      <Drawer open={open} width={640} title="资金流水详情" onClose={onClose}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="流水号" value={detail.ledgerNo} />
              <Info label="交易时间" value={dateTimeOrDash(detail.occurredAt)} />
              <Info label="收支方向" value={detail.directionLabel || enumLabel({}, "FUND_DIRECTION", detail.direction)} />
              <Info label="业务类型" value={detail.bizTypeLabel || enumLabel({}, "FUND_BIZ_TYPE", detail.bizType)} />
              <Info label="金额" value={formatCurrency(detail.amount)} />
              <Info label="交易对方" value={detail.counterpartyName} />
              <Info label="来源单号" value={detail.sourceNo} />
              <Info
                label="原订单号"
                value={detail.sourceOrderNo}
                action={
                  detail.sourceOrderId ? (
                    <Button type="link" size="small" className="h-auto px-0" onClick={() => openSourceOrder(detail)}>
                      查看详情
                    </Button>
                  ) : null
                }
              />
              <Info label="来源业务" value={enumLabel({}, "FUND_SOURCE_TABLE", detail.sourceTable)} />
              <Info label="匹配状态" value={detail.matchStatusLabel || enumLabel({}, "FUND_MATCH_STATUS", detail.matchStatus)} />
              <Info label="确认状态" value={detail.confirmStatusLabel || enumLabel({}, "FUND_CONFIRM_STATUS", detail.confirmStatus)} />
              <Info label="已核销" value={formatCurrency(detail.settledAmount)} />
              <Info label="未核销" value={formatCurrency(detail.unsettledAmount)} />
              <Info label="支付方式" value={enumLabel({}, "PAY_METHOD", detail.payMethod)} />
              <Info label="支付渠道" value={enumLabel({}, "PAY_CHANNEL", detail.payChannel)} />
              <Info label="账户名称" value={detail.accountName} />
              <Info label="脱敏账号" value={detail.accountNoMasked} />
              <Info label="关联渠道" value={channelOptions.find((item) => item.value === detail.channelId)?.label} />
              <Info label="交易流水号" value={detail.transactionNo} />
              <Info label="负责人" value={<UserProfilePopover userId={detail.ownerId} name={detail.ownerName} compact />} />
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">分配明细</div>
              {allocations.length ? (
                <DataTable<FinanceFundLedgerAllocationItem>
                  rowKey="id"
                  size="small"
                  className="prototype-ant-table"
                  columns={allocationColumns}
                  dataSource={allocations}
                  pagination={false}
                  scroll={{ x: 740 }}
                />
              ) : (
                <div className="rounded border border-slate-100 bg-slate-50 p-3 text-xs text-slate-500">暂无分配明细</div>
              )}
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">原始数据</div>
              <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                {JSON.stringify(detail.rawPayload ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}
      </Drawer>
      <COrderDetailDrawer
        open={Boolean(orderDetail)}
        order={orderDetail}
        onClose={() => setOrderDetail(null)}
      />
    </>
  );
}

export default FundLedgerDetailDrawer;
