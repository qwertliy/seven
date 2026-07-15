import { Alert, Modal } from "antd";
import { UserRoundCheck } from "lucide-react";
import type { COrderItem } from "@/api/crm";
import { isEffectiveCOrder } from "./cOrderActions";

const shownHeadTeacherOrderIds = new Set<number>();

function textOrDash(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : value;
}

function headTeacherMissingText(order?: COrderItem | null) {
  if (!order?.headTeacher) return "订单已生效，但暂未分配班主任，请到班主任分配记录中查看原因或手动分配。";
  return "订单已生效，但班主任暂未配置微信二维码，请到用户管理中上传后再发送给学员。";
}

/**
 * Show the head teacher WeChat QR code after an effective C-end order is returned.
 */
export function showCOrderHeadTeacherWechatModal(order?: COrderItem | null) {
  if (
    !isEffectiveCOrder(order) ||
    !order?.id ||
    !order.productId ||
    order.sourceType === "SKU_SINGLE_PURCHASE" ||
    shownHeadTeacherOrderIds.has(order.id)
  ) return;
  shownHeadTeacherOrderIds.add(order.id);
  const headTeacher = order.headTeacher;
  if (!headTeacher?.wechatQrCodeUrl) {
    Modal.warning({
      title: "班主任微信二维码",
      content: headTeacherMissingText(order),
      okText: "我知道了",
    });
    return;
  }
  Modal.info({
    title: "班主任微信二维码",
    width: 420,
    okText: "我知道了",
    icon: null,
    content: (
      <div className="flex flex-col items-center gap-4 py-2">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-blue-50 text-blue-600">
          <UserRoundCheck size={24} />
        </div>
        <div className="text-center">
          <div className="text-base font-semibold text-slate-900">
            {textOrDash(headTeacher.name || "班主任")}
          </div>
          <div className="mt-1 text-sm text-slate-500">
            {headTeacher.phone ? `手机号：${headTeacher.phone}` : "手机号：-"}
          </div>
          {headTeacher.wechat ? <div className="mt-1 text-sm text-slate-500">微信号：{headTeacher.wechat}</div> : null}
        </div>
        <div className="rounded-[8px] border border-slate-100 bg-white p-3 shadow-sm">
          <img
            className="h-56 w-56 rounded-[8px] object-contain"
            src={headTeacher.wechatQrCodeUrl}
            alt="班主任微信二维码"
          />
        </div>
        <Alert type="success" showIcon message="订单已生效，请引导学员添加班主任微信。" className="w-full" />
      </div>
    ),
  });
}
