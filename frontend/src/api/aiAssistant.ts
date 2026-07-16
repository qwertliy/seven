import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type AiIntentItem = {
  id: number;
  intentCode: string;
  intentName: string;
  applicableLine: "TOC" | "TOB" | "BOTH";
  riskLevel: "LOW" | "MEDIUM" | "HIGH";
  requiresConfirmation: boolean;
  forceEscalate: boolean;
  autoThreshold: number;
  humanThreshold: number;
  escalationGroup: string;
  boundActions: string[];
  knowledgeScopes: string[];
  enabled: boolean;
  sortOrder: number;
  remark?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
};

export type AiActionItem = {
  id: number;
  actionCode: string;
  actionName: string;
  targetType: string;
  actionType: "READ" | "DRAFT" | "WRITE" | "HIGH_RISK";
  riskLevel: "LOW" | "MEDIUM" | "HIGH";
  requiresConfirmation: boolean;
  directExecute: boolean;
  executionRole: string;
  endpoint?: string | null;
  enabled: boolean;
  sortOrder: number;
  remark?: string | null;
  updatedAt?: string | null;
};

export type AiKnowledgeSourceItem = {
  id: number;
  bizCategory: string;
  scopeDescription: string;
  isolationMode: string;
  hardRuleFirst: boolean;
  matchScoreThreshold: number;
  topK: number;
  escalationGroup: string;
  relatedIntents: string[];
  enabled: boolean;
  sortOrder: number;
  remark?: string | null;
  updatedAt?: string | null;
};

export type AiGlobalConfig = {
  autoThreshold: number;
  humanThreshold: number;
  matchScoreThreshold: number;
  topK: number;
  disclaimer: string;
};

export type AiAssistantOverview = {
  intentCount: number;
  configuredIntentCount: number;
  enabledIntentCount: number;
  enabledConfiguredIntentCount: number;
  forcedEscalationCount: number;
  actionCount: number;
  actionTypeCounts: Record<string, number>;
  knowledgeSourceCount: number;
  globalConfig: AiGlobalConfig;
};

export type AiIntentPayload = Omit<AiIntentItem, "id" | "createdAt" | "updatedAt">;
export type AiActionPayload = Omit<AiActionItem, "id" | "actionCode" | "sortOrder" | "updatedAt">;
export type AiKnowledgeSourcePayload = Omit<AiKnowledgeSourceItem, "id" | "bizCategory" | "sortOrder" | "updatedAt">;

/** 获取 AI 助理配置统计。 */
export async function fetchAiAssistantOverview() {
  const response = await apiClient.get<ApiResponse<AiAssistantOverview>>("/api/admin/ai-assistant/config/overview");
  return response.data.data;
}

/** 分页查询 AI 意图配置。 */
export async function fetchAiIntents(params: {
  keyword?: string;
  applicableLine?: string;
  riskLevel?: string;
  enabled?: boolean;
  page: number;
  pageSize: number;
}) {
  const response = await apiClient.get<ApiResponse<{ items: AiIntentItem[]; page: number; pageSize: number; total: number }>>(
    "/api/admin/ai-assistant/config/intents",
    { params },
  );
  return response.data.data;
}

/** 获取 AI 动作白名单。 */
export async function fetchAiActions(params: { page: number; pageSize: number }) {
  const response = await apiClient.get<ApiResponse<{ items: AiActionItem[]; page: number; pageSize: number; total: number }>>(
    "/api/admin/ai-assistant/config/actions",
    { params },
  );
  return response.data.data;
}

/** 获取 AI 知识源范围配置。 */
export async function fetchAiKnowledgeSources(params: { page: number; pageSize: number }) {
  const response = await apiClient.get<ApiResponse<{ items: AiKnowledgeSourceItem[]; page: number; pageSize: number; total: number }>>(
    "/api/admin/ai-assistant/config/knowledge-sources",
    { params },
  );
  return response.data.data;
}

/** 新增 AI 意图配置。 */
export async function createAiIntent(payload: AiIntentPayload) {
  const response = await apiClient.post<ApiResponse<AiIntentItem>>("/api/admin/ai-assistant/config/intents", payload);
  return response.data.data;
}

/** 修改 AI 意图配置。 */
export async function updateAiIntent(id: number, payload: AiIntentPayload) {
  const response = await apiClient.put<ApiResponse<AiIntentItem>>(`/api/admin/ai-assistant/config/intents/${id}`, payload);
  return response.data.data;
}

/** 修改 AI 动作白名单配置。 */
export async function updateAiAction(id: number, payload: AiActionPayload) {
  const response = await apiClient.put<ApiResponse<AiActionItem>>(`/api/admin/ai-assistant/config/actions/${id}`, payload);
  return response.data.data;
}

/** 修改 AI 知识源配置。 */
export async function updateAiKnowledgeSource(id: number, payload: AiKnowledgeSourcePayload) {
  const response = await apiClient.put<ApiResponse<AiKnowledgeSourceItem>>(
    `/api/admin/ai-assistant/config/knowledge-sources/${id}`,
    payload,
  );
  return response.data.data;
}

/** 修改 AI 助理全局置信度阈值。 */
export async function updateAiGlobalConfig(payload: AiGlobalConfig) {
  const response = await apiClient.put<ApiResponse<AiGlobalConfig>>("/api/admin/ai-assistant/config/global", payload);
  return response.data.data;
}
