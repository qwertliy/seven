import { Text, View } from "@tarojs/components";
import type { StudentInvoiceRecord } from "@/api/service";
import { formatDateTime } from "@/utils/date";
import "./index.css";

type InvoiceProgressDialogProps = {
  visible: boolean;
  record: StudentInvoiceRecord | null;
  onClose: () => void;
};

function getProgressStatusText(status?: string) {
  if (status === "PENDING_APPROVAL" || status === "APPROVING") return "待审核";
  if (status === "APPROVED" || status === "PENDING_ISSUE") return "开票中";
  if (status === "ISSUED") return "开票完成";
  if (status === "PENDING_RED_FLUSH") return "待红冲";
  if (status === "RED_FLUSHED") return "红冲完成";
  if (status === "PARTIAL_RED_FLUSHED") return "部分红冲";
  if (status === "VOIDED") return "已作废";
  if (status === "APPROVAL_REJECTED") return "已驳回";
  return "待审核";
}

function getProgressMessage(status?: string) {
  if (status === "PENDING_APPROVAL" || status === "APPROVING") {
    return "您的发票申请已提交，当前等待财务审核。审核通过后会进入开票流程。";
  }
  if (status === "APPROVED" || status === "PENDING_ISSUE") {
    return "财务审核已通过，开票系统正在出票，预计 1 个工作日内完成。";
  }
  if (status === "PENDING_RED_FLUSH") {
    return "该发票已开票成功，当前正在办理红冲，请等待财务处理完成后查看最新结果。";
  }
  if (status === "RED_FLUSHED" || status === "PARTIAL_RED_FLUSHED" || status === "VOIDED") {
    return "该发票已完成红冲处理，请以最新开票记录和红冲结果为准。";
  }
  if (status === "APPROVAL_REJECTED") {
    return "该发票申请未通过审核，请根据驳回原因修改后重新提交。";
  }
  return "当前申请暂时没有新的进度信息，请稍后再查看。";
}

function isRedFlushStatus(status?: string) {
  return status === "PENDING_RED_FLUSH" || status === "RED_FLUSHED" || status === "PARTIAL_RED_FLUSHED" || status === "VOIDED";
}

function getProgressSteps(record: StudentInvoiceRecord) {
  const createdTime = formatDateTime(record.createdAt);
  const updatedTime = formatDateTime(record.updatedAt);
  const issuedTime = formatDateTime(record.issuedAt);
  const redFlushedTime = formatDateTime(record.redFlushedAt);
  if (isRedFlushStatus(record.status)) {
    const currentIndex = record.status === "PENDING_RED_FLUSH" ? 3 : 4;
    return {
      currentIndex,
      steps: [
        {
          title: "待审核",
          time: createdTime ? `申请时间 ${createdTime}` : "申请时间待同步",
        },
        {
          title: "开票中",
          time: updatedTime || createdTime ? `通过时间 ${updatedTime || createdTime}` : "通过时间待同步",
        },
        {
          title: "开票完成",
          time: issuedTime ? `完成时间 ${issuedTime}` : "完成时间待同步",
        },
        {
          title: "待红冲",
          time: updatedTime ? `发起时间 ${updatedTime}` : "红冲发起时间待同步",
        },
        {
          title: "红冲完成",
          time: currentIndex >= 4 ? `完成时间 ${redFlushedTime || updatedTime || "待同步"}` : "完成后展示红冲时间",
        },
      ],
    };
  }
  const currentIndex = record.status === "ISSUED" ? 2 : record.status === "APPROVED" || record.status === "PENDING_ISSUE" ? 1 : 0;
  return {
    currentIndex,
    steps: [
    {
      title: "待审核",
      time: createdTime ? `提交时间 ${createdTime}` : "提交时间待同步",
    },
    {
      title: "开票中",
      time: currentIndex >= 1 ? `通过时间 ${updatedTime || createdTime || "待同步"}` : "通过后进入开票中",
    },
    {
      title: "开票完成",
      time: currentIndex >= 2 ? `完成时间 ${issuedTime || updatedTime || "待同步"}` : "完成后展示开票时间",
    },
    ],
  };
}

/** Render invoice progress tips in a dismissible modal dialog. */
function InvoiceProgressDialog({ visible, record, onClose }: InvoiceProgressDialogProps) {
  if (!visible || !record) return null;

  const statusText = getProgressStatusText(record.status);
  const message = getProgressMessage(record.status);
  const progress = getProgressSteps(record);
  const currentStepIndex = progress.currentIndex;
  const steps = progress.steps;
  const stepCountClass = steps.length === 5 ? "five" : "three";
  const applicationNo = record.applicationNo || "-";
  const orderNo = record.orderNo || record.sourceNo || "-";

  return (
    <View className="invoice-progress-mask" onClick={onClose}>
      <View className="invoice-progress-dialog" onClick={(event) => event.stopPropagation()}>
        <View className="invoice-progress-head">
          <View className="invoice-progress-title-row">
            <View className="invoice-progress-icon">
              <Text>i</Text>
            </View>
            <Text className="invoice-progress-title">开票进度提示</Text>
          </View>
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
        </View>
        <View className={`invoice-progress-step-card ${stepCountClass}`}>
          {steps.map((step, index) => {
            const done = index < currentStepIndex;
            const current = index === currentStepIndex;
            return (
              <View key={step.title} className={`invoice-progress-step ${done ? "done" : ""} ${current ? "current" : ""}`}>
                <View className="invoice-progress-step-top">
                  {index > 0 ? <View className={`invoice-progress-step-line left ${index <= currentStepIndex ? "done" : ""}`} /> : <View className="invoice-progress-step-line-spacer" />}
                  <View className="invoice-progress-step-dot">
                    <Text>{done ? "✓" : index + 1}</Text>
                  </View>
                  {index < steps.length - 1 ? <View className={`invoice-progress-step-line right ${index < currentStepIndex ? "done" : ""}`} /> : <View className="invoice-progress-step-line-spacer" />}
                </View>
                <View className="invoice-progress-step-main">
                  <Text className="invoice-progress-step-title">{step.title}</Text>
                  <Text className="invoice-progress-step-time">{step.time}</Text>
                </View>
              </View>
            );
          })}
        </View>
        <View className="invoice-progress-message">
          <Text>{statusText}：{message}</Text>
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
