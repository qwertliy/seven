import { apiClient } from "./client";
import { notifyBadgeCountsRefresh } from "./badgeCounts";

export const APPROVAL_TODO_BADGE_REFRESH_EVENT = "approval-todo-badge-refresh";

const publicApiBaseURL =
  typeof import.meta.env.VITE_API_BASE_URL === "string"
    ? import.meta.env.VITE_API_BASE_URL.trim().replace(/\/$/, "")
    : "";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type ApprovalDefinitionItem = {
  id: number;
  code: string;
  name: string;
  bizType: string;
  bizTypeLabel?: string;
  category: string;
  status: string;
  currentVersionId?: number;
  currentVersionNo?: number;
  feishuApprovalCode?: string;
  description?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ApprovalDefinitionVersionItem = {
  id: number;
  definitionId: number;
  versionNo: number;
  status: string;
  dslJson: Record<string, unknown>;
  variablesSchema: Array<Record<string, unknown>>;
  publishedAt?: string;
  publishedBy?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ApprovalTriggerItem = {
  id: number;
  definitionId: number;
  triggerType: string;
  triggerAction?: string;
  triggerStatusFrom?: string;
  triggerStatusTo?: string;
  conditionGroup?: Record<string, unknown>;
  enabled: boolean;
  sort: number;
  remark?: string;
};

export type ApprovalTaskItem = {
  id: number;
  instanceId: number;
  nodeKey: string;
  nodeName: string;
  assigneeType: string;
  assigneeId?: number;
  assigneeName?: string;
  assigneeAvatar?: string;
  status: string;
  sequenceNo: number;
  transferFromUserId?: number;
  actionComment?: string;
  actedAt?: string;
  createdAt?: string;
  updatedAt?: string;
  previewOnly?: boolean;
  instance?: ApprovalInstanceItem;
};

export type ApprovalTaskBizTypeStat = {
  bizType: string;
  bizTypeLabel: string;
  count: number;
};

export type ApprovalTaskListResponse = {
  items: ApprovalTaskItem[];
  total: number;
  page: number;
  pageSize: number;
  bizTypeStats: ApprovalTaskBizTypeStat[];
};

export type ApprovalCcItem = {
  id: number;
  status: string;
  readAt?: string;
  userId?: number;
  userName?: string;
  instance?: ApprovalInstanceItem;
};

export type ApprovalInstanceItem = {
  id: number;
  instanceNo: string;
  definitionId: number;
  versionId: number;
  bizType: string;
  bizTypeLabel?: string;
  bizId: number;
  bizCode?: string;
  title: string;
  status: string;
  currentNodeKey?: string;
  currentNodeName?: string;
  applicantId: number;
  applicantName?: string;
  applicantAvatar?: string;
  applicantDepartmentId?: number;
  applicantDepartmentName?: string;
  submitSource: string;
  submitSourceLabel?: string;
  snapshotJson: Record<string, unknown>;
  variablesJson: Record<string, unknown>;
  latestAction?: string;
  latestActionLabel?: string;
  latestActionAt?: string;
  submittedAt?: string;
  finishedAt?: string;
  feishuApprovalCode?: string;
  feishuInstanceCode?: string;
  feishuInstanceLink?: string;
  todoCount?: number;
  createdAt?: string;
  updatedAt?: string;
};

export type ApprovalTimelineItem = {
  id: number;
  taskId?: number;
  instanceId: number;
  instanceNo: string;
  action: string;
  actionLabel?: string;
  operatorId?: number;
  operatorName?: string;
  fromStatus?: string;
  toStatus?: string;
  comment?: string;
  extraJson?: Record<string, unknown>;
  createdAt?: string;
};

export type ApprovalHistoryItem = ApprovalInstanceItem;

export type PublicFeishuApprovalAction = {
  taskId: number;
  nodeName?: string;
  actionToken: string;
};

export type PublicFeishuApprovalDetail = {
  instance: ApprovalInstanceItem;
  tasks: ApprovalTaskItem[];
  logs: ApprovalTimelineItem[];
  ccRecords: ApprovalCcItem[];
  currentAction?: PublicFeishuApprovalAction | null;
};

export type ApprovalDefinitionListResponse = {
  items: ApprovalDefinitionItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type ApprovalInstanceListResponse = {
  items: ApprovalInstanceItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type ApprovalInstanceStats = {
  total: number;
  runningCount: number;
  approvedCount: number;
  rejectedCount: number;
  canceledCount: number;
};

export type ApprovalDefinitionFormPayload = {
  code: string;
  name: string;
  bizType: string;
  category: string;
  description?: string;
};

export type ApprovalDefinitionUpdatePayload = {
  name: string;
  category: string;
  status: string;
  description?: string;
};

export type ApprovalTriggerPayload = {
  triggerType: string;
  triggerAction?: string;
  triggerStatusFrom?: string;
  triggerStatusTo?: string;
  conditionGroup?: Record<string, unknown>;
  enabled: boolean;
  sort: number;
  remark?: string;
};

export type SaveApprovalDslPayload = {
  dslJson: Record<string, unknown>;
  variablesSchema: Array<Record<string, unknown>>;
  remark?: string;
};

function buildPublicApiUrl(path: string) {
  return `${publicApiBaseURL}${path}`;
}

async function readPublicJsonResponse<T>(response: Response): Promise<T> {
  const payload = await response.json().catch(() => null) as ApiResponse<T> | { message?: string } | null;
  if (!response.ok || !payload || (payload as ApiResponse<T>).code !== "SUCCESS") {
    const message = payload?.message || "请求失败，请稍后重试";
    throw new Error(message);
  }
  return (payload as ApiResponse<T>).data;
}

export async function fetchApprovalDefinitions(params?: {
  keyword?: string;
  bizType?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ApprovalDefinitionListResponse>>(
    "/api/admin/approval/definitions",
    { params },
  );
  return response.data.data;
}

export async function createApprovalDefinition(payload: ApprovalDefinitionFormPayload) {
  const response = await apiClient.post<ApiResponse<{
    definition: ApprovalDefinitionItem;
    currentVersion?: ApprovalDefinitionVersionItem;
    draftVersion?: ApprovalDefinitionVersionItem;
    triggers: ApprovalTriggerItem[];
  }>>("/api/admin/approval/definitions", payload);
  return response.data.data;
}

export async function updateApprovalDefinition(
  definitionId: number,
  payload: ApprovalDefinitionUpdatePayload,
) {
  const response = await apiClient.put<ApiResponse<{
    definition: ApprovalDefinitionItem;
    currentVersion?: ApprovalDefinitionVersionItem;
    draftVersion?: ApprovalDefinitionVersionItem;
    triggers: ApprovalTriggerItem[];
  }>>(`/api/admin/approval/definitions/${definitionId}`, payload);
  return response.data.data;
}

export async function fetchApprovalDefinitionDetail(definitionId: number) {
  const response = await apiClient.get<ApiResponse<{
    definition: ApprovalDefinitionItem;
    currentVersion?: ApprovalDefinitionVersionItem;
    draftVersion?: ApprovalDefinitionVersionItem;
    triggers: ApprovalTriggerItem[];
  }>>(`/api/admin/approval/definitions/${definitionId}`);
  return response.data.data;
}

export async function fetchApprovalDefinitionVersions(definitionId: number) {
  const response = await apiClient.get<ApiResponse<ApprovalDefinitionVersionItem[]>>(
    `/api/admin/approval/definitions/${definitionId}/versions`,
  );
  return response.data.data;
}

export async function createApprovalDefinitionVersion(
  definitionId: number,
  remark?: string,
) {
  const response = await apiClient.post<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/versions`,
    { remark },
  );
  return response.data.data;
}

export async function saveApprovalDefinitionDsl(
  definitionId: number,
  versionId: number,
  payload: SaveApprovalDslPayload,
) {
  const response = await apiClient.put<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/versions/${versionId}/dsl`,
    payload,
  );
  return response.data.data;
}

export async function saveApprovalDefinitionDraft(
  definitionId: number,
  payload: SaveApprovalDslPayload,
) {
  const response = await apiClient.put<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/draft`,
    payload,
  );
  return response.data.data;
}

export async function publishApprovalDefinitionVersion(
  definitionId: number,
  versionId: number,
  remark?: string,
) {
  const response = await apiClient.post<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/versions/${versionId}/publish`,
    { remark },
  );
  return response.data.data;
}

export async function publishApprovalDefinitionDraft(
  definitionId: number,
  remark?: string,
) {
  const response = await apiClient.post<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/draft/publish`,
    { remark },
  );
  return response.data.data;
}

export async function disableApprovalDefinitionVersion(
  definitionId: number,
  versionId: number,
) {
  const response = await apiClient.post<ApiResponse<ApprovalDefinitionVersionItem>>(
    `/api/admin/approval/definitions/${definitionId}/versions/${versionId}/disable`,
  );
  return response.data.data;
}

export async function fetchApprovalTriggers(definitionId: number) {
  const response = await apiClient.get<ApiResponse<ApprovalTriggerItem[]>>(
    `/api/admin/approval/definitions/${definitionId}/triggers`,
  );
  return response.data.data;
}

export async function createApprovalTrigger(
  definitionId: number,
  payload: ApprovalTriggerPayload,
) {
  const response = await apiClient.post<ApiResponse<ApprovalTriggerItem>>(
    `/api/admin/approval/definitions/${definitionId}/triggers`,
    payload,
  );
  return response.data.data;
}

export async function updateApprovalTrigger(
  triggerId: number,
  payload: ApprovalTriggerPayload,
) {
  const response = await apiClient.put<ApiResponse<ApprovalTriggerItem>>(
    `/api/admin/approval/triggers/${triggerId}`,
    payload,
  );
  return response.data.data;
}

export async function deleteApprovalTrigger(triggerId: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/approval/triggers/${triggerId}`,
  );
  return response.data.data;
}

export async function fetchApprovalInstances(params?: {
  bizType?: string;
  status?: string;
  applicantId?: number;
  keyword?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ApprovalInstanceListResponse>>(
    "/api/admin/approval/instances",
    { params },
  );
  return response.data.data;
}

export async function fetchApprovalInstanceStats() {
  const response = await apiClient.get<ApiResponse<ApprovalInstanceStats>>(
    "/api/admin/approval/instances/stats",
  );
  return response.data.data;
}

export async function fetchApprovalInstanceDetail(instanceId: number) {
  const response = await apiClient.get<ApiResponse<{
    instance: ApprovalInstanceItem;
    tasks: ApprovalTaskItem[];
    logs: ApprovalTimelineItem[];
    ccRecords: ApprovalCcItem[];
  }>>(`/api/admin/approval/instances/${instanceId}`);
  return response.data.data;
}

export async function fetchPublicFeishuApprovalDetail(token: string) {
  const params = new URLSearchParams({ token });
  const response = await fetch(
    buildPublicApiUrl(`/api/public/approval/feishu/detail?${params.toString()}`),
    { headers: { Accept: "application/json" } },
  );
  return readPublicJsonResponse<PublicFeishuApprovalDetail>(response);
}

export async function submitPublicFeishuApprovalAction(payload: {
  token: string;
  action: "APPROVE" | "REJECT";
  comment?: string;
}) {
  const response = await fetch(
    buildPublicApiUrl("/api/public/approval/feishu/action"),
    {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
  return readPublicJsonResponse<{
    taskId: number;
    status: string;
    actedAt?: string;
  }>(response);
}

export async function cancelApprovalInstance(instanceId: number, comment: string) {
  const response = await apiClient.post<ApiResponse<ApprovalInstanceItem>>(
    `/api/admin/approval/instances/${instanceId}/cancel`,
    { comment },
  );
  return response.data.data;
}

export async function fetchApprovalTodoTasks(params?: {
  bizType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ApprovalTaskListResponse>>(
    "/api/admin/approval/tasks/todo",
    { params },
  );
  return response.data.data;
}

export async function fetchApprovalTodoCount() {
  const response = await apiClient.get<ApiResponse<{
    approvalTodoCount: number;
    financeRefundPendingCount: number;
    supplierRefundReceivablePendingCount: number;
    unreadNotificationCount: number;
  }>>("/api/admin/badge-counts");
  return { count: response.data.data.approvalTodoCount };
}

export function notifyApprovalTodoBadgeRefresh() {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent(APPROVAL_TODO_BADGE_REFRESH_EVENT));
  notifyBadgeCountsRefresh();
}

export async function fetchApprovalDoneTasks(params?: {
  bizType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ApprovalTaskListResponse>>(
    "/api/admin/approval/tasks/done",
    { params },
  );
  return response.data.data;
}

export async function fetchApprovalCcTasks() {
  const response = await apiClient.get<ApiResponse<ApprovalCcItem[]>>(
    "/api/admin/approval/tasks/cc",
  );
  return response.data.data;
}

export async function markApprovalCcTaskRead(ccRecordId: number) {
  const response = await apiClient.post<ApiResponse<{
    id: number;
    status: string;
    readAt?: string;
  }>>(`/api/admin/approval/tasks/cc/${ccRecordId}/read`);
  return response.data.data;
}

export async function markAllApprovalCcTasksRead() {
  const response = await apiClient.post<ApiResponse<{ updatedCount: number }>>(
    "/api/admin/approval/tasks/cc/read-all",
  );
  return response.data.data;
}

export async function approveApprovalTask(taskId: number, comment?: string) {
  const response = await apiClient.post<ApiResponse<ApprovalTaskItem>>(
    `/api/admin/approval/tasks/${taskId}/approve`,
    { comment },
  );
  return response.data.data;
}

export async function batchApproveApprovalTasks(payload: {
  taskIds: number[];
  comment?: string;
}) {
  const response = await apiClient.post<ApiResponse<{
    successCount: number;
    failedCount: number;
    items: Array<{
      id: number;
      instanceId: number;
      nodeName: string;
      status: string;
    }>;
    failures: Array<{
      taskId: number;
      code: string;
      message: string;
    }>;
  }>>("/api/admin/approval/tasks/batch-approve", {
    taskIds: payload.taskIds,
    comment: payload.comment,
  });
  return response.data.data;
}

export async function batchRejectApprovalTasks(payload: {
  taskIds: number[];
  comment?: string;
}) {
  const response = await apiClient.post<ApiResponse<{
    successCount: number;
    failedCount: number;
    items: Array<{
      id: number;
      instanceId: number;
      nodeName: string;
      status: string;
    }>;
    failures: Array<{
      taskId: number;
      code: string;
      message: string;
    }>;
  }>>("/api/admin/approval/tasks/batch-reject", {
    taskIds: payload.taskIds,
    comment: payload.comment,
  });
  return response.data.data;
}

export async function rejectApprovalTask(taskId: number, comment?: string) {
  const response = await apiClient.post<ApiResponse<ApprovalTaskItem>>(
    `/api/admin/approval/tasks/${taskId}/reject`,
    { comment },
  );
  return response.data.data;
}

export async function transferApprovalTask(
  taskId: number,
  targetUserId: number,
  comment?: string,
) {
  const response = await apiClient.post<ApiResponse<ApprovalTaskItem>>(
    `/api/admin/approval/tasks/${taskId}/transfer`,
    { targetUserId, comment },
  );
  return response.data.data;
}

export async function submitBizApproval(
  bizType: string,
  bizId: number,
  payload?: { definitionCode?: string; comment?: string },
) {
  const response = await apiClient.post<ApiResponse<ApprovalInstanceItem>>(
    `/api/admin/approval/biz/${bizType}/${bizId}/submit`,
    payload ?? {},
  );
  return response.data.data;
}

export async function fetchBizApprovalSummary(bizType: string, bizId: number) {
  const response = await apiClient.get<ApiResponse<{
    hasApproval: boolean;
    instance?: ApprovalInstanceItem | null;
    latestTask?: ApprovalTaskItem | null;
  }>>(`/api/admin/approval/biz/${bizType}/${bizId}/summary`);
  return response.data.data;
}

export async function fetchBizApprovalTimeline(
  bizType: string,
  bizId: number,
  params?: { instanceId?: number },
) {
  const response = await apiClient.get<ApiResponse<ApprovalTimelineItem[]>>(
    `/api/admin/approval/biz/${bizType}/${bizId}/timeline`,
    { params },
  );
  return response.data.data;
}

export async function fetchBizApprovalHistory(bizType: string, bizId: number) {
  const response = await apiClient.get<ApiResponse<ApprovalHistoryItem[]>>(
    `/api/admin/approval/biz/${bizType}/${bizId}/history`,
  );
  return response.data.data;
}
