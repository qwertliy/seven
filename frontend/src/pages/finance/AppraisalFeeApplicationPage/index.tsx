import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Input, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  fetchFinanceAppraisalFeeApplicationDetail,
  fetchFinanceAppraisalFeeApplications,
  type FinanceAppraisalFeeApplicationItem,
} from "@/api/crm";

/**
 * Render the appraisal fee expense page in finance payables.
 */
function AppraisalFeeApplicationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceAppraisalFeeApplicationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [approvalStatus, setApprovalStatus] = useState<string>();
  const [paymentStatus, setPaymentStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceAppraisalFeeApplicationItem | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchFinanceAppraisalFeeApplications({
        keyword: keyword || undefined,
        approvalStatus,
        paymentStatus,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载鉴定费支出失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (record: FinanceAppraisalFeeApplicationItem) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceAppraisalFeeApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载鉴定费支出详情失败");
    }
  };

  const columns: TableColumnsType<FinanceAppraisalFeeApplicationItem> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 190 },
      { title: "订单号", dataIndex: "orderNo", width: 170 },
      {
        title: "学员",
        dataIndex: "studentName",
        width: 160,
        render: (_, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentName} phone={record.studentPhone} />,
      },
      { title: "鉴定机构", dataIndex: "appraisalOrgName", width: 200 },
      { title: "收款方", dataIndex: "payeeName", width: 180 },
      { title: "金额", dataIndex: "feeAmount", width: 120, render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span> },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value?: string, record?: FinanceAppraisalFeeApplicationItem) => {
          const tag = <StatusTag variant={value === "APPROVED" ? "success" : value === "APPROVAL_REJECTED" ? "danger" : "warning"} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />;
          if (!record?.approvalInstanceId) return tag;
          return (
            <button type="button" className="cursor-pointer border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(record.approvalInstanceId)} title="查看审批进程">
              {tag}
            </button>
          );
        },
      },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "PAID" ? "success" : value === "PAY_FAILED" ? "danger" : "warning"} label={enumLabel({}, "REFUND_STATUS", value)} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 140 },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
          </div>
        ),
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
      <PageHeader title="鉴定费支出" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear placeholder="申请单号 / 订单号 / 学员 / 手机号" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <div>
            <label className="prototype-filter-label">审批状态</label>
            <Select allowClear searchMode="off" placeholder="全部审批状态" value={approvalStatus} onChange={setApprovalStatus} options={[{ label: "待审批", value: "PENDING_APPROVAL" }, { label: "审批中", value: "APPROVING" }, { label: "审批通过", value: "APPROVED" }, { label: "审批驳回", value: "APPROVAL_REJECTED" }, { label: "已取消", value: "CANCELLED" }]} />
          </div>
          <div>
            <label className="prototype-filter-label">付款状态</label>
            <Select allowClear searchMode="off" placeholder="全部付款状态" value={paymentStatus} onChange={setPaymentStatus} options={[{ label: "待付款", value: "PENDING_PAYMENT" }, { label: "付款中", value: "PAYING" }, { label: "已付款", value: "PAID" }, { label: "付款失败", value: "PAY_FAILED" }, { label: "已取消", value: "CANCELLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={() => { setKeyword(""); setApprovalStatus(undefined); setPaymentStatus(undefined); setPage(1); setQueryKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceAppraisalFeeApplicationItem>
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
      <Drawer open={Boolean(detail)} width={640} title="鉴定费支出详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="订单号" value={detail.orderNo} />
              <Info label="学员" value={detail.studentName} />
              <Info label="手机号" value={detail.studentPhone} />
              <Info label="鉴定机构" value={detail.appraisalOrgName} />
              <Info label="收款方" value={detail.payeeName} />
              <Info label="金额" value={formatCurrency(detail.feeAmount)} />
              <Info label="审批状态" value={enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="付款状态" value={enumLabel({}, "REFUND_STATUS", detail.paymentStatus)} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="申请时间" value={dateTimeOrDash(detail.createdAt)} />
              <Info label="处理时间" value={dateTimeOrDash(detail.paidAt)} />
            </div>
            <Info label="申请原因" value={detail.applyReason} />
            <Info label="失败原因" value={detail.failureReason} />
            <div>
              <div className="mb-2 font-medium text-slate-700">来源快照</div>
              <pre className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
                {JSON.stringify(detail.sourceSnapshot ?? {}, null, 2)}
              </pre>
            </div>
          </div>
        ) : null}
      </Drawer>
      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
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

export default AppraisalFeeApplicationPage;
