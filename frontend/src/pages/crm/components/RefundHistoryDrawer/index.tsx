import { useEffect, useMemo, useState } from "react";
import { Drawer, message } from "antd";
import type { ColumnsType } from "antd/es/table";
import DataTable from "@/components/DataTable";
import ApprovalDetailDrawer from "@/components/approval/ApprovalDetailDrawer";
import ApprovalTimeline from "@/components/approval/ApprovalTimeline";
import FileAssetList from "@/components/FileAssetList";
import StatusTag from "@/components/StatusTag";
import type { ApprovalTimelineItem } from "@/api/approval";
import {
  fetchCOrderRefundHistory,
  type COrderItem,
  type COrderRefundHistoryItem,
} from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import { dateTimeOrDash, enumLabel } from "../../cCrmShared";

type RefundHistoryDrawerProps = {
  open: boolean;
  order: COrderItem | null;
  onClose: () => void;
};

function statusVariant(status?: string | null) {
  if (status === "REFUND_SUCCESS" || status === "APPROVED") return "success" as const;
  if (status === "REFUND_FAILED" || status === "APPROVAL_REJECTED") return "danger" as const;
  return "warning" as const;
}

const paymentRefundStatusLabelMap: Record<string, string> = {
  INIT: "未处理",
  PROCESSING: "退款中",
  SUCCESS: "已退款",
  FAIL: "退款失败",
};

function refundMethodLabel(record: Pick<COrderRefundHistoryItem, "refundBizType" | "refundMethod">) {
  return record.refundBizType === "PRODUCT_CHANGE" && record.refundMethod === "PARTIAL" ? "产品变更" : enumLabel({}, "REFUND_METHOD", record.refundMethod);
}

/**
 * Show refund history for one refunded C-end order.
 */
function RefundHistoryDrawer({ open, order, onClose }: RefundHistoryDrawerProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<COrderRefundHistoryItem[]>([]);
  const [approvalInstanceId, setApprovalInstanceId] = useState<number>();
  const [approvalDetailOpen, setApprovalDetailOpen] = useState(false);

  useEffect(() => {
    if (!open || !order) return;
    let active = true;
    setLoading(true);
    fetchCOrderRefundHistory(order.id)
      .then((response) => {
        if (!active) return;
        setItems(response.items);
      })
      .catch((error) => {
        if (!active) return;
        setItems([]);
        messageApi.error(error instanceof Error ? error.message : "加载退款记录失败");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [messageApi, open, order]);

  useEffect(() => {
    if (approvalInstanceId) {
      setApprovalDetailOpen(true);
    }
  }, [approvalInstanceId, messageApi]);

  useEffect(() => {
    if (!open) {
      setApprovalDetailOpen(false);
      setApprovalInstanceId(undefined);
    }
  }, [open]);

  const columns: ColumnsType<COrderRefundHistoryItem> = useMemo(
    () => [
      { title: "申请单号", dataIndex: "applicationNo", width: 180 },
      { title: "退款单号", dataIndex: "refundNo", width: 180, render: (value?: string) => value || "-" },
      { title: "退费方式", dataIndex: "refundMethod", width: 120, render: (_: string | undefined, record) => refundMethodLabel(record) },
      { title: "退费金额", dataIndex: "refundAmount", width: 120, render: (value?: number) => <span className="font-semibold text-rose-600">{formatCurrency(value)}</span> },
      {
        title: "审批状态",
        dataIndex: "approvalStatus",
        width: 120,
        render: (value: string | undefined, record) =>
          record.approvalInstanceId ? (
            <button
              type="button"
              className="cursor-pointer border-0 bg-transparent p-0"
              onClick={() => setApprovalInstanceId(record.approvalInstanceId)}
              title="查看审批进程"
            >
              <StatusTag variant={statusVariant(value)} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />
            </button>
          ) : (
            <StatusTag variant={statusVariant(value)} label={enumLabel({}, "REFUND_APPROVAL_STATUS", value)} />
          ),
      },
      { title: "退费状态", dataIndex: "refundStatus", width: 120, render: (value?: string) => <StatusTag variant={statusVariant(value)} label={enumLabel({}, "REFUND_STATUS", value)} /> },
      {
        title: "支付退费状态",
        dataIndex: "paymentRefundStatus",
        width: 120,
        render: (value?: string) => (
          <StatusTag
            variant={value === "SUCCESS" ? "success" : value === "FAIL" ? "danger" : "warning"}
            label={value ? paymentRefundStatusLabelMap[value] || value : "-"}
          />
        ),
      },
      { title: "提交人", dataIndex: "applicantName", width: 120, render: (value?: string) => value || "-" },
      { title: "转为退费学员", dataIndex: "convertToRefundStudent", width: 120, render: (value?: boolean) => (value ? "是" : "否") },
      {
        title: "附件",
        dataIndex: "attachmentFiles",
        width: 240,
        render: (_: unknown, record) => (
          <FileAssetList
            files={record.attachmentFiles || []}
            bizType="finance_refund"
            bizId={record.id}
            size="small"
            showThumb={false}
            emptyText="-"
          />
        ),
      },
      { title: "退费原因", dataIndex: "refundReason", width: 220 },
      { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
    ],
    [],
  );

  const timelineItems = useMemo<ApprovalTimelineItem[]>(
    () =>
      items.map((item) => ({
        id: item.id,
        instanceId: item.approvalInstanceId || item.id,
        instanceNo: item.applicationNo || String(item.id),
        action:
          item.refundStatus === "REFUND_SUCCESS"
            ? "APPROVE"
            : item.refundStatus === "REFUND_FAILED"
              ? "REJECT"
              : "SUBMIT",
        operatorName: item.applicantName || item.sourceType,
        comment: `${refundMethodLabel(item)} · ${formatCurrency(item.refundAmount)}${item.refundReason ? ` · ${item.refundReason}` : ""}`,
        createdAt: item.createdAt,
      })),
    [items],
  );

  return (
    <>
      {contextHolder}
      <Drawer open={open} title={order ? `退款记录 - ${order.orderNo}` : "退款记录"} width={1200} onClose={onClose} destroyOnHidden>
        <div className="space-y-4">
          <div className="rounded-[8px] border border-slate-100 bg-slate-50 px-4 py-3 text-sm text-slate-600">
            共 {items.length} 条退款记录
          </div>
          <DataTable<COrderRefundHistoryItem>
            rowKey="id"
            loading={loading}
            columns={columns}
            dataSource={items}
            pagination={false}
            scroll={{ x: 1640 }}
          />
          <section className="rounded-[8px] border border-slate-100 bg-white p-4">
            <div className="mb-3 text-sm font-semibold text-slate-900">退款时间线</div>
            <ApprovalTimeline items={timelineItems} />
          </section>
        </div>
      </Drawer>
      <ApprovalDetailDrawer
        open={approvalDetailOpen}
        instanceId={approvalInstanceId}
        onClose={() => {
          setApprovalInstanceId(undefined);
          setApprovalDetailOpen(false);
        }}
      />
    </>
  );
}

export default RefundHistoryDrawer;
