import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type ScheduledJobItem = {
  id: number;
  jobCode: string;
  jobName: string;
  category: string;
  categoryName?: string;
  handlerKey: string;
  handlerLabel?: string;
  scheduleType: string;
  intervalMinutes: number;
  lookbackMinutes: number;
  enabled: boolean;
  runningStatus: string;
  lastRunAt?: string | null;
  nextRunAt?: string | null;
  lastSuccessAt?: string | null;
  lastError?: string | null;
  lastRunStatus?: string | null;
  lastRunSummary?: Record<string, unknown>;
  lastRunSnapshot?: Record<string, unknown>;
  maxConcurrency: number;
  batchSize: number;
  retryCount: number;
  timeoutSeconds: number;
  settings?: Record<string, unknown>;
  status: string;
  createdAt?: string;
  updatedAt?: string;
  remark?: string | null;
};

export type ScheduledJobRunItem = {
  id: number;
  jobId: number;
  jobCode: string;
  jobName: string;
  handlerKey: string;
  triggerType: string;
  operatorId?: number | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  status: string;
  durationMs?: number;
  scannedCount?: number;
  queuedCount?: number;
  successCount?: number;
  failedCount?: number;
  errorMessage?: string | null;
  responseSummary?: Record<string, unknown>;
  responseSnapshot?: Record<string, unknown>;
  createdAt?: string;
};

export type ScheduledJobListResponse = {
  items: ScheduledJobItem[];
};

export type ScheduledJobRunListResponse = {
  items: ScheduledJobRunItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type ScheduledJobRunLogItem = {
  id: number;
  runId: number;
  jobId: number;
  stage: string;
  level: string;
  message: string;
  detail?: Record<string, unknown> | unknown[] | string | null;
  createdAt?: string;
};

export type ScheduledJobRunLogResponse = {
  items: ScheduledJobRunLogItem[];
};

export type ScheduledJobPayload = {
  jobCode?: string;
  jobName?: string;
  category?: string;
  handlerKey?: string;
  scheduleType?: string;
  intervalMinutes?: number;
  lookbackMinutes?: number;
  enabled?: boolean;
  nextRunAt?: string | null;
  maxConcurrency?: number;
  batchSize?: number;
  retryCount?: number;
  timeoutSeconds?: number;
  settings?: Record<string, unknown>;
  remark?: string | null;
};

function cleanParams(params: Record<string, unknown>) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== "")
  );
}

export async function fetchScheduledJobs(params: { category?: string; keyword?: string } = {}) {
  const response = await apiClient.get<ApiResponse<ScheduledJobListResponse>>(
    "/api/admin/system/scheduled-jobs",
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchScheduledJobDetail(jobId: number) {
  const response = await apiClient.get<ApiResponse<ScheduledJobItem>>(
    `/api/admin/system/scheduled-jobs/${jobId}`
  );
  return response.data.data;
}

export async function fetchScheduledJobRuns(
  jobId: number,
  params: { page?: number; pageSize?: number } = {}
) {
  const response = await apiClient.get<ApiResponse<ScheduledJobRunListResponse>>(
    `/api/admin/system/scheduled-jobs/${jobId}/runs`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchScheduledJobRunLogs(runId: number) {
  const response = await apiClient.get<ApiResponse<ScheduledJobRunLogResponse>>(
    `/api/admin/system/scheduled-job-runs/${runId}/logs`
  );
  return response.data.data;
}

export async function createScheduledJob(payload: ScheduledJobPayload) {
  const response = await apiClient.post<ApiResponse<ScheduledJobItem>>(
    "/api/admin/system/scheduled-jobs",
    payload
  );
  return response.data.data;
}

export async function updateScheduledJob(jobId: number, payload: ScheduledJobPayload) {
  const response = await apiClient.put<ApiResponse<ScheduledJobItem>>(
    `/api/admin/system/scheduled-jobs/${jobId}`,
    payload
  );
  return response.data.data;
}

export async function enableScheduledJob(jobId: number) {
  const response = await apiClient.post<ApiResponse<ScheduledJobItem>>(
    `/api/admin/system/scheduled-jobs/${jobId}/enable`
  );
  return response.data.data;
}

export async function disableScheduledJob(jobId: number) {
  const response = await apiClient.post<ApiResponse<ScheduledJobItem>>(
    `/api/admin/system/scheduled-jobs/${jobId}/disable`
  );
  return response.data.data;
}

export async function runScheduledJob(jobId: number) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    `/api/admin/system/scheduled-jobs/${jobId}/run`
  );
  return response.data.data;
}
