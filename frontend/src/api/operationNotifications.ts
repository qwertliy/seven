import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type OperationNotificationItem = {
  id: number;
  noticeNo: string;
  title: string;
  messageType: string;
  content: string;
  targetType: string;
  targetUserIds: number[];
  targetSummary: string;
  recipientCount: number;
  deliveredCount: number;
  readCount: number;
  status: string;
  sentAt?: string;
  senderId?: number;
  linkUrl?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type OperationNotificationStatistics = {
  total: number;
  todaySent: number;
  deliveryRate: number;
  readRate: number;
};

export type OperationNotificationPayload = {
  title: string;
  messageType: string;
  content: string;
  targetType: string;
  targetUserIds: number[];
  linkUrl?: string;
};

/** Fetch operation notification records with backend pagination. */
export async function fetchOperationNotifications(params: {
  keyword?: string;
  messageType?: string;
  status?: string;
  sentDate?: string;
  page: number;
  pageSize: number;
}) {
  const response = await apiClient.get<
    ApiResponse<{
      items: OperationNotificationItem[];
      page: number;
      pageSize: number;
      total: number;
    }>
  >("/api/admin/operation-notifications", { params });
  return response.data.data;
}

/** Fetch aggregate operation notification statistics. */
export async function fetchOperationNotificationStatistics() {
  const response = await apiClient.get<ApiResponse<OperationNotificationStatistics>>(
    "/api/admin/operation-notifications/statistics",
  );
  return response.data.data;
}

/** Fetch one operation notification detail. */
export async function fetchOperationNotification(id: number) {
  const response = await apiClient.get<ApiResponse<OperationNotificationItem>>(
    `/api/admin/operation-notifications/${id}`,
  );
  return response.data.data;
}

/** Create one notification draft or send it immediately. */
export async function createOperationNotification(
  payload: OperationNotificationPayload,
) {
  const response = await apiClient.post<ApiResponse<OperationNotificationItem>>(
    "/api/admin/operation-notifications",
    payload,
  );
  return response.data.data;
}

/** Update one notification draft. */
export async function updateOperationNotification(
  id: number,
  payload: OperationNotificationPayload,
) {
  const response = await apiClient.put<ApiResponse<OperationNotificationItem>>(
    `/api/admin/operation-notifications/${id}`,
    payload,
  );
  return response.data.data;
}

/** Send one existing notification draft. */
export async function sendOperationNotification(id: number) {
  const response = await apiClient.post<ApiResponse<OperationNotificationItem>>(
    `/api/admin/operation-notifications/${id}/send`,
  );
  return response.data.data;
}

/** Soft-delete one operation notification management record. */
export async function deleteOperationNotification(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean; id: number }>>(
    `/api/admin/operation-notifications/${id}`,
  );
  return response.data.data;
}
