import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type ProductStatus = "DRAFT" | "ON_SHELF" | "OFF_SHELF";

export type CourseProductSkuItem = {
  id?: number;
  skuId: number;
  skuCode?: string;
  skuName?: string;
  category?: string;
  deliveryTemplate?: string;
  questionScopeType?: "NORMAL" | "SPRINT" | "BOTH";
  sort: number;
  quantity: number;
  limitCount?: number;
  skuItemType: string;
  ruleOverride?: Record<string, unknown>;
  displayName?: string;
  displayDescription?: string;
  isRequired: boolean;
  status?: string;
};

export type ProductQuestionBankScope = {
  id?: number;
  productSkuId: number;
  questionBankId: number;
  questionBankName?: string;
  subjectScopeType: "ALL" | "SELECTED";
  subjectIds: number[];
  chapterScopeType: "ALL" | "SELECTED";
  chapterIds: number[];
  status?: string;
  remark?: string;
};

export type ProductQuestionBankOption = {
  id: number;
  bankName: string;
  bankCode: string;
  isDefault: boolean;
  subjects: Array<{ id: number; name: string }>;
  chapters: Array<{ id: number; subjectId: number; name: string }>;
};

export type CourseProductFeeComponent = {
  id?: number;
  productId?: number;
  componentCode?: string;
  componentName: string;
  componentType: string;
  amount?: string;
  pricingMode: string;
  revenueIncluded: boolean;
  commissionIncluded: boolean;
  refundable: boolean;
  payableRequired: boolean;
  payableType: string;
  payoutLimit?: number;
  payeeType?: string;
  payeeId?: number;
  payeeName?: string;
  payeeSnapshot?: Record<string, unknown>;
  sort: number;
  status: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type CourseProductItem = {
  id: number;
  productCode: string;
  productName: string;
  certificateId: number;
  certificateName?: string;
  productType: string;
  classTag?: string;
  salesChannel: string;
  salePrice?: string;
  basePrice?: string;
  originalPrice?: string;
  isAgreementPrice: boolean;
  validityType?: string;
  validityDays?: number;
  saleScope: string[];
  deliverySummary?: string;
  status: ProductStatus;
  sortOrder: number;
  orderCount: number;
  ownerId?: number;
  remark?: string;
  skuItems: CourseProductSkuItem[];
  feeComponents: CourseProductFeeComponent[];
  createdAt?: string;
  updatedAt?: string;
};

export type CourseProductListResponse = {
  items: CourseProductItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type CourseProductStats = {
  total: number;
  onShelf: number;
  availableSku: number;
  incompleteDeliveryRule: number;
};

export type CourseProductPayload = {
  productName: string;
  certificateId: number;
  productType: string;
  classTag?: string;
  salesChannel: string;
  salePrice?: number;
  basePrice?: number;
  originalPrice?: number;
  isAgreementPrice: boolean;
  validityType?: string;
  validityDays?: number;
  saleScope?: string[];
  deliverySummary?: string;
  status: ProductStatus;
  sortOrder?: number;
  remark?: string;
};

export type CourseProductCreatePayload = CourseProductPayload & {
  skuItems?: CourseProductSkuItem[];
  feeComponents?: CourseProductFeeComponent[];
};

export type CourseProductQuery = {
  keyword?: string;
  certificateId?: number;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  productType?: string;
  salesChannel?: string;
  status?: ProductStatus;
  sortBy?: "orderCount" | "sortOrder";
  sortOrder?: "ascend" | "descend";
  page?: number;
  pageSize?: number;
};

export type DeliveryPreviewStep = {
  step: number;
  title: string;
  description: string;
  category?: string;
  deliveryTemplate?: string;
  triggerRule: string;
  studentStatus?: string;
};

export type DeliveryPreviewResponse = {
  productId: number;
  productName: string;
  steps: DeliveryPreviewStep[];
};

export type ProductCascadeNode = {
  label: string;
  value: string;
  children?: ProductCascadeNode[];
};

export async function fetchCourseProducts(params: CourseProductQuery) {
  const response = await apiClient.get<ApiResponse<CourseProductListResponse>>(
    "/api/admin/course-products",
    { params },
  );
  return response.data.data;
}

export async function fetchCourseProductCascadeTree() {
  const response = await apiClient.get<ApiResponse<ProductCascadeNode[]>>(
    "/api/admin/course-products/cascade-tree",
  );
  return response.data.data;
}

export type CourseProductOption = {
  id: number;
  productCode: string;
  productName: string;
  certificateId: number;
  certificateName?: string;
  salePrice?: number;
  basePrice?: number;
  isAgreementPrice: boolean;
  status: string;
};

export async function fetchCourseProductOptions(params?: {
  keyword?: string;
  certificateId?: number;
  productType?: string;
  salesChannel?: string;
  status?: ProductStatus;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: CourseProductOption[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/course-products", { params });
  return response.data.data;
}

export async function fetchCourseProductStats() {
  const response = await apiClient.get<ApiResponse<CourseProductStats>>(
    "/api/admin/course-products/stats",
  );
  return response.data.data;
}

export async function fetchCourseProduct(id: number) {
  const response = await apiClient.get<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}`,
  );
  return response.data.data;
}

export async function createCourseProduct(payload: CourseProductCreatePayload) {
  const response = await apiClient.post<ApiResponse<CourseProductItem>>(
    "/api/admin/course-products",
    payload,
  );
  return response.data.data;
}

export async function updateCourseProduct(id: number, payload: CourseProductPayload) {
  const response = await apiClient.put<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}`,
    payload,
  );
  return response.data.data;
}

export async function replaceCourseProductSkus(
  id: number,
  skuItems: CourseProductSkuItem[],
) {
  const response = await apiClient.put<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}/skus`,
    { skuItems },
  );
  return response.data.data;
}

export async function fetchProductQuestionBankOptions(certificateId: number) {
  const response = await apiClient.get<ApiResponse<ProductQuestionBankOption[]>>(
    "/api/admin/course-products/question-bank-options",
    { params: { certificateId } },
  );
  return response.data.data;
}

export async function fetchProductQuestionBankScopes(productId: number) {
  const response = await apiClient.get<ApiResponse<ProductQuestionBankScope[]>>(
    `/api/admin/course-products/${productId}/question-bank-scopes`,
  );
  return response.data.data;
}

export async function replaceProductQuestionBankScopes(productId: number, scopes: ProductQuestionBankScope[]) {
  const response = await apiClient.put<ApiResponse<ProductQuestionBankScope[]>>(
    `/api/admin/course-products/${productId}/question-bank-scopes`,
    { scopes },
  );
  return response.data.data;
}

export async function fetchCourseProductFeeComponents(id: number) {
  const response = await apiClient.get<ApiResponse<CourseProductFeeComponent[]>>(
    `/api/admin/course-products/${id}/fee-components`,
  );
  return response.data.data;
}

export async function replaceCourseProductFeeComponents(
  id: number,
  feeComponents: CourseProductFeeComponent[],
) {
  const response = await apiClient.put<ApiResponse<{
    items: CourseProductFeeComponent[];
    salePrice?: string;
  }>>(
    `/api/admin/course-products/${id}/fee-components`,
    { feeComponents },
  );
  return response.data.data;
}

export async function copyCourseProduct(id: number) {
  const response = await apiClient.post<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}/copy`,
  );
  return response.data.data;
}

export async function previewCourseProductDelivery(id: number) {
  const response = await apiClient.post<ApiResponse<DeliveryPreviewResponse>>(
    `/api/admin/course-products/${id}/delivery-preview`,
  );
  return response.data.data;
}

export async function onShelfCourseProduct(id: number) {
  const response = await apiClient.put<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}/on-shelf`,
  );
  return response.data.data;
}

export async function offShelfCourseProduct(id: number) {
  const response = await apiClient.put<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}/off-shelf`,
  );
  return response.data.data;
}

export async function updateCourseProductSortOrder(id: number, sortOrder: number) {
  const response = await apiClient.patch<ApiResponse<CourseProductItem>>(
    `/api/admin/course-products/${id}/sort-order`,
    { sortOrder },
  );
  return response.data.data;
}
