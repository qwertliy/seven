import { apiClient } from "./client";

export const BADGE_COUNTS_REFRESH_EVENT = "badge-counts-refresh";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type BadgeCounts = {
  approvalTodoCount: number;
  financeRefundPendingCount: number;
  financeRebatePendingCount: number;
  financeAppraisalFeePendingCount: number;
  financeInvoicePendingCount: number;
  supplierRefundReceivablePendingCount: number;
  unreadNotificationCount: number;
  aiPhoneEmployeeUnboundCount: number;
  aiAssistantRequestQueuePendingCount: number;
};

const BADGE_COUNTS_CACHE_TTL_MS = 2000;

let pendingBadgeCountsRequest: Promise<BadgeCounts> | null = null;
let cachedBadgeCounts: BadgeCounts | null = null;
let cachedBadgeCountsAt = 0;

/**
 * Fetch all badge counters used by the admin shell.
 */
export async function fetchBadgeCounts(options?: { forceRefresh?: boolean }) {
  const forceRefresh = options?.forceRefresh === true;
  const now = Date.now();

  if (!forceRefresh && cachedBadgeCounts && now - cachedBadgeCountsAt < BADGE_COUNTS_CACHE_TTL_MS) {
    return cachedBadgeCounts;
  }

  if (pendingBadgeCountsRequest) {
    return pendingBadgeCountsRequest;
  }

  pendingBadgeCountsRequest = apiClient
    .get<ApiResponse<BadgeCounts>>("/api/admin/badge-counts")
    .then((response) => {
      cachedBadgeCounts = response.data.data;
      cachedBadgeCountsAt = Date.now();
      return cachedBadgeCounts;
    })
    .finally(() => {
      pendingBadgeCountsRequest = null;
    });

  return pendingBadgeCountsRequest;
}

/**
 * Notify listeners to refresh global badge counters.
 */
export function notifyBadgeCountsRefresh() {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent(BADGE_COUNTS_REFRESH_EVENT));
}
