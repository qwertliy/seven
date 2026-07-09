import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Button, Drawer, Input, Modal, Space, message, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import ApplicationDateShortcutBar, { type ApplicationDateRangeKey, type ApplicationDateRangeValue } from "@/components/finance/ApplicationDateShortcutBar";
import PageHeader from "@/components/PageHeader";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import FileAssetList from "@/components/FileAssetList";
import PermissionControl from "@/components/auth/PermissionControl";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import UserProfilePopover from "@/components/UserProfilePopover";
import {
  confirmFinanceRefundApplication,
  notifyFinanceRefundBadgeRefresh,
  fetchFinanceRefundApplicationDetail,
  fetchFinanceRefundApplications,
  retryFinanceRefundApplication,
  type FinanceRefundApplicationItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "@/pages/crm/cCrmShared";
import { submitOnEnter } from "@/utils/form";

function refundMethodLabel(record: Pick<FinanceRefundApplicationItem, "refundBizType" | "refundMethod">) {
  return record.refundBizType === "PRODUCT_CHANGE" && record.refundMethod === "PARTIAL" ? "产品变更" : enumLabel({}, "REFUND_METHOD", record.refundMethod);
}

function financeProcessModeLabel(record: Pick<FinanceRefundApplicationItem, "financeProcessMode" | "refundStatus" | "financeProcessorId">) {
  if (record.financeProcessMode === "MANUAL_REFUND") return "财务手动退费";
  if (record.financeProcessMode === "ONLINE_RETRY") return "线上重试退费";
  if (record.refundStatus === "REFUND_SUCCESS" && record.financeProcessorId) return "财务手动退费";
  return "-";
}

/**
 * Finance special handling page for refund applications.
 */
function RefundApplicationPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FinanceRefundApplicationItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [refundStatus, setRefundStatus] = useState<string>();
  const [applicationDateRangeKey, setApplicationDateRangeKey] = useState<ApplicationDateRangeKey>("all");
  const [applicationDateRange, setApplicationDateRange] = useState<ApplicationDateRangeValue>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<FinanceRefundApplicationItem | null>(null);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchFinanceRefundApplications({
        keyword: keyword || undefined,
        refundStatus,
        createdAtStart: applicationDateRange?.[0]?.format("YYYY-MM-DD"),
        createdAtEnd: applicationDateRange?.[1]?.format("YYYY-MM-DD"),
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应付账款-退费支出失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const processApplication = (record: FinanceRefundApplicationItem, action: "confirm" | "retry") => {
    const supplierRefundPending = Boolean(record.supplierRefundReceivableId && record.supplierRefundActualAmount === undefined);
    const isRetry = action === "retry";
    Modal.confirm({
      title: isRetry ? "重试线上退费" : "确认已手动退费",
      content: supplierRefundPending && action === "confirm"
        ? `退费申请 ${record.applicationNo} 已创建供应商退款应收，请先确认供应商实际退款金额后再处理学员退费。`
        : `退费申请 ${record.applicationNo}，金额 ${formatCurrency(record.refundAmount)}`,
      okText: isRetry ? "重试退费" : "确认已退费",
      okButtonProps: { disabled: supplierRefundPending && action === "confirm" },
      async onOk() {
        try {
          await (isRetry ? retryFinanceRefundApplication(record.id) : confirmFinanceRefundApplication(record.id));
          messageApi.success(isRetry ? "已提交重试退费" : "已确认手动退费");
          await loadData();
          if (detail?.id === record.id) {
            setDetail(await fetchFinanceRefundApplicationDetail(record.id));
          }
          notifyFinanceRefundBadgeRefresh();
        } catch (error) {
          messageApi.error(error instanceof Error ? error.message : "处理退费申请失败");
        }
      },
    });
  };

  const openDetail = async (record: FinanceRefundApplicationItem) => {
    setDetail(record);
    try {
      setDetail(await fetchFinanceRefundApplicationDetail(record.id));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载退费申请详情失败");
    }
  };

  const columns: TableColumnsType<FinanceRefundApplicationItem> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", fixed: "left", width: 190 },
      { title: "订单号", dataIndex: "orderNo", width: 180 },
      {
        title: "学员",
        dataIndex: "customerName",
        width: 160,
        render: (_, record) => (
          <StudentProfilePopover
            studentId={record.studentId}
            name={record.customerName}
            phone={record.phone}
            maskPhone
          />
        ),
      },
      { title: "产品", dataIndex: "productName", width: 220 },
      {
        title: "退费类型",
        dataIndex: "refundBizType",
        width: 150,
        render: (value?: string) => enumLabel({}, "REFUND_BIZ_TYPE", value || "NORMAL"),
      },
      {
        title: "退费方式",
        dataIndex: "refundMethod",
        width: 120,
        render: (_: string | undefined, record) => refundMethodLabel(record),
      },
      {
        title: "退费金额",
        dataIndex: "refundAmount",
        width: 130,
        render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span>,
      },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value: string | undefined, record) => {
          const tag = (
            <StatusTag variant={value === "APPROVAL_REJECTED" ? "danger" : value === "APPROVED" ? "success" : "warning"} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />
          );
          if (!record.approvalInstanceId) return tag;
          return (
            <button
              type="button"
              className="cursor-pointer border-0 bg-transparent p-0"
              onClick={() => setApprovalInstanceId(record.approvalInstanceId)}
              title="查看审批进程"
            >
              {tag}
            </button>
          );
        },
      },
      {
        title: "退费状态",
        dataIndex: "refundStatus",
        width: 130,
        render: (value?: string) => (
          <StatusTag
            variant={
              value === "REFUND_SUCCESS"
                ? "success"
                : value === "REFUND_FAILED" || value === "APPROVAL_REJECTED"
                  ? "danger"
                  : "warning"
            }
            label={enumLabel({}, "REFUND_STATUS", value)}
          />
        ),
      },
      {
        title: "来源",
        dataIndex: "refundSourceType",
        width: 140,
        render: (value?: string) => enumLabel({}, "REFUND_SOURCE_TYPE", value),
      },
      {
        title: "处理方式",
        dataIndex: "financeProcessMode",
        width: 140,
        render: (_: string | undefined, record) => financeProcessModeLabel(record),
      },
      {
        title: "处理人",
        dataIndex: "financeProcessorName",
        width: 140,
        render: (_: string | undefined, record) => (
          <UserProfilePopover userId={record.financeProcessorId} name={record.financeProcessorName} compact />
        ),
      },
      {
        title: "申请人",
        dataIndex: "applicantName",
        width: 140,
        render: (_: string | undefined, record) => (
          <UserProfilePopover userId={record.createdBy} name={record.applicantName} compact />
        ),
      },
      { title: "申请时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
      {
        title: "操作",
        key: "actions",
        width: 260,
        fixed: "right",
        render: (_, record) => (
          <div className="prototype-table-actions">
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
            {record.refundStatus === "FINANCE_PENDING" ? (
              <PermissionControl permission="finance:refund-application:process">
                {record.supplierRefundReceivableId && record.supplierRefundActualAmount === undefined ? null : (
                  <Button
                    size="small"
                    color="default"
                    variant="filled"
                    onClick={() => processApplication(record, "confirm")}
                  >
                    确认退费
                  </Button>
                )}
              </PermissionControl>
            ) : null}
            {record.refundStatus === "REFUND_FAILED" ? (
              <PermissionControl permission="finance:refund-application:process">
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => processApplication(record, "retry")}
                >
                  重试退费
                </Button>
                <Button
                  size="small"
                  color="default"
                  variant="filled"
                  onClick={() => processApplication(record, "confirm")}
                >
                  手动退费
                </Button>
              </PermissionControl>
            ) : null}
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
    setRefundStatus(undefined);
    setApplicationDateRangeKey("all");
    setApplicationDateRange(null);
    setPage(1);
    setQueryKey((value) => value + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="退费支出" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="申请单号 / 订单号 / 学员 / 手机号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">退费状态</label>
            <Select
              allowClear
              searchMode="off"
              placeholder="全部退费状态"
              value={refundStatus}
              onChange={setRefundStatus}
              options={Object.entries({
                FINANCE_PENDING: "财务待处理",
                REFUNDING: "退费中",
                REFUND_SUCCESS: "退费成功",
                REFUND_FAILED: "退费失败",
                PENDING_APPROVAL: "待审批",
                APPROVING: "审批中",
                APPROVAL_REJECTED: "审批驳回",
                PENDING_REFUND: "待退费",
                SUPPLIER_REFUND_PENDING: "待确认供应商退款",
                CANCELLED: "已取消",
              }).map(([value, label]) => ({ value, label }))}
            />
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
        <DataTable<FinanceRefundApplicationItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1940 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
      <Drawer
        title="退费申请详情"
        open={Boolean(detail)}
        onClose={() => setDetail(null)}
        width={560}
      >
        {detail ? (
          <div className="space-y-5 text-sm">
            <div className="grid grid-cols-2 gap-4">
              <Info label="申请单号" value={detail.applicationNo} />
              <Info label="订单号" value={detail.orderNo} />
              <Info
                label="申请人"
                value={<UserProfilePopover userId={detail.createdBy} name={detail.applicantName} compact />}
              />
              <Info label="业务类型" value={enumLabel({}, "REFUND_BIZ_TYPE", detail.refundBizType)} />
              <Info label="来源类型" value={enumLabel({}, "REFUND_SOURCE_TYPE", detail.refundSourceType)} />
              <Info label="退费方式" value={refundMethodLabel(detail)} />
              <Info label="退费金额" value={formatCurrency(detail.refundAmount)} />
              <Info label="可退金额" value={formatCurrency(detail.refundableAmount)} />
              <Info label="实付金额" value={formatCurrency(detail.paidAmount)} />
              <Info label="审批状态" value={enumLabel({}, "REFUND_APPROVAL_STATUS", detail.approvalStatus)} />
              <Info label="退费状态" value={enumLabel({}, "REFUND_STATUS", detail.refundStatus)} />
              <Info label="支付退款状态" value={detail.paymentRefundStatus ? enumLabel({}, "REFUND_STATUS", detail.paymentRefundStatus) : undefined} />
              <Info label="处理方式" value={financeProcessModeLabel(detail)} />
              <Info
                label="财务处理人"
                value={<UserProfilePopover userId={detail.financeProcessorId} name={detail.financeProcessorName} compact />}
              />
              <Info label="财务处理时间" value={dateTimeOrDash(detail.financeProcessedAt)} />
              <Info label="供应商" value={detail.supplierNameSnapshot} />
              <Info label="供应商默认应退" value={formatCurrency(detail.supplierRefundDefaultAmount)} />
              <Info label="供应商实际退款" value={detail.supplierRefundActualAmount === undefined ? "待确认" : formatCurrency(detail.supplierRefundActualAmount)} />
              <Info label="供应商确认时间" value={dateTimeOrDash(detail.supplierRefundConfirmedAt)} />
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">退费原因</div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3 text-slate-700">{detail.refundReason}</div>
            </div>
            <div>
              <div className="mb-2 font-medium text-slate-700">退款附件</div>
              <FileAssetList
                files={detail.attachmentFiles || []}
                bizType="finance_refund"
                bizId={detail.id}
                emptyText="暂无退款附件"
              />
            </div>
            {detail.refundSkuItems.length ? (
              <div>
                <div className="mb-2 font-medium text-slate-700">SKU 明细</div>
                <Space direction="vertical" className="w-full">
                {detail.refundSkuItems.map((item) => (
                    <div key={item.id} className="flex justify-between rounded border border-slate-200 px-3 py-2">
                      <span>{item.skuName}</span>
                      <span>{formatCurrency(item.amount)}</span>
                    </div>
                ))}
                </Space>
              </div>
            ) : null}
            {detail.refundStatus === "REFUND_FAILED" ? (
              <div>
                <div className="mb-2 font-medium text-slate-700">失败原因</div>
                <div className="rounded border border-rose-200 bg-rose-50 p-3 text-rose-700">
                  {detail.failureReason || "-"}
                </div>
              </div>
            ) : null}
            {detail.paymentRefundLogs?.length ? (
              <div>
                <div className="mb-2 font-medium text-slate-700">线上退费请求记录</div>
                <Space direction="vertical" className="w-full">
                  {detail.paymentRefundLogs.map((log, index) => (
                    <div key={log.id} className="rounded border border-slate-200 bg-slate-50 p-3 text-slate-700">
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-slate-800">第 {index + 1} 次：{log.refundNo}</span>
                        <StatusTag
                          variant={log.refundStatus === "SUCCESS" ? "success" : log.refundStatus === "FAIL" ? "danger" : "warning"}
                          label={enumLabel({}, "REFUND_STATUS", log.refundStatus)}
                        />
                      </div>
                      <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                        <Info label="请求时间" value={dateTimeOrDash(log.requestTimestamp || log.createdAt)} />
                        <Info label="响应时间" value={dateTimeOrDash(log.responseTimestamp || log.updatedAt)} />
                      </div>
                      {log.refundStatus === "FAIL" || log.failureReason ? (
                        <div className="mt-2 rounded border border-rose-200 bg-white p-2 text-rose-700">
                          {log.failureReason || log.errorMessage || "-"}
                        </div>
                      ) : null}
                    </div>
                  ))}
                </Space>
              </div>
            ) : null}
            <div>
              <div className="mb-2 font-medium text-slate-700">备注</div>
              <div className="rounded border border-slate-200 bg-slate-50 p-3 text-slate-700">
                {detail.financeRemark || "-"}
              </div>
            </div>
          </div>
        ) : null}
      </Drawer>
      <ApprovalDetailDrawer
        open={Boolean(approvalInstanceId)}
        instanceId={approvalInstanceId}
        onClose={() => setApprovalInstanceId(undefined)}
      />
    </div>
  );
}

function Info({ label, value }: { label: string; value?: ReactNode }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className="mt-1 font-medium text-slate-800">{value || "-"}</div>
    </div>
  );
}

export default RefundApplicationPage;
