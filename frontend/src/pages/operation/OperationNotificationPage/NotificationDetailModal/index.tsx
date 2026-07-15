import { Descriptions, Modal, Progress, Tag } from "antd";
import type { OperationNotificationItem } from "@/api/operationNotifications";
import UserProfilePopover from "@/components/UserProfilePopover";
import { formatDateTime } from "@/utils/date";
import {
  messageTypeColorMap,
  messageTypeLabelMap,
  statusLabelMap,
} from "../constants";

type NotificationDetailModalProps = {
  open: boolean;
  record?: OperationNotificationItem | null;
  onClose: () => void;
};

/** Render one operation notification detail in a modal. */
function NotificationDetailModal({
  open,
  record,
  onClose,
}: NotificationDetailModalProps) {
  const deliveryRate = record?.recipientCount
    ? Math.round((record.deliveredCount * 1000) / record.recipientCount) / 10
    : 0;
  const readRate = record?.deliveredCount
    ? Math.round((record.readCount * 1000) / record.deliveredCount) / 10
    : 0;

  return (
    <Modal title="消息通知详情" open={open} width={720} footer={null} onCancel={onClose}>
      {record ? (
        <Descriptions bordered column={2} size="small" className="mt-4">
          <Descriptions.Item label="消息ID">{record.noticeNo}</Descriptions.Item>
          <Descriptions.Item label="发送状态">
            <Tag color={record.status === "SENT" ? "green" : "gold"}>
              {statusLabelMap[record.status] || record.status}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="消息标题" span={2}>{record.title}</Descriptions.Item>
          <Descriptions.Item label="消息类型">
            <Tag color={messageTypeColorMap[record.messageType]}>
              {messageTypeLabelMap[record.messageType] || record.messageType}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="发送对象">{record.targetSummary}</Descriptions.Item>
          <Descriptions.Item label="发送人">
            <UserProfilePopover userId={record.senderId} />
          </Descriptions.Item>
          <Descriptions.Item label="发送时间">{formatDateTime(record.sentAt)}</Descriptions.Item>
          <Descriptions.Item label="应发送人数">{record.recipientCount}</Descriptions.Item>
          <Descriptions.Item label="送达人数">{record.deliveredCount}</Descriptions.Item>
          <Descriptions.Item label="送达率">
            <Progress percent={deliveryRate} size="small" />
          </Descriptions.Item>
          <Descriptions.Item label="阅读率">
            <Progress percent={readRate} size="small" strokeColor="#16a34a" />
          </Descriptions.Item>
          <Descriptions.Item label="跳转链接" span={2}>{record.linkUrl || "-"}</Descriptions.Item>
          <Descriptions.Item label="消息内容" span={2}>
            <div className="whitespace-pre-wrap leading-6">{record.content}</div>
          </Descriptions.Item>
        </Descriptions>
      ) : null}
    </Modal>
  );
}

export default NotificationDetailModal;
