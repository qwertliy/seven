import { Button, Tag, type TableColumnsType } from "antd";
import { Eye } from "lucide-react";
import PermissionControl from "@/components/auth/PermissionControl";
import { formatDateTime } from "@/utils/date";
import {
  categoryIconMap,
  type AiRequestItem,
  type AiRequestStatus,
} from "./data";
import {
  ConfidenceCell,
  InitiatorCell,
  OwnerCell,
  StatusTag,
} from "./components";
import type { KnowledgeSourceItem } from "./types";

type RequestColumnActions = {
  onOpenProcess: (record: AiRequestItem) => void;
  onOpenRecordDetail: (record: AiRequestItem) => void;
};

type DetailColumnActions = {
  onOpenProcess: (record: AiRequestItem) => void;
  onQuickAction: (record: AiRequestItem, action: string) => void;
};

/** 创建 AI 请求主列表列定义。 */
export function createRequestColumns({
  onOpenProcess,
  onOpenRecordDetail,
}: RequestColumnActions): TableColumnsType<AiRequestItem> {
  return [
    { title: "请求编号", dataIndex: "id", width: 150 },
    {
      title: "类型 / 来源",
      dataIndex: "type",
      width: 150,
      render: (value: AiRequestItem["type"], record) => (
        <div className="flex flex-col items-start gap-1">
          <Tag className="ai-request-type-tag" icon={categoryIconMap[value]}>
            {value}
          </Tag>
          <Tag color={record.source === "老师端" ? "blue" : "purple"}>
            {record.source}
          </Tag>
        </div>
      ),
    },
    {
      title: "发起人",
      dataIndex: "initiator",
      width: 150,
      render: (_value, record) => <InitiatorCell record={record} />,
    },
    {
      title: "请求摘要",
      dataIndex: "summary",
      width: 250,
      render: (value: string, record) => (
        <div className="whitespace-normal leading-5">
          <div className="font-medium text-slate-900">{value}</div>
          <div className="mt-1 text-xs text-slate-400">{record.relatedObject}</div>
        </div>
      ),
    },
    {
      title: "AI 理解与建议",
      dataIndex: "aiSuggestion",
      width: 340,
      render: (value: string, record) => (
        <div className="whitespace-normal leading-5 text-slate-700">
          <span
            className={
              record.confidence < 60
                ? "font-semibold text-red-500"
                : "font-semibold text-blue-600"
            }
          >
            {record.confidence < 60 ? "低置信：" : "建议："}
          </span>
          {value}
        </div>
      ),
    },
    {
      title: "AI 置信度",
      dataIndex: "confidence",
      width: 150,
      render: (value: number) => <ConfidenceCell confidence={value} />,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (status: AiRequestStatus) => <StatusTag status={status} />,
    },
    {
      title: "负责人",
      dataIndex: "owner",
      width: 150,
      render: (value: string) => <OwnerCell owner={value} />,
    },
    {
      title: "操作",
      key: "actions",
      width: 130,
      fixed: "right",
      render: (_value, record) => (
        <div className="prototype-table-actions ai-request-action-stack">
          <PermissionControl permission="ai-assistant:request-queue:process">
            {record.status === "DONE" ? null : (
              <Button
                size="small"
                color="primary"
                variant="filled"
                onClick={() => onOpenProcess(record)}
              >
                处理
              </Button>
            )}
          </PermissionControl>
          <PermissionControl permission="ai-assistant:request-queue:view">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={record.status === "DONE" ? <Eye size={14} /> : undefined}
              onClick={() => onOpenRecordDetail(record)}
            >
              {record.status === "DONE" ? "查看" : "详情"}
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];
}

/** 创建 AI 助理明细弹窗列表列定义。 */
export function createDetailColumns({
  onOpenProcess,
  onQuickAction,
}: DetailColumnActions): TableColumnsType<AiRequestItem> {
  return [
    { title: "编号", dataIndex: "id", width: 150 },
    {
      title: "内容摘要",
      dataIndex: "summary",
      width: 300,
      render: (value: string, record) => (
        <div className="whitespace-normal leading-5">
          <div className="font-medium text-slate-900">{record.type}</div>
          <div className="text-slate-600">{value}</div>
        </div>
      ),
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 110,
      render: (status: AiRequestStatus) => <StatusTag status={status} />,
    },
    {
      title: "发起人",
      dataIndex: "initiator",
      width: 150,
      render: (_value, record) => <InitiatorCell record={record} />,
    },
    {
      title: "AI 置信度",
      dataIndex: "confidence",
      width: 150,
      render: (value: number) => <ConfidenceCell confidence={value} />,
    },
    {
      title: "负责人",
      dataIndex: "owner",
      width: 140,
      render: (value: string) => <OwnerCell owner={value} />,
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 170,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 210,
      fixed: "right",
      render: (_value, record) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="ai-assistant:request-queue:process">
            <Button
              size="small"
              color="primary"
              variant="filled"
              onClick={() => onOpenProcess(record)}
            >
              采纳
            </Button>
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => onQuickAction(record, "转人工处理")}
            >
              转人工
            </Button>
            <Button
              size="small"
              color="danger"
              variant="filled"
              onClick={() => onQuickAction(record, "拒绝 AI 建议")}
            >
              拒绝
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];
}

/** 创建知识源配置弹窗列定义。 */
export function createKnowledgeColumns(): TableColumnsType<KnowledgeSourceItem> {
  return [
    { title: "知识源", dataIndex: "name", width: 260 },
    { title: "分类", dataIndex: "category", width: 120 },
    { title: "命中次数", dataIndex: "hitCount", width: 100 },
    { title: "人工复核阈值", dataIndex: "confidenceFloor", width: 120 },
    {
      title: "最近更新",
      dataIndex: "updatedAt",
      width: 170,
      render: formatDateTime,
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: KnowledgeSourceItem["status"]) => (
        <Tag color={value === "ENABLED" ? "green" : "gold"}>
          {value === "ENABLED" ? "已启用" : "需复核"}
        </Tag>
      ),
    },
  ];
}
