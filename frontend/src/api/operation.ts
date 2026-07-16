import { apiClient } from "./client";

type ApiResponse<T> = {
  data: T;
};

export type OperationCouponType = "FULL_REDUCTION" | "DISCOUNT" | "CASH";
export type OperationCouponDiscountType = "AMOUNT" | "PERCENT";
export type OperationCouponStatus =
  | "IN_PROGRESS"
  | "ISSUED"
  | "EXPIRED"
  | "PAUSED";

export type OperationCouponItem = {
  id: number;
  couponNo?: string;
  couponName: string;
  couponType: OperationCouponType;
  discountType: OperationCouponDiscountType;
  amountValue: number;
  thresholdType: "ORDER_AMOUNT" | "NO_THRESHOLD";
  thresholdAmount?: number | null;
  issuedQuantity: number;
  usedQuantity: number;
  status: OperationCouponStatus;
  enabled?: boolean;
  validStart: string;
  validEnd: string;
  ruleConfig?: Record<string, unknown> | null;
  description?: string | null;
  createdAt: string;
  updatedAt?: string;
};

export type OperationCouponStats = {
  total: number;
  inProgress: number;
  issued: number;
  expired: number;
};

export type OperationCouponListParams = {
  keyword?: string;
  couponType?: string;
  status?: string;
  page: number;
  pageSize: number;
};

export type OperationCouponListResponse = {
  items: OperationCouponItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: OperationCouponStats;
};

export type OperationCouponPayload = {
  couponName: string;
  couponType: OperationCouponType;
  discountType: OperationCouponDiscountType;
  amountValue: number;
  thresholdType: "ORDER_AMOUNT" | "NO_THRESHOLD";
  thresholdAmount?: number | null;
  issuedQuantity: number;
  validStart: string;
  validEnd: string;
  enabled: boolean;
  ruleConfig?: Record<string, unknown> | null;
  description?: string;
};

/** 获取优惠券管理列表，筛选和分页参数统一传后端处理。 */
export async function fetchOperationCoupons(params: OperationCouponListParams) {
  const response = await apiClient.get<ApiResponse<OperationCouponListResponse>>(
    "/api/admin/operation/coupons",
    { params },
  );
  return response.data.data;
}

/** Create one operation coupon. */
export async function createOperationCoupon(payload: OperationCouponPayload) {
  const response = await apiClient.post<ApiResponse<OperationCouponItem>>(
    "/api/admin/operation/coupons",
    payload,
  );
  return response.data.data;
}

/** Update one operation coupon. */
export async function updateOperationCoupon(id: number, payload: OperationCouponPayload) {
  const response = await apiClient.put<ApiResponse<OperationCouponItem>>(
    `/api/admin/operation/coupons/${id}`,
    payload,
  );
  return response.data.data;
}
