import { apiClient } from "./client";
import { notifyBadgeCountsRefresh } from "./badgeCounts";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type NotificationItem = {
  id: number;
  messageType: string;
  title: string;
  content: string;
  receiverId: number;
  senderId?: number;
  bizType?: string;
  bizId?: number;
  linkUrl?: string;
  status: string;
  readAt?: string;
  createdAt?: string;
};

export type NotificationListResponse = {
  items: NotificationItem[];
  page: number;
  pageSize: number;
  total: number;
};

/**
 * Fetch paginated site notifications.
 */
export async function fetchNotifications(params?: {
  status?: string;
  messageType?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<NotificationListResponse>>(
    "/api/admin/notifications",
    { params },
  );
  return response.data.data;
}

/**
 * Fetch unread site notification count.
 */
export async function fetchUnreadNotificationCount() {
  const response = await apiClient.get<ApiResponse<{
    approvalTodoCount: number;
    financeRefundPendingCount: number;
    supplierRefundReceivablePendingCount: number;
    unreadNotificationCount: number;
  }>>("/api/admin/badge-counts");
  return { count: response.data.data.unreadNotificationCount };
}

/**
 * Mark one site notification as read.
 */
export async function markNotificationRead(id: number) {
  const response = await apiClient.post<ApiResponse<NotificationItem>>(
    `/api/admin/notifications/${id}/read`,
  );
  return response.data.data;
}

/**
 * Mark all site notifications as read.
 */
export async function markAllNotificationsRead() {
  const response = await apiClient.post<ApiResponse<{ updated: number }>>(
    "/api/admin/notifications/read-all",
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}
