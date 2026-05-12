import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type OperationLogItem = {
  id: number;
  requestId: string;
  module?: string;
  moduleName?: string;
  action?: string;
  operationType?: string;
  content?: string;
  operatorId?: number;
  operatorName?: string;
  targetType?: string;
  targetId?: string;
  targetName?: string;
  targetLink?: string;
  targetDisplay?: string;
  requestMethod?: string;
  requestPath?: string;
  success?: boolean;
  statusCode?: number;
  resultCode?: string;
  resultMessage?: string;
  ip?: string;
  browserInfo?: string;
  userAgent?: string;
  systemInfo?: string;
  durationMs?: number;
  isSensitive?: boolean;
  source?: string;
  createdAt?: string;
  updatedAt?: string;
  requestParams?: unknown;
  diffData?: unknown;
  sensitiveHidden?: boolean;
};

export type OperationLogListResponse = {
  items: OperationLogItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type OperationLogStats = {
  todayOperationCount: number;
  loginCount: number;
  sensitiveOperationCount: number;
  failedOperationCount: number;
};

export type OperationLogQuery = {
  keyword?: string;
  operationType?: string;
  module?: string;
  operatorId?: number;
  targetType?: string;
  targetId?: string;
  success?: boolean;
  isSensitive?: boolean;
  createdFrom?: string;
  createdTo?: string;
  page?: number;
  pageSize?: number;
};

function cleanParams(params: OperationLogQuery) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== "")
  );
}

export async function fetchOperationLogs(params: OperationLogQuery) {
  const response = await apiClient.get<ApiResponse<OperationLogListResponse>>(
    "/api/admin/system/operation-logs",
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchOperationLogStats() {
  const response = await apiClient.get<ApiResponse<OperationLogStats>>(
    "/api/admin/system/operation-logs/stats"
  );
  return response.data.data;
}

export async function fetchOperationLogDetail(id: number) {
  const response = await apiClient.get<ApiResponse<OperationLogItem>>(
    `/api/admin/system/operation-logs/${id}`
  );
  return response.data.data;
}

export async function fetchTargetOperationLogs(params: {
  targetType: string;
  targetId: string | number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<OperationLogListResponse>>(
    "/api/admin/system/operation-logs/by-target",
    { params }
  );
  return response.data.data;
}
