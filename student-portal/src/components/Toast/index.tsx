import { useEffect } from "react";
import { View } from "@tarojs/components";

type ToastProps = {
  message: string;
  duration?: number;
  onClose?: () => void;
};

/** Render an in-page toast fallback for business-level messages. */
function Toast({ message, duration = 2000, onClose }: ToastProps) {
  useEffect(() => {
    if (!message || duration <= 0) return undefined;
    const timer = setTimeout(() => {
      onClose?.();
    }, duration);
    return () => clearTimeout(timer);
  }, [duration, message, onClose]);

  if (!message) return null;
  return <View className="toast" onClick={onClose}>{message}</View>;
}

export default Toast;
