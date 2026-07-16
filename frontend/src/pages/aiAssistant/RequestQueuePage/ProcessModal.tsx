import { Button, Input, Modal, Tag } from "antd";
import Select from "@/components/Select";
import type { AiRequestItem } from "./data";
import type { ProcessMode } from "./types";

type OwnerOption = {
  label: string;
  value: string;
};

type ProcessModalProps = {
  record: AiRequestItem | null;
  owner: string;
  remark: string;
  ownerOptions: OwnerOption[];
  onOwnerChange: (owner: string) => void;
  onRemarkChange: (remark: string) => void;
  onApply: (mode: ProcessMode) => void;
  onClose: () => void;
};

/** 渲染 AI 请求人工处理弹窗。 */
function ProcessModal({
  record,
  owner,
  remark,
  ownerOptions,
  onOwnerChange,
  onRemarkChange,
  onApply,
  onClose,
}: ProcessModalProps) {
  return (
    <Modal
      open={Boolean(record)}
      title={record ? `处理 AI 请求 · ${record.id}` : "处理 AI 请求"}
      width={760}
      destroyOnClose
      footer={
        <>
          <Button color="danger" variant="filled" onClick={() => onApply("reject")}>
            驳回建议
          </Button>
          <Button onClick={() => onApply("manual")}>转人工</Button>
          <Button type="primary" onClick={() => onApply("execute")}>
            采纳并执行
          </Button>
        </>
      }
      onCancel={onClose}
    >
      {record ? (
        <div className="space-y-4">
          <div className="ai-request-process-box">
            <strong>AI 理解：</strong>
            {record.aiSuggestion}
            <br />
            <strong>风险判断：</strong>
            {record.confidence < 60
              ? "高风险，必须转人工复核，不允许直接自动落库。"
              : "可由负责人确认后执行受控动作。"}
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="prototype-filter-label">请求类型</label>
              <Input value={record.type} readOnly />
            </div>
            <div>
              <label className="prototype-filter-label">负责人</label>
              <Select
                allowClear
                placeholder="请选择负责人"
                value={owner || undefined}
                options={ownerOptions.filter((item) => item.value !== "AI 自动")}
                onChange={(value) => onOwnerChange(value || "")}
              />
            </div>
            <div className="md:col-span-2">
              <label className="prototype-filter-label">处理备注</label>
              <Input.TextArea
                value={remark}
                rows={4}
                placeholder="补充处理说明、与学员沟通要点、驳回原因等"
                onChange={(event) => onRemarkChange(event.target.value)}
              />
            </div>
          </div>
          <div className="ai-request-action-card">
            <div className="flex items-start justify-between gap-3">
              <div>
                <strong>建议动作：{record.confidence < 60 ? "转人工复核" : "执行 AI 建议"}</strong>
                <p>
                  目标对象：{record.relatedObject}；执行前保留操作日志、业务对象、中文操作内容和变更摘要。
                </p>
              </div>
              <Tag color={record.confidence < 60 ? "red" : "green"}>
                风险：{record.confidence < 60 ? "高" : "中低"}
              </Tag>
            </div>
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

export default ProcessModal;
