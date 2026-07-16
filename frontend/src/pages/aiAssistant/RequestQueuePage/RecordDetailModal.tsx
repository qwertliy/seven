import { Button, Descriptions, Modal } from "antd";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import type { AiRequestItem } from "./data";
import {
  ConfidenceCell,
  InitiatorCell,
  OwnerCell,
  StatusTag,
} from "./components";

type RecordDetailModalProps = {
  record: AiRequestItem | null;
  onClose: () => void;
  onOpenProcess: (record: AiRequestItem) => void;
};

/** 渲染单条 AI 请求详情弹窗。 */
function RecordDetailModal({ record, onClose, onOpenProcess }: RecordDetailModalProps) {
  return (
    <Modal
      open={Boolean(record)}
      title="AI请求详情"
      width={880}
      destroyOnClose
      footer={
        <>
          <Button onClick={onClose}>关闭</Button>
          {record && record.status !== "DONE" ? (
            <PermissionControl permission="ai-assistant:request-queue:process">
              <Button
                type="primary"
                onClick={() => {
                  onOpenProcess(record);
                  onClose();
                }}
              >
                进入处理
              </Button>
            </PermissionControl>
          ) : null}
        </>
      }
      onCancel={onClose}
    >
      {record ? (
        <div className="space-y-4">
          <Descriptions bordered size="small" column={{ xs: 1, md: 2 }}>
            <Descriptions.Item label="请求编号">{record.id}</Descriptions.Item>
            <Descriptions.Item label="请求类型">{record.type}</Descriptions.Item>
            <Descriptions.Item label="来源渠道">{record.source}</Descriptions.Item>
            <Descriptions.Item label="当前状态">
              <StatusTag status={record.status} />
            </Descriptions.Item>
            <Descriptions.Item label="发起人">
              <InitiatorCell record={record} />
            </Descriptions.Item>
            <Descriptions.Item label="负责人">
              <OwnerCell owner={record.owner} />
            </Descriptions.Item>
            <Descriptions.Item label="创建时间">
              {formatDateTime(record.createdAt)}
            </Descriptions.Item>
            <Descriptions.Item label="AI 置信度">
              <ConfidenceCell confidence={record.confidence} />
            </Descriptions.Item>
            <Descriptions.Item label="业务对象" span={2}>
              {record.relatedObject}
            </Descriptions.Item>
            <Descriptions.Item label="请求描述" span={2}>
              {record.summary}
            </Descriptions.Item>
          </Descriptions>

          <div className="ai-request-detail-panels">
            <section>
              <h4>AI 建议</h4>
              <p>{record.aiSuggestion}</p>
            </section>
            <section>
              <h4>处理时间线</h4>
              <p>
                {formatDateTime(record.createdAt)} 创建请求
                <br />
                AI 已完成意图识别与置信度评估
                <br />
                等待负责人确认动作或转人工处理
              </p>
            </section>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

export default RecordDetailModal;
