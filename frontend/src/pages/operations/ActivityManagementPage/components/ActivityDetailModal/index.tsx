import { Descriptions, Modal, Tag } from "antd";
import { formatPrintDateTimeMinute } from "@/utils/date";
import {
  activityStatusColor,
  activityStatusText,
  activityTypeText,
  type ActivityItem,
  type ActivityStatus,
} from "../../constants";

type ActivityDetailModalProps = {
  open: boolean;
  record?: ActivityItem | null;
  status?: ActivityStatus;
  mode: "detail" | "data";
  onCancel: () => void;
};

/** Render activity base details or read-only data metrics. */
function ActivityDetailModal({ open, record, status, mode, onCancel }: ActivityDetailModalProps) {
  return (
    <Modal
      title={mode === "data" ? "活动数据" : "活动详情"}
      open={open}
      width={760}
      footer={null}
      destroyOnHidden
      onCancel={onCancel}
    >
      {record ? (
        <Descriptions bordered column={2} size="small">
          <Descriptions.Item label="活动编码">{record.activityCode}</Descriptions.Item>
          <Descriptions.Item label="活动名称">{record.activityName}</Descriptions.Item>
          <Descriptions.Item label="活动类型">{activityTypeText[record.activityType]}</Descriptions.Item>
          <Descriptions.Item label="活动状态">
            {status ? <Tag color={activityStatusColor[status]}>{activityStatusText[status]}</Tag> : "-"}
          </Descriptions.Item>
          <Descriptions.Item label="是否启用">{record.enabled ? "启用" : "停用"}</Descriptions.Item>
          <Descriptions.Item label="创建时间">{formatPrintDateTimeMinute(record.createdAt)}</Descriptions.Item>
          <Descriptions.Item label="开始时间">{formatPrintDateTimeMinute(record.startAt)}</Descriptions.Item>
          <Descriptions.Item label="结束时间">{formatPrintDateTimeMinute(record.endAt)}</Descriptions.Item>
          <Descriptions.Item label="参与人次">{record.participantCount.toLocaleString()}</Descriptions.Item>
          <Descriptions.Item label="转化金额">¥{record.conversionAmount.toLocaleString()}</Descriptions.Item>
          {mode === "detail" ? (
            <>
              <Descriptions.Item label="活动规则" span={2}>
                <pre className="m-0 whitespace-pre-wrap break-all rounded bg-slate-50 p-3 text-xs">
                  {record.ruleConfig || "-"}
                </pre>
              </Descriptions.Item>
              <Descriptions.Item label="活动描述" span={2}>
                {record.description || "-"}
              </Descriptions.Item>
            </>
          ) : null}
        </Descriptions>
      ) : null}
    </Modal>
  );
}

export default ActivityDetailModal;
