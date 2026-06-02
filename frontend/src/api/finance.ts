import { apiClient } from "./client";
import { notifyBadgeCountsRefresh } from "./badgeCounts";
import type { FileAsset } from "./storage";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type FinanceRebateApplicationCandidate = {
  orderId: number;
  orderNo: string;
  customerName?: string;
  phone?: string;
  studentId?: number;
  productId?: number;
  productName?: string;
  orderAmount: number;
  channelId?: number;
  channelName?: string;
  channelType?: string;
  isSpecialChannel?: boolean;
  channelMissing?: boolean;
  channelBasePrice?: number;
  defaultRebateAmount?: number;
  validationMessage?: string;
  paidAt?: string;
  createdAt?: string;
};

export type FinanceRebateApplicationSubmitItem = {
  orderId: number;
  channelId?: number;
  rebateAmount?: number;
  amountModified?: boolean;
  amountRemark?: string;
  invoiceFiles?: FileAsset[];
  transferScreenshotFiles: FileAsset[];
};

export type FinanceRebateApplicationCandidateResponse = {
  items: FinanceRebateApplicationCandidate[];
  page: number;
  pageSize: number;
  total: number;
};

export type FinanceRebateApplicationItem = {
  id: number;
  applicationId?: number;
  orderId: number;
  orderNo: string;
  studentId?: number;
  customerId?: number;
  studentNameSnapshot?: string;
  phoneSnapshot?: string;
  productId?: number;
  productNameSnapshot?: string;
  orderAmount: number;
  channelId?: number;
  channelName?: string;
  channelType?: string;
  channelBasePriceSnapshot?: number;
  defaultRebateAmount?: number;
  rebateAmount: number;
  amountModified?: boolean;
  amountRemark?: string;
  invoiceFiles: FileAsset[];
  transferScreenshotFiles: FileAsset[];
  validationStatus?: string;
  validationMessage?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceRebateApplication = {
  id: number;
  applicationNo: string;
  rebateType?: string;
  sourceBizType?: string;
  sourceTable?: string;
  sourceId?: number;
  sourceNo?: string;
  payeeType?: string;
  payeeId?: number;
  payeeName?: string;
  rebateAmount: number;
  baseAmount?: number;
  rebateRate?: number;
  rebateReason?: string;
  approvalStatus: string;
  paymentStatus: string;
  approvalInstanceId?: number;
  fundLedgerId?: number;
  paidAmount?: number;
  paidAt?: string;
  failureReason?: string;
  financeProcessedAt?: string;
  financeProcessorId?: number;
  financeProcessorName?: string;
  financeRemark?: string;
  ownerId?: number;
  ownerName?: string;
  invoiceFiles?: FileAsset[];
  items?: FinanceRebateApplicationItem[];
  createdAt?: string;
  updatedAt?: string;
};

export async function fetchFinanceRebateApplicationCandidates(params?: {
  keyword?: string;
  month?: string;
  missingChannel?: boolean;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<FinanceRebateApplicationCandidateResponse>>(
    "/api/admin/finance/payables/rebate-applications/candidates",
    { params },
  );
  return response.data.data;
}

export async function fetchFinanceRebateApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  paymentStatus?: string;
  onlyApproved?: boolean;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceRebateApplication[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/rebate-applications", { params });
  return response.data.data;
}

export async function fetchFinanceRebateApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceRebateApplication>>(
    `/api/admin/finance/payables/rebate-applications/${id}`,
  );
  return response.data.data;
}

export async function createFinanceRebateApplication(payload: {
  rebateType?: string;
  sourceNo?: string;
  rebateReason: string;
  invoiceFiles: FileAsset[];
  remark?: string;
  items: FinanceRebateApplicationSubmitItem[];
}) {
  const response = await apiClient.post<ApiResponse<FinanceRebateApplication>>(
    "/api/admin/finance/payables/rebate-applications",
    payload,
  );
  return response.data.data;
}

export async function submitFinanceRebateApplicationRequest(payload: {
  rebateType?: string;
  sourceNo?: string;
  rebateReason: string;
  invoiceFiles: FileAsset[];
  remark?: string;
  submit?: boolean;
  items: FinanceRebateApplicationSubmitItem[];
}) {
  const response = await apiClient.post<ApiResponse<FinanceRebateApplication>>(
    "/api/admin/finance/payables/rebate-applications/submit",
    payload,
  );
  return response.data.data;
}

export async function submitFinanceRebateApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceRebateApplication>>(
    `/api/admin/finance/payables/rebate-applications/${id}/submit`,
    payload ?? {},
  );
  return response.data.data;
}

export async function payFinanceRebateApplication(id: number, payload?: { remark?: string }) {
  const response = await apiClient.post<ApiResponse<FinanceRebateApplication>>(
    `/api/admin/finance/payables/rebate-applications/${id}/pay`,
    payload ?? {},
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export type FinanceSupplierExpense = {
  id: number;
  expenseNo: string;
  sourceTable?: string;
  sourceId?: number;
  sourceNo?: string;
  orderId?: number;
  orderNo?: string;
  studentId?: number;
  customerId?: number;
  studentNameSnapshot?: string;
  phoneSnapshot?: string;
  productId?: number;
  productNameSnapshot?: string;
  supplierId?: number;
  supplierNameSnapshot?: string;
  supplierProductPriceId?: number;
  applicationId?: number;
  applicationItemId?: number;
  payeeAccountId?: number;
  payeeAccountSnapshot?: Record<string, unknown>;
  orderCount?: number;
  defaultPayableAmount: number;
  actualPayableAmount: number;
  paidAmount: number;
  paymentStatus: string;
  paymentStatusLabel?: string;
  paidAt?: string;
  processorId?: number;
  processorName?: string;
  fundLedgerId?: number;
  ownerId?: number;
  ownerName?: string;
  sourceSnapshot?: Record<string, unknown>;
  items?: FinanceSupplierExpenseDetailItem[];
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceSupplierExpenseDetailItem = {
  id: number;
  applicationId?: number;
  orderId?: number;
  orderNo?: string;
  studentId?: number;
  customerId?: number;
  studentName?: string;
  gender?: string;
  idCardNo?: string;
  phone?: string;
  productId?: number;
  productName?: string;
  supplierId?: number;
  supplierName?: string;
  payeeAccount?: Record<string, unknown>;
  payeeAccountText?: string;
  groupKey?: string;
  groupTotal?: number;
  defaultPayableAmount?: number;
  actualPayableAmount?: number;
  paymentStatus?: string;
  paidAt?: string;
  expenseId?: number;
  sourceSnapshot?: Record<string, unknown>;
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceSupplierExpenseDetailExportItem = {
  studentName?: string;
  gender?: string;
  idCardNo?: string;
  phone?: string;
  productName?: string;
  cooperationPrice?: number;
  supplierName?: string;
  payeeAccount?: string;
  groupTotal?: number;
};

export type FinanceSupplierExpenseApplicationCandidate = {
  orderId: number;
  orderNo: string;
  studentId?: number;
  customerId?: number;
  customerName?: string;
  phone?: string;
  gender?: string;
  idCardNo?: string;
  productId?: number;
  productName?: string;
  orderAmount: number;
  paidAmount: number;
  supplierId: number;
  supplierName?: string;
  supplierProductPriceId?: number;
  supplierProductName?: string;
  defaultPayableAmount: number;
  defaultAccountId?: number;
  defaultAccountName?: string;
  paidAt?: string;
  createdAt?: string;
};

export type FinanceSupplierExpenseApplication = {
  id: number;
  applicationNo: string;
  supplierId: number;
  supplierNameSnapshot: string;
  payeeAccountId?: number;
  payeeAccountSnapshot?: Record<string, unknown>;
  orderCount: number;
  totalAmount: number;
  approvalStatus: string;
  approvalStatusLabel?: string;
  approvalInstanceId?: number;
  paymentStatus: string;
  paymentStatusLabel?: string;
  ownerId?: number;
  ownerName?: string;
  sourceSnapshot?: Record<string, unknown>;
  items?: Array<{
    id: number;
    orderId: number;
    orderNo: string;
    studentId?: number;
    customerId?: number;
    studentNameSnapshot?: string;
    phoneSnapshot?: string;
    productId?: number;
    productNameSnapshot?: string;
    defaultPayableAmount: number;
    actualPayableAmount: number;
    expenseId?: number;
  }>;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export async function fetchFinanceSupplierExpenseApplicationCandidates(params?: {
  keyword?: string;
  supplierId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceSupplierExpenseApplicationCandidate[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/supplier-expense-applications/candidates", { params });
  return response.data.data;
}

export async function submitFinanceSupplierExpenseApplicationRequest(payload: {
  orderIds: number[];
  payeeAccountId?: number;
  payeeAccountIds?: Record<number, number>;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceSupplierExpenseApplication>>(
    "/api/admin/finance/payables/supplier-expense-applications/submit",
    payload,
  );
  return response.data.data;
}

export async function fetchFinanceSupplierExpenseApplications(params?: {
  keyword?: string;
  approvalStatus?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceSupplierExpenseApplication[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/supplier-expense-applications", { params });
  return response.data.data;
}

export async function fetchFinanceSupplierExpenseApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceSupplierExpenseApplication>>(
    `/api/admin/finance/payables/supplier-expense-applications/${id}`,
  );
  return response.data.data;
}

export async function fetchFinanceSupplierExpenses(params?: {
  keyword?: string;
  paymentStatus?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceSupplierExpense[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/payables/supplier-expenses", { params });
  return response.data.data;
}

export async function fetchFinanceSupplierExpenseDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceSupplierExpense>>(
    `/api/admin/finance/payables/supplier-expenses/${id}`,
  );
  return response.data.data;
}

export async function fetchFinanceSupplierExpenseDetailExportData(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceSupplierExpenseDetailExportItem[]>>(
    `/api/admin/finance/payables/supplier-expenses/${id}/items/export-data`,
  );
  return response.data.data;
}

export async function payFinanceSupplierExpense(id: number, payload?: {
  actualPayableAmount?: number;
  paidAt?: string;
  paymentMethod?: string;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceSupplierExpense>>(
    `/api/admin/finance/payables/supplier-expenses/${id}/pay`,
    payload ?? {},
  );
  return response.data.data;
}

export async function confirmSupplierRefundReceivable(id: number, payload: {
  actualRefundAmount: number;
  receivedAt?: string;
  paymentMethod?: string;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<{ applicationId: number; orderId: number; refundStatus: string }>>(
    `/api/admin/finance/receivables/${id}/confirm-supplier-refund`,
    payload,
  );
  return response.data.data;
}
