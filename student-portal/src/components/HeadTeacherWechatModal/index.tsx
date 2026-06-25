import { X } from "lucide-react";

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

function HeadTeacherWechatModal({ open, teacher, onClose }: HeadTeacherWechatModalProps) {
  if (!open || !teacher?.wechatQrCodeUrl) {
    return null;
  }

  return (
    <div className="teacher-wechat-mask" role="dialog" aria-modal="true" aria-label="班主任微信二维码">
      <section className="teacher-wechat-modal">
        <button className="teacher-wechat-close" type="button" onClick={onClose} aria-label="关闭">
          <X size={18} />
        </button>
        <div className="teacher-wechat-badge">班主任已分配</div>
        <h2>添加班主任微信</h2>
        <p>付款完成后请添加班主任，后续资料、学习和考试安排会由老师协助跟进。</p>
        <div className="teacher-wechat-qr">
          <img src={teacher.wechatQrCodeUrl} alt="班主任微信二维码" />
        </div>
        <div className="teacher-wechat-info">
          <strong>{teacher.name || "班主任"}</strong>
          {teacher.phone ? <span>{teacher.phone}</span> : null}
          {teacher.wechat ? <span>微信号：{teacher.wechat}</span> : null}
        </div>
        <button className="primary-button" type="button" onClick={onClose}>
          我知道了
        </button>
      </section>
    </div>
  );
}

export default HeadTeacherWechatModal;
