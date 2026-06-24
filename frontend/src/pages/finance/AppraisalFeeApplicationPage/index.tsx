import { useEffect, useMemo, useState } from "react";
import { Button, Drawer, Input, Modal, Space, Tag, message, type TableColumnsType } from "antd";
import { DownloadOutlined } from "@ant-design/icons";
import * as XLSX from "xlsx";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApplicationDateShortcutBar, { type ApplicationDateRangeKey, type ApplicationDateRangeValue } from "@/components/finance/ApplicationDateShortcutBar";
import PermissionControl from "@/components/auth/PermissionControl";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";
import { notifyBadgeCountsRefresh } from "@/api/badgeCounts";
import {
  exportFinanceAppraisalFeeApplications,
  fetchFinanceAppraisalFeeApplicationDetail,
  fetchFinanceAppraisalFeeApplicationDetailExportData,
  fetchFinanceAppraisalFeeApplications,
  payFinanceAppraisalFeeApplication,
  type FinanceAppraisalFeeApplicationItem,
  type FinanceAppraisalFeeApplicationDetailItem,
} from "@/api/crm";

type DetailExportColumn = "学员姓名" | "身份证号" | "手机号" | "产品名称" | "鉴定费金额";
type DetailExportRow = Record<DetailExportColumn, string | number>;

const DETAIL_EXPORT_COLUMNS: DetailExportColumn[] = ["学员姓名", "身份证号", "手机号", "产品名称", "鉴定费金额"];
const MIN_DETAIL_EXPORT_COLUMN_WIDTH = 10;
const MAX_DETAIL_EXPORT_COLUMN_WIDTH = 60;
const DETAIL_EXPORT_COLUMN_PADDING = 2;

/**
 * Estimate the visible Excel cell width, counting CJK characters as wider than ASCII.
 */
function getExcelDisplayWidth(value: unknown) {
  if (value === null || value === undefined) return 0;
  const lines = String(value).split(/\r?\n/);
  return Math.max(
    ...lines.map((line) =>
      Array.from(line).reduce((width, char) => {
        const codePoint = char.codePointAt(0) ?? 0;
        return width + (codePoint > 0xff ? 2 : 1);
      }, 0),
    ),
  );
}

/**
 * Build SheetJS column width metadata from the exported headers and values.
 */
function buildDetailExportColumnWidths(rows: DetailExportRow[]) {
  return DETAIL_EXPORT_COLUMNS.map((column) => {
    const maxContentWidth = rows.reduce((maxWidth, row) => Math.max(maxWidth, getExcelDisplayWidth(row[column])), getExcelDisplayWidth(column));
    return {
      wch: Math.min(MAX_DETAIL_EXPORT_COLUMN_WIDTH, Math.max(MIN_DETAIL_EXPORT_COLUMN_WIDTH, maxContentWidth + DETAIL_EXPORT_COLUMN_PADDING)),
    };
  });
}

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
  const [applicationDateRangeKey, setApplicationDateRangeKey] = useState<ApplicationDateRangeKey>("all");
  const [applicationDateRange, setApplicationDateRange] = useState<ApplicationDateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceAppraisalFeeApplicationItem | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [payingId, setPayingId] = useState<number>();
  const [exporting, setExporting] = useState(false);
  const [exportingDetailId, setExportingDetailId] = useState<number>();

  async function loadData() {
    setLoading(true);
    try {
      const response = await fetchFinanceAppraisalFeeApplications({
        keyword: keyword || undefined,
        approvalStatus,
        paymentStatus,
        createdAtStart: applicationDateRange?.[0]?.format("YYYY-MM-DD"),
        createdAtEnd: applicationDateRange?.[1]?.format("YYYY-MM-DD"),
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

  const downloadBlob = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  };

  const exportData = async () => {
    setExporting(true);
    try {
      const blob = await exportFinanceAppraisalFeeApplications({
        keyword: keyword || undefined,
        approvalStatus,
        paymentStatus,
        createdAtStart: applicationDateRange?.[0]?.format("YYYY-MM-DD"),
        createdAtEnd: applicationDateRange?.[1]?.format("YYYY-MM-DD"),
      });
      downloadBlob(blob, `鉴定费支出列表-${new Date().toISOString().slice(0, 10)}.csv`);
      messageApi.success("鉴定费支出列表已导出");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导出鉴定费支出失败");
    } finally {
      setExporting(false);
    }
  };

  const exportDetailItems = async (record: FinanceAppraisalFeeApplicationItem) => {
    setExportingDetailId(record.id);
    try {
      const rows = await fetchFinanceAppraisalFeeApplicationDetailExportData(record.id);
      const exportRows: DetailExportRow[] = rows.map((item) => ({
        学员姓名: item.studentName || "",
        身份证号: item.idCardNo || "",
        手机号: item.studentPhone || "",
        产品名称: item.productName || "",
        鉴定费金额: item.feeAmount ?? "",
      }));
      const worksheet = XLSX.utils.json_to_sheet(exportRows);
      worksheet["!cols"] = buildDetailExportColumnWidths(exportRows);
      const workbook = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(workbook, worksheet, "鉴定费明细");
      XLSX.writeFile(workbook, `鉴定费支出明细-${record.applicationNo}.xlsx`);
      messageApi.success("鉴定费支出明细已导出");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "导出鉴定费支出明细失败");
    } finally {
      setExportingDetailId(undefined);
    }
  };

  const columns: TableColumnsType<FinanceAppraisalFeeApplicationItem> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 190 },
      { title: "支出主体", dataIndex: "businessSubjectName", width: 180, render: (value?: string) => value || "-" },
      { title: "订单数", dataIndex: "orderCount", width: 90, render: (value?: number, record?: FinanceAppraisalFeeApplicationItem) => value || record?.itemCount || 1 },
      {
        title: "总金额",
        dataIndex: "totalAmount",
        width: 120,
        render: (value?: number, record?: FinanceAppraisalFeeApplicationItem) => <span className="font-semibold text-rose-600">{formatCurrency(value ?? record?.feeAmount)}</span>,
      },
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
        render: (value?: string) => <StatusTag variant={value === "PAID" ? "success" : value === "PAY_FAILED" ? "danger" : "warning"} label={enumLabel({}, "APPRAISAL_PAYMENT_STATUS", value)} />,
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
  const resetSearch = () => {
    setKeyword("");
    setApprovalStatus(undefined);
    setPaymentStatus(undefined);
    setApplicationDateRangeKey("all");
    setApplicationDateRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  const getConfirmPayDisabledReason = (record: FinanceAppraisalFeeApplicationItem) => {
    if (record.paymentStatus === "PAID") return "已确认支出";
    if (record.approvalStatus !== "APPROVED") return "审批通过后可确认支出";
    return undefined;
  };

  const confirmPay = (record: FinanceAppraisalFeeApplicationItem) => {
    Modal.confirm({
      title: "确认鉴定费支出",
      content: `确认将申请单 ${record.applicationNo} 标记为已支出吗？`,
      okText: "确认支出",
      cancelText: "取消",
      onOk: async () => {
        setPayingId(record.id);
        try {
          await payFinanceAppraisalFeeApplication(record.id);
          messageApi.success("已确认支出");
          notifyBadgeCountsRefresh();
          await loadData();
          setDetail(await fetchFinanceAppraisalFeeApplicationDetail(record.id));
        } finally {
          setPayingId(undefined);
        }
      },
    });
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="鉴定费支出"
        actions={
          <Space>
            <PermissionControl permission="finance:appraisal-fee-application:export">
              <Button icon={<DownloadOutlined />} loading={exporting} onClick={() => void exportData()}>
                导出
              </Button>
            </PermissionControl>
          </Space>
        }
      />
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
      </div>
      <ApplicationDateShortcutBar
        rangeKey={applicationDateRangeKey}
        range={applicationDateRange}
        onRangeKeyChange={setApplicationDateRangeKey}
        onRangeChange={setApplicationDateRange}
        onSearch={search}
        onReset={resetSearch}
      />
      <div className="prototype-table-card">
        <DataTable<FinanceAppraisalFeeApplicationItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 920 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        open={Boolean(detail)}
        width={980}
        title="鉴定费支出详情"
        extra={
          detail ? (
            <Space>
              <PermissionControl permission="finance:appraisal-fee-application:export">
                <Button icon={<DownloadOutlined />} loading={exportingDetailId === detail.id} onClick={() => void exportDetailItems(detail)}>
                  导出明细
                </Button>
              </PermissionControl>
            </Space>
          ) : null
        }
        footer={
          detail ? (
            <div className="flex justify-end">
              <PermissionControl
                permission="finance:appraisal-fee-application:pay"
                fallback={
                  <Button type="primary" disabled title="无确认支出权限">
                    确认支出
                  </Button>
                }
              >
                <Button
                  type="primary"
                  disabled={Boolean(getConfirmPayDisabledReason(detail))}
                  loading={payingId === detail.id}
                  title={getConfirmPayDisabledReason(detail)}
                  onClick={() => confirmPay(detail)}
                >
                  确认支出
                </Button>
              </PermissionControl>
            </div>
          ) : null
        }
        onClose={() => setDetail(null)}
      >
        {detail ? (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="支出主体" value={detail.businessSubjectName} />
              <Info label="学员人数" value={detail.studentCount || detail.itemCount || detail.items?.length || 1} />
              <Info label="订单数" value={detail.orderCount || detail.itemCount || detail.items?.length || 1} />
              <Info label="总金额" value={formatCurrency(detail.totalAmount ?? detail.feeAmount)} />
              <Info label="审批状态" value={enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="付款状态" value={enumLabel({}, "APPRAISAL_PAYMENT_STATUS", detail.paymentStatus)} />
              <Info label="负责人" value={detail.ownerName} />
              <Info label="申请时间" value={dateTimeOrDash(detail.createdAt)} />
              <Info label="处理时间" value={dateTimeOrDash(detail.paidAt)} />
            </div>
            <Info label="申请原因" value={detail.applyReason} />
            <Info label="失败原因" value={detail.failureReason} />
            {detail.siteSummaries?.length ? (
              <div>
                <div className="mb-2 font-medium text-slate-700">考试站点汇总</div>
                <Space wrap>
                  {detail.siteSummaries.map((site) => (
                    <Tag key={site.examSite} color="cyan">
                      {site.examSite}：{formatCurrency(site.totalAmount)} / {site.itemCount}人
                    </Tag>
                  ))}
                </Space>
              </div>
            ) : null}
            <DataTable<FinanceAppraisalFeeApplicationDetailItem>
              rowKey="id"
              size="small"
              columns={[
                { title: "订单号", dataIndex: "orderNo", width: 150 },
                { title: "学员", dataIndex: "studentName", width: 150, render: (_, item) => <StudentProfilePopover studentId={item.studentId} name={item.studentName} phone={item.studentPhone} /> },
                { title: "身份证号", dataIndex: "idCardNo", width: 190, render: (value?: string) => value || "-" },
                { title: "手机号", dataIndex: "studentPhone", width: 130 },
                { title: "产品", dataIndex: "productName", width: 180 },
                { title: "考试站点", dataIndex: "examSite", width: 160, render: (value?: string) => value || "-" },
                { title: "来源", dataIndex: "sourceType", width: 110, render: (value?: string) => value === "ADVANCE_PAYMENT" ? "代缴鉴定费" : "产品订单" },
                { title: "金额", dataIndex: "feeAmount", width: 100, render: (value?: number) => formatCurrency(value) },
                { title: "次数", dataIndex: "payoutRoundNo", width: 80, render: (value?: number) => `第${value || 1}次` },
                { title: "付款状态", dataIndex: "paymentStatus", width: 110, render: (value?: string) => <StatusTag variant={value === "PAID" ? "success" : "warning"} label={enumLabel({}, "APPRAISAL_PAYMENT_STATUS", value)} /> },
              ]}
              dataSource={detail.items ?? []}
              pagination={false}
              scroll={{ x: 1380 }}
            />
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
