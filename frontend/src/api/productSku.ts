import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type SkuStatus = "DRAFT" | "ACTIVE" | "DISABLED";

export type SkuCertificate = {
  id: number;
  certificateName: string;
  certificateCode: string;
};

export type ProductSkuItem = {
  id: number;
  skuCode: string;
  skuName: string;
  category: string;
  certificates: SkuCertificate[];
  deliveryTemplate: string;
  questionScopeType?: "NORMAL" | "SPRINT" | "BOTH";
  activationRuleType?: string;
  activationRuleConfig: Record<string, unknown>;
  resourceRefs: Array<Record<string, unknown>>;
  saleMode: string;
  basePrice?: string;
  status: SkuStatus;
  ownerId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ProductSkuListResponse = {
  items: ProductSkuItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type ProductSkuStats = {
  total: number;
  certService: number;
  courseAndQuestionBank: number;
  singleSale: number;
  categoryCounts: Record<string, number>;
};

export type ProductSkuOption = {
  id: number;
  skuCode: string;
  skuName: string;
  category: string;
  deliveryTemplate: string;
  questionScopeType?: "NORMAL" | "SPRINT" | "BOTH";
  saleMode: string;
  basePrice?: string;
};

export type ProductSkuPayload = {
  skuName: string;
  category: string;
  certificateIds: number[];
  deliveryTemplate: string;
  questionScopeType?: "NORMAL" | "SPRINT" | "BOTH";
  activationRuleType?: string;
  activationRuleConfig?: Record<string, unknown>;
  resourceRefs?: Array<Record<string, unknown>>;
  saleMode: string;
  basePrice?: number;
  status: SkuStatus;
  remark?: string;
};

export type ProductSkuQuery = {
  keyword?: string;
  category?: string;
  certificateId?: number;
  deliveryTemplate?: string;
  saleMode?: string;
  status?: SkuStatus;
  page?: number;
  pageSize?: number;
};

export async function fetchProductSkus(params: ProductSkuQuery) {
  const response = await apiClient.get<ApiResponse<ProductSkuListResponse>>(
    "/api/admin/product-skus",
    { params },
  );
  return response.data.data;
}

export async function fetchProductSkuStats() {
  const response = await apiClient.get<ApiResponse<ProductSkuStats>>(
    "/api/admin/product-skus/stats",
  );
  return response.data.data;
}

export async function fetchProductSkuOptions(params: {
  certificateId: number;
  keyword?: string;
  category?: string;
  status?: SkuStatus;
}) {
  const response = await apiClient.get<ApiResponse<ProductSkuOption[]>>(
    "/api/admin/product-skus/options",
    { params },
  );
  return response.data.data;
}

export async function createProductSku(payload: ProductSkuPayload) {
  const response = await apiClient.post<ApiResponse<ProductSkuItem>>(
    "/api/admin/product-skus",
    payload,
  );
  return response.data.data;
}

export async function updateProductSku(id: number, payload: ProductSkuPayload) {
  const response = await apiClient.put<ApiResponse<ProductSkuItem>>(
    `/api/admin/product-skus/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateProductSkuStatus(id: number, status: SkuStatus) {
  const response = await apiClient.put<ApiResponse<ProductSkuItem>>(
    `/api/admin/product-skus/${id}/status`,
    { status },
  );
  return response.data.data;
}
