import { Alert, Button, Descriptions, Input, Modal, Tag } from "antd";
import { Bot, FileText, SlidersHorizontal, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { riskLevelText, type AiPendingAction } from "../../constants";

type ActionConfirmModalProps = {
  open: boolean;
  action?: AiPendingAction | null;
  onCancel: () => void;
  onPrimary: (action: AiPendingAction, remark: string) => void;
  onReject: (action: AiPendingAction, remark: string) => void;
  onTransfer: (action: AiPendingAction, remark: string) => void;
};

function riskColor(action?: AiPendingAction | null) {
  if (action?.riskLevel === "HIGH") {
    return "red";
  }
  if (action?.riskLevel === "LOW") {
    return "green";
  }
  return "gold";
}

/**
 * Render the AI action confirmation modal with action params, AI basis, and risk handling.
 */
function ActionConfirmModal({
  open,
  action,
  onCancel,
  onPrimary,
  onReject,
  onTransfer,
}: ActionConfirmModalProps) {
  const [remark, setRemark] = useState("");

  useEffect(() => {
    if (open) {
      setRemark("");
    }
  }, [open, action?.id]);

  const isHighRisk = action?.riskLevel === "HIGH";

  return (
    <Modal
      centered
      destroyOnHidden
      open={open}
      title={action ? `确认动作 · ${action.id}` : "确认动作"}
      width={720}
      okText={isHighRisk ? "发起审批" : "确认执行"}
      cancelText="取消"
      onCancel={onCancel}
      onOk={() => {
        if (action) {
          onPrimary(action, remark);
        }
      }}
      footer={(_, { OkBtn, CancelBtn }) => (
        <div className="flex flex-wrap justify-end gap-2">
          {action ? (
            <>
              <Button onClick={() => onReject(action, remark)}>
                驳回
              </Button>
              <Button onClick={() => onTransfer(action, remark)}>
                转人工
              </Button>
            </>
          ) : null}
          <CancelBtn />
          <OkBtn />
        </div>
      )}
    >
      {action ? (
        <div className="space-y-3">
          <section className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-slate-500">
              <Zap size={14} />
              动作概要
            </div>
            <Descriptions size="small" column={{ xs: 1, sm: 2 }} labelStyle={{ color: "#94a3b8" }}>
              <Descriptions.Item label="动作类型">{action.actionName}</Descriptions.Item>
              <Descriptions.Item label="动作码">
                <span className="font-mono text-xs">{action.actionCode}</span>
              </Descriptions.Item>
              <Descriptions.Item label="目标对象">{action.targetTitle}</Descriptions.Item>
              <Descriptions.Item label="风险等级">
                <Tag color={riskColor(action)}>{riskLevelText[action.riskLevel]}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label="发起来源">{action.sourceLabel} AI</Descriptions.Item>
              <Descriptions.Item label="执行状态">
                <Tag color="gold">draft · 待确认</Tag>
              </Descriptions.Item>
            </Descriptions>
          </section>

          <section className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-slate-500">
              <SlidersHorizontal size={14} />
              动作入参（params）
            </div>
            <div className="divide-y divide-dashed divide-slate-200 text-xs">
              {action.params.map(([key, value]) => (
                <div key={key} className="grid grid-cols-[132px_1fr] gap-3 py-1.5">
                  <span className="font-mono text-slate-400">{key}</span>
                  <span className="text-slate-800">{value}</span>
                </div>
              ))}
            </div>
          </section>

          <section
            className={`rounded-lg border p-3 ${
              isHighRisk ? "border-red-100 bg-red-50" : "border-blue-100 bg-blue-50"
            }`}
          >
            <div
              className={`mb-2 flex items-center gap-2 text-xs font-semibold ${
                isHighRisk ? "text-red-600" : "text-blue-600"
              }`}
            >
              <Bot size={14} />
              AI 依据与建议
            </div>
            <div className="text-sm leading-6 text-slate-700">{action.reason}</div>
            <div className="mt-2 rounded-md border border-slate-100 bg-white px-3 py-2 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1 font-semibold text-blue-600">
                <FileText size={13} />
                知识引用
              </span>
              ：{action.knowledgeReference}
            </div>
          </section>

          {isHighRisk ? (
            <Alert
              showIcon
              type="warning"
              message="该动作为高风险动作，AI 仅提供建议，不可直接落库；请核实底层凭证后发起审批，或转人工处理。"
            />
          ) : null}

          <div>
            <div className="mb-1 text-sm text-slate-600">确认备注</div>
            <Input.TextArea
              value={remark}
              rows={3}
              maxLength={200}
              showCount
              placeholder="确认前可微调入参或补充说明，采纳 AI 建议时可留空"
              onChange={(event) => setRemark(event.target.value)}
            />
          </div>
        </div>
      ) : null}
    </Modal>
  );
}

export default ActionConfirmModal;
