import { useEffect } from "react";
import { Text, View } from "@tarojs/components";
import "./index.css";

type StudentNoticeTone = "info" | "success" | "warning" | "error";

type StudentNoticeProps = {
  message: string;
  tone?: StudentNoticeTone;
  duration?: number;
  onClose?: () => void;
};

const TONE_ICON: Record<StudentNoticeTone, string> = {
  info: "i",
  success: "✓",
  warning: "!",
  error: "!",
};

/** Render a temporary student-facing notice bar for lightweight page feedback. */
function StudentNotice({ message, tone = "info", duration = 2400, onClose }: StudentNoticeProps) {
  useEffect(() => {
    if (!message || duration <= 0) return undefined;
    const timer = setTimeout(() => {
      onClose?.();
    }, duration);
    return () => clearTimeout(timer);
  }, [duration, message, onClose]);

  if (!message) return null;

  return (
    <View className={`student-notice student-notice-${tone}`} onClick={onClose}>
      <View className="student-notice-icon">
        <Text>{TONE_ICON[tone]}</Text>
      </View>
      <Text className="student-notice-text">{message}</Text>
    </View>
  );
}

export default StudentNotice;
