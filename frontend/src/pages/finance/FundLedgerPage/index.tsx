import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Button, DatePicker, Drawer, Form, Input, InputNumber, Modal, message, type TableColumnsType } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import DataTable from "@/components/DataTable";
import MetricCard from "@/components/crm/MetricCard";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatCurrency } from "@/components/crm/crmShared";
import { enumLabel, fixedEnumLabels } from "@/pages/crm/cCrmShared";
import { formatDateTime } from "@/utils/date";
import { submitOnEnter } from "@/utils/form";
import {
  createIncomeFundLedger,
  fetchFinanceFundLedgerAllocations,
  fetchFinanceFundLedgerDetail,
  fetchFinanceFundLedgers,
  fetchReceiptAccountOptions,
  type COrderItem,
  type FinanceFundLedgerAllocationItem,
  type FinanceFundLedgerIncomePayload,
  type FinanceFundLedgerItem,
  type FinanceFundLedgerStats,
  type ReceiptAccountItem,
} from "@/api/crm";
import { fetchSystemOrderChannelOptions, type SystemOrderChannelOption } from "@/api/system";
import COrderDetailDrawer from "@/pages/crm/components/COrderDetailDrawer";
import "@/styles/common.css";

const fundBizTypeOptions = Object.entries(fixedEnumLabels.FUND_BIZ_TYPE).map(
  ([value, label]) => ({ label, value }),
);
const emptyStats: FinanceFundLedgerStats = {
  totalAmount: 0,
  totalIncome: 0,
  totalExpense: 0,
  confirmedIncome: 0,
};
type DateRangeValue = [Dayjs | null, Dayjs | null] | null;

const OCCURRED_RANGE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;
type OccurredRangeShortcutKey = (typeof OCCURRED_RANGE_OPTIONS)[number]["key"];
type OccurredRangeKey = "all" | OccurredRangeShortcutKey | undefined;

function occurredRangeFor(key: OccurredRangeShortcutKey): DateRangeValue {
  const now = dayjs();
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = now.startOf("day").subtract((now.day() + 6) % 7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") {
    const quarterStartMonth = Math.floor(now.month() / 3) * 3;
    const start = now.month(quarterStartMonth).startOf("month");
    return [start, start.add(2, "month").endOf("month")];
  }
  return [now.startOf("year"), now.endOf("year")];
}

function FundLedgerPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceFundLedgerItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [direction, setDirection] = useState<string>();
  const [bizType, setBizType] = useState<string>();
  const [matchStatus, setMatchStatus] = useState<string>();
  const [occurredAtRangeKey, setOccurredAtRangeKey] = useState<OccurredRangeKey>("all");
  const [occurredAtRange, setOccurredAtRange] = useState<DateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<FinanceFundLedgerStats>(emptyStats);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceFundLedgerItem | null>(null);
  const [orderDetail, setOrderDetail] = useState<COrderItem | null>(null);
  const [allocations, setAllocations] = useState<FinanceFundLedgerAllocationItem[]>([]);
  const [receiptAccounts, setReceiptAccounts] = useState<ReceiptAccountItem[]>([]);
  const [channelOptions, setChannelOptions] = useState<SystemOrderChannelOption[]>([]);
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm<FinanceFundLedgerIncomePayload & { occurredAtValue?: unknown }>();

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceFundLedgers({
        keyword: keyword || undefined,
        direction,
        bizType,
        matchStatus,
        occurredAtStart: occurredAtRange?.[0]?.startOf("day").toISOString(),
        occurredAtEnd: occurredAtRange?.[1]?.endOf("day").toISOString(),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
      setStats(response.stats || emptyStats);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载资金流水失败");
    } finally {
      setLoading(false);
    }
  };

  const openDetail = async (record: FinanceFundLedgerItem) => {
    setDetail(record);
    try {
      const [nextDetail, nextAllocations] = await Promise.all([
        fetchFinanceFundLedgerDetail(record.id),
        fetchFinanceFundLedgerAllocations(record.id),
      ]);
      setDetail(nextDetail);
      setAllocations(nextAllocations);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载资金流水详情失败");
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  useEffect(() => {
    fetchReceiptAccountOptions().then(setReceiptAccounts).catch(() => setReceiptAccounts([]));
    fetchSystemOrderChannelOptions().then(setChannelOptions).catch(() => setChannelOptions([]));
  }, []);

  const columns: TableColumnsType<FinanceFundLedgerItem> = useMemo(
    () => [
      { title: "流水号", dataIndex: "ledgerNo", fixed: "left", width: 180 },
      { title: "交易时间", dataIndex: "occurredAt", width: 180, render: formatDateTime },
      {
        title: "收支方向",
        dataIndex: "direction",
        width: 110,
        render: (value?: string) => (
          <StatusTag variant={value === "EXPENSE" ? "danger" : "success"} label={enumLabel({}, "FUND_DIRECTION", value)} />
        ),
      },
      {
        title: "业务类型",
        dataIndex: "bizType",
        width: 150,
        render: (_: unknown, record) => record.bizTypeLabel || enumLabel({}, "FUND_BIZ_TYPE", record.bizType),
      },
      { title: "交易对方", dataIndex: "counterpartyName", width: 180 },
      { title: "来源单号", dataIndex: "sourceNo", width: 170 },
      { title: "金额", dataIndex: "amount", width: 120, render: (value?: number) => <span className="font-semibold">{formatCurrency(value)}</span> },
      { title: "已核销", dataIndex: "settledAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "未核销", dataIndex: "unsettledAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      {
        title: "支付方式",
        dataIndex: "payMethod",
        width: 160,
        render: (value?: string) => <span className="whitespace-nowrap">{enumLabel({}, "PAY_METHOD", value)}</span>,
      },
      { title: "账户", dataIndex: "accountName", width: 160 },
      {
        title: "匹配状态",
        dataIndex: "matchStatus",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "MATCHED" ? "success" : value === "ABNORMAL" ? "danger" : "warning"} label={enumLabel({}, "FUND_MATCH_STATUS", value)} />,
      },
      {
        title: "确认状态",
        dataIndex: "confirmStatus",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "CONFIRMED" ? "success" : value === "VOIDED" ? "danger" : "warning"} label={enumLabel({}, "FUND_CONFIRM_STATUS", value)} />,
      },
      {
        title: "负责人",
        dataIndex: "ownerName",
        width: 130,
        render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact />,
      },
      { title: "交易流水号", dataIndex: "transactionNo", width: 180 },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_, record) => <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>,
      },
    ],
    [],
  );

  const search = () => {
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const resetSearch = () => {
    setKeyword("");
    setDirection(undefined);
    setBizType(undefined);
    setMatchStatus(undefined);
    setOccurredAtRangeKey("all");
    setOccurredAtRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const applyOccurredRangeAll = () => {
    setOccurredAtRangeKey("all");
    setOccurredAtRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const applyOccurredRangeShortcut = (key: OccurredRangeShortcutKey) => {
    setOccurredAtRangeKey(key);
    setOccurredAtRange(occurredRangeFor(key));
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const submitCreate = async () => {
    const values = await form.validateFields();
    setCreating(true);
    try {
      const occurredAtValue = values.occurredAtValue as { toISOString?: () => string } | undefined;
      await createIncomeFundLedger({
        receiptAccountId: values.receiptAccountId,
        channelId: values.channelId,
        amount: values.amount,
        occurredAt: occurredAtValue?.toISOString?.() || values.occurredAt,
        counterpartyName: values.counterpartyName,
        transactionNo: values.transactionNo,
        sourceNo: values.sourceNo,
        remark: values.remark,
      });
      messageApi.success("收款流水已添加");
      setCreateOpen(false);
      form.resetFields();
      search();
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "添加收款流水失败");
    } finally {
      setCreating(false);
    }
  };

  const openSourceOrder = (item: FinanceFundLedgerItem) => {
    if (!item.sourceOrderId) return;
    setOrderDetail({
      id: item.sourceOrderId,
      orderNo: item.sourceOrderNo || String(item.sourceOrderId),
    } as COrderItem);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="资金流水"
        actions={
          <PermissionControl permission="finance:fund-ledger:create-income">
            <Button type="primary" onClick={() => setCreateOpen(true)}>添加收款流水</Button>
          </PermissionControl>
        }
      />
      <div className="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={formatCurrency(stats.totalAmount)} label="流水总额" />
        <MetricCard value={formatCurrency(stats.totalIncome)} label="总收入" accent="text-emerald-700" />
        <MetricCard value={formatCurrency(stats.totalExpense)} label="总支出" accent="text-rose-700" />
        <MetricCard value={formatCurrency(stats.confirmedIncome)} label="确认收入" accent="text-sky-700" />
      </div>
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="流水号 / 来源单号 / 交易对方" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">收支方向</label>
            <Select allowClear searchMode="off" placeholder="全部方向" value={direction} onChange={setDirection} options={[{ label: "收入", value: "INCOME" }, { label: "支出", value: "EXPENSE" }]} />
          </div>
          <div>
            <label className="prototype-filter-label">业务类型</label>
            <Select allowClear searchMode="off" placeholder="全部业务类型" value={bizType} onChange={setBizType} options={fundBizTypeOptions} />
          </div>
          <div>
            <label className="prototype-filter-label">匹配状态</label>
            <Select allowClear searchMode="off" placeholder="全部状态" value={matchStatus} onChange={setMatchStatus} options={[{ label: "未匹配", value: "UNMATCHED" }, { label: "部分匹配", value: "PARTIAL_MATCHED" }, { label: "已匹配", value: "MATCHED" }, { label: "异常", value: "ABNORMAL" }]} />
          </div>
        </div>
      </div>
      <div className="crm-created-shortcut-bar">
        <div className="flex flex-wrap gap-2">
          <Button size="small" type={occurredAtRangeKey === "all" ? "primary" : "default"} onClick={applyOccurredRangeAll}>
            全部
          </Button>
          {OCCURRED_RANGE_OPTIONS.map((option) => (
            <Button
              key={option.key}
              size="small"
              type={occurredAtRangeKey === option.key ? "primary" : "default"}
              onClick={() => applyOccurredRangeShortcut(option.key)}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <DatePicker.RangePicker
          className="crm-created-range-picker"
          value={occurredAtRange}
          onChange={(value) => {
            setOccurredAtRangeKey(value ? undefined : "all");
            setOccurredAtRange(value as DateRangeValue);
          }}
          placeholder={["交易开始", "交易结束"]}
        />
        <div className="crm-created-shortcut-actions">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceFundLedgerItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1800 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={640} title="资金流水详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="流水号" value={detail.ledgerNo} />
              <Info label="交易时间" value={formatDateTime(detail.occurredAt)} />
              <Info label="收支方向" value={enumLabel({}, "FUND_DIRECTION", detail.direction)} />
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
              <Info label="来源表" value={enumLabel({}, "FUND_SOURCE_TABLE", detail.sourceTable)} />
              <Info label="匹配状态" value={enumLabel({}, "FUND_MATCH_STATUS", detail.matchStatus)} />
              <Info label="确认状态" value={enumLabel({}, "FUND_CONFIRM_STATUS", detail.confirmStatus)} />
              <Info label="已核销" value={formatCurrency(detail.settledAmount)} />
              <Info label="未核销" value={formatCurrency(detail.unsettledAmount)} />
              <Info label="支付方式" value={enumLabel({}, "PAY_METHOD", detail.payMethod)} />
              <Info label="支付渠道" value={enumLabel({}, "PAY_CHANNEL", detail.payChannel)} />
              <Info label="账户名称" value={detail.accountName} />
              <Info label="脱敏账号" value={detail.accountNoMasked} />
              <Info label="关联渠道" value={channelOptions.find((item) => item.value === detail.channelId)?.label} />
            </div>
            <Info label="交易流水号" value={detail.transactionNo} />
            <Info label="负责人" value={detail.ownerName} />
            <div>
              <div className="mb-2 font-medium text-slate-700">分配明细</div>
              {allocations.length ? (
                <DataTable<FinanceFundLedgerAllocationItem>
                  rowKey="id"
                  size="small"
                  className="prototype-ant-table"
                  columns={[
                    { title: "对象类型", dataIndex: "targetType", width: 120, render: (value?: string) => enumLabel({}, "FUND_ALLOCATION_TARGET_TYPE", value) || value || "-" },
                    { title: "对象编号", dataIndex: "targetNo", width: 160 },
                    { title: "分配金额", dataIndex: "allocatedAmount", width: 120, render: (value?: number) => formatCurrency(value) },
                    { title: "来源", dataIndex: "allocationSourceType", width: 160, render: (value?: string) => enumLabel({}, "FUND_ALLOCATION_SOURCE_TYPE", value) || value || "-" },
                    { title: "分配时间", dataIndex: "allocatedAt", width: 170, render: formatDateTime },
                  ]}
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
      <Modal
        open={createOpen}
        width={640}
        title="添加收款流水"
        confirmLoading={creating}
        onCancel={() => setCreateOpen(false)}
        onOk={submitCreate}
      >
        <Form form={form} layout="vertical">
          <Form.Item label="到账账户" name="receiptAccountId" rules={[{ required: true, message: "请选择到账账户" }]}>
            <Select
              showSearch
              placeholder="请选择到账账户"
              options={receiptAccounts.map((item) => ({
                value: item.id,
                label: `${item.accountName}${item.bankName ? ` / ${item.bankName}` : ""}（${item.accountNoMasked || "-"}）`,
              }))}
            />
          </Form.Item>
          <Form.Item label="关联渠道" name="channelId">
            <Select
              allowClear
              showSearch
              placeholder="可选，选择后该流水只用于该成交渠道"
              options={channelOptions.map((item) => ({
                value: item.value,
                label: `${item.label}${item.channelCode ? `（${item.channelCode}）` : ""}`,
              }))}
            />
          </Form.Item>
          <Form.Item label="流水金额" name="amount" rules={[{ required: true, message: "请输入流水金额" }]}>
            <InputNumber min={0.01} precision={2} className="w-full" placeholder="请输入流水金额" />
          </Form.Item>
          <Form.Item label="到账时间" name="occurredAtValue" rules={[{ required: true, message: "请选择到账时间" }]}>
            <DatePicker showTime className="w-full" />
          </Form.Item>
          <Form.Item label="对方户名" name="counterpartyName" rules={[{ max: 200, message: "对方户名不能超过 200 个字符" }]}>
            <Input placeholder="请输入对方户名" />
          </Form.Item>
          <Form.Item label="交易流水号" name="transactionNo" rules={[{ max: 128, message: "交易流水号不能超过 128 个字符" }]}>
            <Input placeholder="请输入银行交易流水号" />
          </Form.Item>
          <Form.Item label="来源单号" name="sourceNo" rules={[{ max: 64, message: "来源单号不能超过 64 个字符" }]}>
            <Input placeholder="可填写银行回单号或业务来源单号" />
          </Form.Item>
          <Form.Item label="备注" name="remark" rules={[{ max: 1000, message: "备注不能超过 1000 个字符" }]}>
            <Input.TextArea rows={3} placeholder="请输入备注" />
          </Form.Item>
        </Form>
      </Modal>
      <COrderDetailDrawer
        open={Boolean(orderDetail)}
        order={orderDetail}
        onClose={() => setOrderDetail(null)}
      />
    </div>
  );
}

function Info({
  label,
  value,
  action,
}: {
  label: string;
  value?: string | number | null;
  action?: ReactNode;
}) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 flex items-center gap-2 font-medium text-slate-800">
        <span>{value || "-"}</span>
        {action}
      </div>
    </div>
  );
}

export default FundLedgerPage;
