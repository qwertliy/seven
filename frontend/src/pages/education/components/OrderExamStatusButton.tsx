import { useState } from "react";
import StatusTag from "@/components/StatusTag";
import ExamScoreDetailDrawer from "./ExamScoreDetailDrawer";

type OrderExamStatusButtonProps = {
  orderId?: number;
  examStatus?: string | null;
  examNextAction?: string | null;
  onSaved?: () => void;
};

const EXAM_STATUS_LABELS: Record<string, string> = {
  UNKNOWN: "待定",
  WAIT_EXAM: "待考试/待出成绩",
  PARTIAL_FAILED: "部分科目未通过",
  FAILED: "全科未通过",
  PASSED: "已通过",
};

const STATUS_VARIANT: Record<string, "info" | "success" | "warning" | "danger"> = {
  UNKNOWN: "info",
  WAIT_EXAM: "info",
  PARTIAL_FAILED: "warning",
  FAILED: "danger",
  PASSED: "success",
};

function statusLabel(value?: string | null) {
  if (!value) return "待定";
  return EXAM_STATUS_LABELS[value] ?? value;
}

/**
 * Render one clickable order exam status and open exam detail drawer.
 */
function OrderExamStatusButton({ orderId, examStatus, onSaved }: OrderExamStatusButtonProps) {
  const [open, setOpen] = useState(false);

  if (!orderId) {
    return <StatusTag variant={STATUS_VARIANT[examStatus || "UNKNOWN"] || "info"} label={statusLabel(examStatus)} />;
  }

  return (
    <>
      <button
        type="button"
        className="border-0 bg-transparent p-0 text-left"
        onClick={() => setOpen(true)}
      >
        <span className="inline-flex flex-col items-start gap-1">
          <StatusTag variant={STATUS_VARIANT[examStatus || "UNKNOWN"] || "info"} label={statusLabel(examStatus)} />
        </span>
      </button>
      <ExamScoreDetailDrawer
        open={open}
        orderId={orderId}
        onClose={() => setOpen(false)}
        onSaved={onSaved}
      />
    </>
  );
}

export default OrderExamStatusButton;
