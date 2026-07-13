import { Text, View } from "@tarojs/components";
import type { StudentInvoiceRecord } from "@/api/service";
import "./index.css";

type InvoiceProgressDialogProps = {
  visible: boolean;
  record: StudentInvoiceRecord | null;
  onClose: () => void;
};

function getProgressStatusText(status?: string) {
  if (status === "PENDING_APPROVAL" || status === "APPROVING") return "待财务审核";
  if (status === "APPROVED" || status === "PENDING_ISSUE") return "开票中";
  if (status === "PENDING_RED_FLUSH") return "红冲处理中";
  return "暂无新进度";
}

function getProgressMessage(status?: string) {
  if (status === "PENDING_APPROVAL" || status === "APPROVING") {
    return "您的发票申请已提交，当前等待财务审核。审核通过后会进入开票流程。";
  }
  if (status === "APPROVED" || status === "PENDING_ISSUE") {
    return "财务审核已通过，开票系统正在出票，预计 1 个工作日内完成。";
  }
  if (status === "PENDING_RED_FLUSH") {
    return "该发票正在办理红冲，请等待财务处理完成后查看最新结果。";
  }
  return "当前申请暂时没有新的进度信息，请稍后再查看。";
}

/** Render invoice progress tips in a dismissible modal dialog. */
function InvoiceProgressDialog({ visible, record, onClose }: InvoiceProgressDialogProps) {
  if (!visible || !record) return null;

  const statusText = getProgressStatusText(record.status);
  const message = getProgressMessage(record.status);
  const applicationNo = record.applicationNo || "-";
  const orderNo = record.orderNo || record.sourceNo || "-";

  return (
    <View className="invoice-progress-mask" onClick={onClose}>
      <View className="invoice-progress-dialog" onClick={(event) => event.stopPropagation()}>
        <View className="invoice-progress-head">
          <View className="invoice-progress-icon">
            <Text>i</Text>
          </View>
          <Text className="invoice-progress-title">开票进度提示</Text>
          <Text className="invoice-progress-desc">以下为当前申请的最新处理说明</Text>
        </View>
        <View className="invoice-progress-card">
          <View className="invoice-progress-row">
            <Text className="invoice-progress-label">申请编号</Text>
            <Text className="invoice-progress-value">{applicationNo}</Text>
          </View>
          <View className="invoice-progress-row">
            <Text className="invoice-progress-label">关联订单</Text>
            <Text className="invoice-progress-value">{orderNo}</Text>
          </View>
          <View className="invoice-progress-row">
            <Text className="invoice-progress-label">当前状态</Text>
            <Text className="invoice-progress-value primary">{statusText}</Text>
          </View>
        </View>
        <View className="invoice-progress-message">
          <Text>{message}</Text>
        </View>
        <View className="invoice-progress-actions">
          <View className="invoice-progress-button" onClick={onClose}>
            <Text>我知道了</Text>
          </View>
        </View>
      </View>
    </View>
  );
}

export default InvoiceProgressDialog;
