import { Text, View } from "@tarojs/components";
import type { StudentInvoiceRecord } from "@/api/service";
import { formatDateTime } from "@/utils/date";
import "./index.css";

type InvoiceRecordCardProps = {
  item: StudentInvoiceRecord;
  onView: (item: StudentInvoiceRecord) => void;
  onCheckProgress: (item: StudentInvoiceRecord) => void;
  onModifyTitle: (item: StudentInvoiceRecord) => void;
  onResubmit: (item: StudentInvoiceRecord) => void;
};

function getRecordStatusLabel(item: StudentInvoiceRecord) {
  const status = item.status;
  if (status === "ISSUED") return "已开票";
  if (status === "PENDING_APPROVAL" || status === "APPROVING") return "待审核";
  if (status === "APPROVED" || status === "PENDING_ISSUE") return "开票中";
  if (status === "APPROVAL_REJECTED") return "已驳回";
  if (status === "PENDING_RED_FLUSH") return "待红冲";
  if (status === "VOIDED" || status === "RED_FLUSHED" || status === "PARTIAL_RED_FLUSHED") return "红冲作废";
  return status;
}

function getRecordStatusTone(item: StudentInvoiceRecord) {
  const status = item.status;
  if (status === "ISSUED") return "green";
  if (status === "PENDING_APPROVAL" || status === "APPROVING") return "gray";
  if (status === "APPROVED" || status === "PENDING_ISSUE") return "blue";
  if (status === "APPROVAL_REJECTED") return "red";
  if (status === "PENDING_RED_FLUSH") return "orange";
  if (status === "VOIDED" || status === "RED_FLUSHED" || status === "PARTIAL_RED_FLUSHED") return "gray";
  return "gray";
}

function getInvoiceContentText(item: StudentInvoiceRecord) {
  if (!item.invoiceType || item.invoiceType === "NORMAL" || item.invoiceType === "SPECIAL") return "培训费";
  return item.invoiceType;
}

/** Render one student invoice record card. */
function InvoiceRecordCard({ item, onView, onCheckProgress, onModifyTitle, onResubmit }: InvoiceRecordCardProps) {
  const isIssued = item.status === "ISSUED";
  const isReject = item.status === "APPROVAL_REJECTED";
  const isRedFlushed = item.status === "VOIDED" || item.status === "RED_FLUSHED" || item.status === "PARTIAL_RED_FLUSHED";
  const isPendingApproval = item.status === "PENDING_APPROVAL";
  const isApproving = item.status === "APPROVING";
  const isPendingRedFlush = item.status === "PENDING_RED_FLUSH";

  return (
    <View className="invoice-record-card">
      <View className="invoice-record-head">
        <Text className="invoice-record-no">{item.applicationNo}</Text>
        <View className={`invoice-record-status ${getRecordStatusTone(item)}`}>{getRecordStatusLabel(item)}</View>
      </View>
      <View className="invoice-record-grid">
        <View className="invoice-record-row">
          <Text className="invoice-record-label">关联订单</Text>
          <Text className="invoice-record-value">{item.orderNo || item.sourceNo || "-"}</Text>
        </View>
        <View className="invoice-record-row">
          <Text className="invoice-record-label">开票内容</Text>
          <Text className="invoice-record-value">{getInvoiceContentText(item)}</Text>
        </View>
        <View className="invoice-record-row">
          <Text className="invoice-record-label">发票抬头</Text>
          <Text className="invoice-record-value">{item.invoiceTitle || "待更新"}</Text>
        </View>
        {isRedFlushed ? (
          <View className="invoice-record-row">
            <Text className="invoice-record-label">红冲时间</Text>
            <Text className="invoice-record-value">{formatDateTime(item.issuedAt || item.createdAt) || "-"}</Text>
          </View>
        ) : null}
        <View className="invoice-record-row">
          <Text className="invoice-record-label">申请金额</Text>
          <Text className={`invoice-record-value amount ${isRedFlushed ? "strike" : ""}`}>¥{Number(item.invoiceAmount || 0).toFixed(2)}</Text>
        </View>
        {isReject ? (
          <View className="invoice-record-reject-box">
            <Text className="invoice-record-reject-icon">△</Text>
            <Text className="invoice-record-reject-text">驳回原因：{item.rejectReason || "暂无驳回原因"}</Text>
          </View>
        ) : null}
        {isIssued ? (
          <View className="invoice-record-row">
            <Text className="invoice-record-label">开票时间</Text>
            <Text className="invoice-record-value">{formatDateTime(item.issuedAt || item.createdAt) || "-"}</Text>
          </View>
        ) : null}
        {isRedFlushed ? (
          <View className="invoice-record-row">
            <Text className="invoice-record-label">提示</Text>
            <Text className="invoice-record-value">该申请已红冲作废，请以最新开票记录为准</Text>
          </View>
        ) : null}
      </View>
      {!isRedFlushed ? (
        <View className="invoice-record-actions">
          {(isPendingApproval || isApproving || isPendingRedFlush || item.status === "APPROVED" || item.status === "PENDING_ISSUE") ? (
            <View className="invoice-record-button secondary" onClick={() => onCheckProgress(item)}>
              <Text>查看进度</Text>
            </View>
          ) : null}
          {isPendingApproval ? (
            <View className="invoice-record-button secondary" onClick={() => onModifyTitle(item)}>
              <Text>修改抬头</Text>
            </View>
          ) : null}
          {isReject ? (
            <View className="invoice-record-button primary" onClick={() => onResubmit(item)}>
              <Text>修改后重新申请</Text>
            </View>
          ) : null}
          {item.status === "ISSUED" ? (
            <View className="invoice-record-button primary" onClick={() => onView(item)}>
              <Text>查看</Text>
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

export default InvoiceRecordCard;
