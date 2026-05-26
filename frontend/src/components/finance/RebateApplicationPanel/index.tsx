import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Input, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import FilePreviewModal from "@/components/FilePreviewModal";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import StatusTag from "@/components/StatusTag";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel, textOrDash } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import {
  fetchFinanceRebateApplicationDetail,
  fetchFinanceRebateApplications,
  payFinanceRebateApplication,
  type FinanceRebateApplication,
  type FinanceRebateApplicationItem,
} from "@/api/finance";
import type { FileAsset } from "@/api/storage";

type RebateApplicationPanelProps = {
  title: string;
};

function RebateApplicationPanel({ title }: RebateApplicationPanelProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [list, setList] = useState<FinanceRebateApplication[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [paymentStatus, setPaymentStatus] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [detail, setDetail] = useState<FinanceRebateApplication | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [previewFile, setPreviewFile] = useState<FileAsset | null>(null);

  const renderFileLinks = (files?: FileAsset[]) => {
    if (!files?.length) {
      return "-";
    }
    return (
      <div className="flex flex-wrap gap-x-2 gap-y-1">
        {files.map((file, index) => {
          const key = file.key || file.url || `${file.name}-${index}`;
          return (
            <button
              key={key}
              type="button"
              className="border-0 bg-transparent p-0 text-sm text-blue-600 hover:text-blue-700"
              onClick={() => setPreviewFile(file)}
            >
              查看{files.length > 1 ? index + 1 : ""}
            </button>
          );
        })}
      </div>
    );
  };

  const loadList = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceRebateApplications({
        keyword: keyword || undefined,
        paymentStatus,
        page,
        pageSize,
      });
      setList(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载返费支出失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadList();
  }, [page, pageSize, refreshKey]);

  const openDetail = async (record: FinanceRebateApplication) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceRebateApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载返费详情失败");
    }
  };

  const columns: TableColumnsType<FinanceRebateApplication> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 180 },
      { title: "返费对象", dataIndex: "payeeName", width: 160, render: textOrDash },
      { title: "返费金额", dataIndex: "rebateAmount", width: 120, render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span> },
      { title: "基数", dataIndex: "baseAmount", width: 120, render: formatCurrency },
      { title: "比例", dataIndex: "rebateRate", width: 100, render: (value?: number) => (value === undefined || value === null ? "-" : `${(value * 100).toFixed(2)}%`) },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value?: string, record?: FinanceRebateApplication) => {
          const tag = <StatusTag variant={value === "APPROVED" ? "success" : value === "APPROVAL_REJECTED" ? "danger" : "warning"} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />;
          return record?.approvalInstanceId ? <button type="button" className="border-0 bg-transparent p-0" onClick={() => setApprovalInstanceId(record.approvalInstanceId)}>{tag}</button> : tag;
        },
      },
      {
        title: "付款状态",
        dataIndex: "paymentStatus",
        width: 120,
        render: (value?: string) => <StatusTag variant={value === "PAID" ? "success" : value === "PAY_FAILED" ? "danger" : "warning"} label={enumLabel({}, "REBATE_PAYMENT_STATUS", value)} />,
      },
      { title: "负责人", dataIndex: "ownerName", width: 140, render: (_value, record) => <UserProfilePopover userId={record.ownerId} name={record.ownerName} compact /> },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 180,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>详情</Button>
            {record.approvalStatus === "APPROVED" && record.paymentStatus !== "PAID" ? (
              <PermissionControl permission="finance:rebate-application:pay">
                <Button size="small" color="default" variant="filled" onClick={async () => {
                  await payFinanceRebateApplication(record.id, { remark: "" });
                  messageApi.success("返费已付款");
                  setRefreshKey((value) => value + 1);
                }}>确认付款</Button>
              </PermissionControl>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title={title} />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(() => setRefreshKey((value) => value + 1))}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="申请单号 / 返费对象" />
          </div>
          <div>
            <label className="prototype-filter-label">付款状态</label>
            <Select allowClear searchMode="off" value={paymentStatus} onChange={setPaymentStatus} options={[{ label: "待付款", value: "PENDING_PAYMENT" }, { label: "付款中", value: "PAYING" }, { label: "已付款", value: "PAID" }, { label: "付款失败", value: "PAY_FAILED" }, { label: "已取消", value: "CANCELLED" }]} />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={() => setRefreshKey((value) => value + 1)}>查询</Button>
          <Button onClick={() => { setKeyword(""); setPaymentStatus(undefined); setPage(1); setRefreshKey((value) => value + 1); }}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<FinanceRebateApplication>
          rowKey="id"
          columns={columns}
          dataSource={list}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1500 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer open={Boolean(detail)} width={840} title="返费支出详情" onClose={() => setDetail(null)}>
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="返费金额" value={formatCurrency(detail.rebateAmount)} />
              <Info label="基数" value={formatCurrency(detail.baseAmount)} />
              <Info label="比例" value={detail.rebateRate === undefined ? "-" : `${(detail.rebateRate * 100).toFixed(2)}%`} />
              <Info label="审批状态" value={enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="付款状态" value={enumLabel({}, "REBATE_PAYMENT_STATUS", detail.paymentStatus)} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="财务处理人" value={detail.financeProcessorName} />
              <Info label="财务处理时间" value={dateTimeOrDash(detail.financeProcessedAt)} />
            </div>
            <Info label="返费原因" value={detail.rebateReason} />
            <Info label="财务备注" value={detail.financeRemark} />
            <DataTable<FinanceRebateApplicationItem>
              rowKey="id"
              pagination={false}
              scroll={{ x: 1180 }}
              columns={[
                { title: "订单号", dataIndex: "orderNo", width: 160 },
                { title: "学员", dataIndex: "studentNameSnapshot", width: 160, render: (_value, record) => <StudentProfilePopover studentId={record.studentId} name={record.studentNameSnapshot} phone={record.phoneSnapshot} /> },
                { title: "产品", dataIndex: "productNameSnapshot", width: 180, render: textOrDash },
                { title: "渠道", dataIndex: "channelName", width: 140, render: textOrDash },
                { title: "订单金额", dataIndex: "orderAmount", width: 120, render: formatCurrency },
                { title: "返费金额", dataIndex: "rebateAmount", width: 120, render: formatCurrency },
                { title: "发票", dataIndex: "invoiceFiles", width: 120, render: renderFileLinks },
                { title: "转账截图", dataIndex: "transferScreenshotFiles", width: 120, render: renderFileLinks },
              ]}
              dataSource={detail.items || []}
            />
          </div>
        ) : null}
      </Drawer>

      <ApprovalDetailDrawer open={Boolean(approvalInstanceId)} instanceId={approvalInstanceId} onClose={() => setApprovalInstanceId(undefined)} />
      <FilePreviewModal
        open={Boolean(previewFile)}
        file={previewFile}
        bizType="finance_rebate"
        bizId={detail?.id}
        onClose={() => setPreviewFile(null)}
      />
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

export default RebateApplicationPanel;
