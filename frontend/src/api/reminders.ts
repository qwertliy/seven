import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type ReminderScheduleItem = {
  id: number;
  reminderTaskId: number;
  triggerType: string;
  triggerTime: string;
  status: string;
  siteNotificationId?: number;
  sentAt?: string;
  retryCount: number;
  lastError?: string;
};

export type ReminderTaskItem = {
  id: number;
  taskNo: string;
  bizType: string;
  bizId: number;
  bizTitle?: string;
  title: string;
  content: string;
  reminderTime: string;
  receiverId: number;
  receiverName?: string;
  creatorId: number;
  status: string;
  sourceModule?: string;
  schedules: ReminderScheduleItem[];
  createdAt?: string;
  updatedAt?: string;
};

export type ReminderTaskPayload = {
  bizType: string;
  bizId: number;
  bizTitle?: string;
  title: string;
  content: string;
  reminderTime: string;
  receiverId?: number;
  scheduleTypes: string[];
  sourceModule?: string;
};

export type ReminderTaskListResponse = {
  items: ReminderTaskItem[];
  page: number;
  pageSize: number;
  total: number;
};

/**
 * Fetch paginated generic reminder tasks.
 */
export async function fetchReminderTasks(params?: {
  bizType?: string;
  status?: string;
  keyword?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ReminderTaskListResponse>>(
    "/api/admin/reminder-tasks",
    { params },
  );
  return response.data.data;
}

/**
 * Create one generic reminder task.
 */
export async function createReminderTask(payload: ReminderTaskPayload) {
  const response = await apiClient.post<ApiResponse<ReminderTaskItem>>(
    "/api/admin/reminder-tasks",
    payload,
  );
  return response.data.data;
}

/**
 * Update one generic reminder task.
 */
export async function updateReminderTask(id: number, payload: Omit<ReminderTaskPayload, "bizType" | "bizId" | "bizTitle" | "sourceModule">) {
  const response = await apiClient.put<ApiResponse<ReminderTaskItem>>(
    `/api/admin/reminder-tasks/${id}`,
    payload,
  );
  return response.data.data;
}

/**
 * Cancel one generic reminder task.
 */
export async function cancelReminderTask(id: number, reason?: string) {
  const response = await apiClient.post<ApiResponse<ReminderTaskItem>>(
    `/api/admin/reminder-tasks/${id}/cancel`,
    { reason },
  );
  return response.data.data;
}

/**
 * Mark one generic reminder task as done.
 */
export async function doneReminderTask(id: number) {
  const response = await apiClient.post<ApiResponse<ReminderTaskItem>>(
    `/api/admin/reminder-tasks/${id}/done`,
  );
  return response.data.data;
}
