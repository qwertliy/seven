import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Input, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  fetchFinanceSupplierExpenseApplicationDetail,
  fetchFinanceSupplierExpenseApplications,
  type FinanceSupplierExpenseApplication,
} from "@/api/finance";

/**
 * Render supplier expense application list.
 */
function SupplierExpenseApplicationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceSupplierExpenseApplication[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [approvalStatus, setApprovalStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [detail, setDetail] = useState<FinanceSupplierExpenseApplication | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  const loadList = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceSupplierExpenseApplications({
        keyword: keyword || undefined,
        approvalStatus,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商支出申请失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadList();
  }, [page, pageSize, refreshKey]);

  const openDetail = async (record: FinanceSupplierExpenseApplication) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceSupplierExpenseApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载供应商支出申请详情失败");
    }
  };

  const columns: TableColumnsType<FinanceSupplierExpenseApplication> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 180 },
      { title: "供应商", dataIndex: "supplierNameSnapshot", width: 190, render: textOrDash },
      { title: "订单数量", dataIndex: "orderCount", width: 100 },
      { title: "申请总金额", dataIndex: "totalAmount", width: 130, render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span> },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 130,
        render: (value?: string, record?: FinanceSupplierExpenseApplication) => {
          const tag = <StatusTag variant={value === "APPROVED" ? "success" : value === "APPROVAL_REJECTED" ? "danger" : "warning"} label={record?.approvalStatusLabel || enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />;
          return record?.approvalInstanceId ? <button type="button" className="border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(record.approvalInstanceId)}>{tag}</button> : tag;
        },
      },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string, record?: FinanceSupplierExpenseApplication) => <StatusTag variant={value === "PAID" ? "success" : value === "CANCELLED" ? "info" : "warning"} label={record?.paymentStatusLabel || enumLabel({}, "REBATE_PAYMENT_STATUS", value)} />,
      },
      { title: "申请人", dataIndex: "ownerName", width: 140, render: (_value, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 100,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="供应商支出申请" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(() => setRefreshKey((value) => value + 1))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="申请单号 / 供应商" />
          </div>
          <div>
            <label className="prototype-filter-label">审批状态</label>
            <Select
              allowClear
              searchMode="off"
              value={approvalStatus}
              onChange={setApprovalStatus}
              options={[
                { label: "审批中", value: "APPROVING" },
                { label: "审批通过", value: "APPROVED" },
                { label: "审批驳回", value: "APPROVAL_REJECTED" },
                { label: "已取消", value: "CANCELLED" },
              ]}
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={() => { setPage(1); setRefreshKey((value) => value + 1); }}>查询</Button>
          <Button onClick={() => { setKeyword(""); setApprovalStatus(undefined); setPage(1); setRefreshKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceSupplierExpenseApplication>
          rowKey="id"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1300 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={860} title="供应商支出申请详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="供应商" value={detail.supplierNameSnapshot} />
              <Info label="订单数量" value={detail.orderCount} />
              <Info label="申请总金额" value={formatCurrency(detail.totalAmount)} />
              <Info label="审批状态" value={detail.approvalStatusLabel || enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="付款状态" value={detail.paymentStatusLabel || enumLabel({}, "REBATE_PAYMENT_STATUS", detail.paymentStatus)} />
              <Info label="户名" value={String(detail.payeeAccountSnapshot?.accountName || "-")} />
              <Info label="开户行" value={String(detail.payeeAccountSnapshot?.bankName || "-")} />
              <Info label="账户" value={String(detail.payeeAccountSnapshot?.accountNo || "-")} />
              <Info label="纳税人识别号" value={String(detail.payeeAccountSnapshot?.taxpayerNo || "-")} />
            </div>
            <Info label="备注" value={detail.remark} />
            <DataTable
              rowKey="id"
              pagination={false}
              scroll={{ x: 1000 }}
              columns={[
                { title: "订单号", dataIndex: "orderNo", width: 160 },
                { title: "学员", dataIndex: "studentNameSnapshot", width: 170, render: (_value, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentNameSnapshot} phone={record.phoneSnapshot} /> },
                { title: "产品", dataIndex: "productNameSnapshot", width: 190, render: textOrDash },
                { title: "供应价格", dataIndex: "defaultPayableAmount", width: 120, render: formatCurrency },
                { title: "申请金额", dataIndex: "actualPayableAmount", width: 120, render: formatCurrency },
                { title: "支出ID", dataIndex: "expenseId", width: 100, render: textOrDash },
              ]}
              dataSource={detail.items || []}
            />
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

export default SupplierExpenseApplicationPage;
