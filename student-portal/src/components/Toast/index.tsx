import { View } from "@tarojs/components";

type ToastProps = {
  message: string;
};

/** Render an in-page toast fallback for business-level messages. */
function Toast({ message }: ToastProps) {
  if (!message) return null;
  return <View className="toast">{message}</View>;
}

export default Toast;
