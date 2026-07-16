import { Progress, Tag } from "antd";
import { Bot, UserRoundCheck } from "lucide-react";
import StudentProfilePopover from "@/components/StudentProfilePopover";
import UserProfilePopover from "@/components/UserProfilePopover";
import { statusLabelMap, type AiRequestItem, type AiRequestStatus } from "./data";
import { getConfidenceStatus, getStatusColor, isStudentRequest } from "./helpers";
import type { ChatMessage } from "./types";

/** 渲染请求发起人单元格，统一复用学员和后台用户 Popover。 */
export function InitiatorCell({ record }: { record: AiRequestItem }) {
  if (isStudentRequest(record)) {
    return (
      <StudentProfilePopover
        name={record.initiator}
        phone={record.phone}
        hideOrderRecords
      />
    );
  }

  if (record.initiatorRole === "ADMIN" || record.initiatorRole === "TEACHER") {
    return <UserProfilePopover name={record.initiator} />;
  }

  return <span className="text-slate-500">{record.initiator}</span>;
}

/** 渲染请求负责人单元格。 */
export function OwnerCell({ owner }: { owner: string }) {
  if (owner === "未分配") {
    return <span className="text-slate-400">未分配</span>;
  }

  if (owner === "AI 自动") {
    return <span className="font-medium text-slate-600">AI 自动</span>;
  }

  return <UserProfilePopover name={owner} compact />;
}

/** 渲染 AI 置信度进度条。 */
export function ConfidenceCell({ confidence }: { confidence: number }) {
  return (
    <div className="ai-request-confidence">
      <Progress
        percent={confidence}
        size="small"
        status={getConfidenceStatus(confidence)}
        showInfo={false}
      />
      <span className={confidence < 60 ? "text-red-500" : "text-emerald-600"}>
        {confidence}%
      </span>
    </div>
  );
}

/** 渲染 AI 请求状态标签。 */
export function StatusTag({ status }: { status: AiRequestStatus }) {
  return <Tag color={getStatusColor(status)}>{statusLabelMap[status]}</Tag>;
}

/** 渲染右下角 AI 助理对话气泡。 */
export function ChatBubble({ message: item }: { message: ChatMessage }) {
  return (
    <div className={`ai-assistant-message ${item.role === "user" ? "is-user" : ""}`}>
      <span className="ai-assistant-message-avatar">
        {item.role === "user" ? <UserRoundCheck size={14} /> : <Bot size={14} />}
      </span>
      <div className="ai-assistant-bubble">
        {item.thinking ? (
          <span className="ai-assistant-thinking">
            <i />
            <i />
            <i />
            正在思考...
          </span>
        ) : (
          item.content
        )}
      </div>
    </div>
  );
}
