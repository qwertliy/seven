import { Button, Image, Text, View } from "@tarojs/components";

type HeadTeacherWechatModalProps = {
  open: boolean;
  teacher?: {
    name?: string | null;
    phone?: string | null;
    wechat?: string | null;
    wechatQrCodeUrl?: string | null;
  } | null;
  onClose: () => void;
};

/** Render the assigned teacher WeChat QR prompt. */
function HeadTeacherWechatModal({ open, teacher, onClose }: HeadTeacherWechatModalProps) {
  if (!open || !teacher?.wechatQrCodeUrl) {
    return null;
  }

  return (
    <View className="teacher-wechat-mask" role="dialog" aria-modal="true" aria-label="班主任微信二维码">
      <View className="teacher-wechat-modal">
        <Button className="teacher-wechat-close" onClick={onClose} aria-label="关闭">
          <Text className="icon-text small">×</Text>
        </Button>
        <Text className="teacher-wechat-badge">班主任已分配</Text>
        <Text className="teacher-wechat-title">添加班主任微信</Text>
        <Text className="teacher-wechat-desc">付款完成后请添加班主任，后续资料、学习和考试安排会由老师协助跟进。</Text>
        <View className="teacher-wechat-qr">
          <Image src={teacher.wechatQrCodeUrl} mode="aspectFit" />
        </View>
        <View className="teacher-wechat-info">
          <Text className="teacher-wechat-name">{teacher.name || "班主任"}</Text>
          {teacher.phone ? <Text>{teacher.phone}</Text> : null}
          {teacher.wechat ? <Text>微信号：{teacher.wechat}</Text> : null}
        </View>
        <Button className="primary-button" onClick={onClose}>
          我知道了
        </Button>
      </View>
    </View>
  );
}

export default HeadTeacherWechatModal;
