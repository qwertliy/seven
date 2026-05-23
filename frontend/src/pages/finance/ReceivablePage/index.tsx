import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Input, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import { fetchFinanceReceivableDetail, fetchFinanceReceivables, type FinanceReceivableItem } from "@/api/crm";

const receivableTypeOptions = [
  { label: "B端合同应收", value: "B_CONTRACT" },
  { label: "C端订单应收", value: "C_ORDER" },
  { label: "鉴定费预收", value: "APPRAISAL_ADVANCE" },
  { label: "其他应收", value: "OTHER" },
];

function ReceivablePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceReceivableItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [receivableType, setReceivableType] = useState<string>();
  const [status, setStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceReceivableItem | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceReceivables({
        keyword: keyword || undefined,
        receivableType,
        status,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收账款失败");
    } finally {
      setLoading(false);
    }
  };

  const openDetail = async (record: FinanceReceivableItem) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceReceivableDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应收账款详情失败");
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<FinanceReceivableItem> = useMemo(
    () => [
      { title: "应收单号", dataIndex: "receivableNo", fixed: "left", width: 180 },
      { title: "来源", dataIndex: "receivableType", width: 140, render: (value?: string) => enumLabel({}, "RECEIVABLE_TYPE", value) },
      { title: "付款方", dataIndex: "payerName", width: 180 },
      { title: "来源单号", dataIndex: "sourceNo", width: 170 },
      { title: "应收金额", dataIndex: "totalAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "已收金额", dataIndex: "receivedAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "未收金额", dataIndex: "outstandingAmount", width: 120, render: (value?: number) => formatCurrency(value) },
      { title: "到期日", dataIndex: "dueDate", width: 120, render: dateTimeOrDash },
      {
        title: "状态",
        dataIndex: "status",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "SETTLED" ? "success" : value === "OVERDUE" ? "danger" : "warning"} label={enumLabel({}, "RECEIVABLE_STATUS", value)} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 130, render: (_: unknown, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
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

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="应收账款" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="应收单号 / 付款方 / 来源单号" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">应收类型</label>
            <Select allowClear searchMode="off" placeholder="全部类型" value={receivableType} onChange={setReceivableType} options={receivableTypeOptions} />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select allowClear searchMode="off" placeholder="全部状态" value={status} onChange={setStatus} options={[{ label: "待收", value: "PENDING" }, { label: "部分收款", value: "PARTIAL_RECEIVED" }, { label: "已逾期", value: "OVERDUE" }, { label: "已结清", value: "SETTLED" }, { label: "已关闭", value: "CLOSED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={() => { setKeyword(""); setReceivableType(undefined); setStatus(undefined); setPage(1); setQueryKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceReceivableItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={640} title="应收账款详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="应收单号" value={detail.receivableNo} />
              <Info label="来源类型" value={enumLabel({}, "RECEIVABLE_TYPE", detail.receivableType)} />
              <Info label="来源单号" value={detail.sourceNo} />
              <Info label="付款方" value={detail.payerName} />
              <Info label="应收金额" value={formatCurrency(detail.totalAmount)} />
              <Info label="已收金额" value={formatCurrency(detail.receivedAmount)} />
              <Info label="未收金额" value={formatCurrency(detail.outstandingAmount)} />
              <Info label="到期日" value={dateTimeOrDash(detail.dueDate)} />
              <Info label="状态" value={enumLabel({}, "RECEIVABLE_STATUS", detail.status)} />
              <Info label="最近收款时间" value={dateTimeOrDash(detail.lastReceivedAt)} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="来源表" value={detail.sourceTable} />
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">来源快照</div>
              <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                {JSON.stringify(detail.sourceSnapshot ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}
      </Drawer>
    </div>
  );
}

function Info({ label, value }: { label: string; value?: string | number | null }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 font-medium text-slate-800">{value || "-"}</div>
    </div>
  );
}

export default ReceivablePage;
