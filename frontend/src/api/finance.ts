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
  rebateBaseAmount?: number;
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
  personIdNo?: string;
  idCardNo?: string;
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
  createdAtStart?: string;
  createdAtEnd?: string;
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
  personIdNo?: string;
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
  paidAtStart?: string;
  paidAtEnd?: string;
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

export type FinanceInvoiceApplicationItem = {
  id: number;
  applicationId: number;
  itemType: string;
  orderId?: number;
  orderNo?: string;
  contractId?: number;
  contractNo?: string;
  fundLedgerId?: number;
  ledgerNo?: string;
  allocationId?: number;
  studentId?: number;
  idCardNo?: string;
  studentNameSnapshot?: string;
  phoneSnapshot?: string;
  productNameSnapshot?: string;
  invoiceAmount: number;
  issuedAmount: number;
  redFlushedAmount: number;
  sourceSnapshot?: Record<string, unknown>;
};

export type FinanceInvoiceOrderCandidate = {
  sourceType?: "ORDER_LEDGER" | "ORDER_PAYMENT";
  sourceKey: string;
  fundLedgerId?: number;
  ledgerNo?: string;
  allocationId?: number;
  occurredAt?: string;
  accountName?: string;
  accountNoMasked?: string;
  orderId: number;
  orderNo: string;
  studentId?: number;
  personIdNo?: string;
  customerId?: number;
  customerName?: string;
  studentName?: string;
  phone?: string;
  productId?: number;
  productName?: string;
  orderAmount: number;
  receivedAmount: number;
  issuedAmount: number;
  approvingAmount: number;
  availableAmount: number;
  businessSubjectId?: number;
  businessSubjectName?: string;
  businessSubjectSnapshot?: Record<string, unknown>;
  paymentStatus?: string;
  invoiceStatus?: string;
};

export type FinanceInvoiceContractLedgerCandidate = {
  sourceType?: "LEDGER_ALLOCATION" | "CHANNEL_LEDGER";
  sourceKey: string;
  allocationId?: number;
  fundLedgerId: number;
  ledgerNo?: string;
  occurredAt?: string;
  counterpartyName?: string;
  ledgerAmount: number;
  allocatedAmount: number;
  orderId?: number;
  orderNo?: string;
  studentName?: string;
  phone?: string;
  issuedAmount: number;
  approvingAmount: number;
  availableAmount: number;
  businessSubjectId?: number;
  businessSubjectName?: string;
  businessSubjectSnapshot?: Record<string, unknown>;
};

export type FinanceInvoiceApplication = {
  id: number;
  applicationNo: string;
  requestId: number;
  approvalInstanceId?: number;
  applicantId?: number;
  applicantName?: string;
  applicationMode: string;
  batchInvoiceMode?: string;
  sourceType: string;
  sourceNo?: string;
  invoiceTitle?: string;
  titleType: string;
  taxNo?: string;
  personIdNo?: string;
  buyerPhone?: string;
  buyerMobile?: string;
  buyerEmail?: string;
  buyerAddress?: string;
  buyerBankName?: string;
  buyerBankAccount?: string;
  invoiceSubjectName?: string;
  invoiceSubjectSnapshot?: Record<string, unknown>;
  invoiceType?: string;
  invoiceTypeLabel?: string;
  invoiceAmount: number;
  issuedAmount: number;
  status: string;
  statusLabel?: string;
  invoiceNo?: string;
  invoiceCode?: string;
  issuedAt?: string;
  invoiceFiles?: FileAsset[];
  externalPlatform?: string;
  externalSerialNo?: string;
  externalRequestId?: string;
  externalStatus?: string;
  externalErrorCode?: string;
  externalErrorMessage?: string;
  eInvoiceUrl?: string;
  invoiceFileUrl?: string;
  invoiceImageUrl?: string;
  invoicePdfFileUrl?: string;
  invoiceXmlFileUrl?: string;
  invoiceQrCode?: string;
  pdfStatus?: string;
  pdfFetchedAt?: string;
  studentMobileSnapshot?: string;
  redConfirmUuid?: string;
  redInfoNo?: string;
  redIssueReason?: string;
  redFlushedAmount: number;
  redFlushStatus?: string;
  redFlushReason?: string;
  redFlushInvoiceNo?: string;
  redFlushFiles?: FileAsset[];
  voidedAt?: string;
  voidReason?: string;
  exceptionReason?: string;
  remark?: string;
  relatedInvoices?: {
    blueInvoices: Array<{
      id: number;
      applicationNo: string;
      sourceType?: string;
      invoiceNo?: string;
      invoiceCode?: string;
      invoiceAmount: number;
      status: string;
      statusLabel?: string;
      issuedAt?: string;
    }>;
    redInvoices: Array<{
      id: number;
      applicationNo: string;
      sourceType?: string;
      invoiceNo?: string;
      invoiceCode?: string;
      invoiceAmount: number;
      status: string;
      statusLabel?: string;
      issuedAt?: string;
    }>;
  };
  items?: FinanceInvoiceApplicationItem[];
  createdAt?: string;
  updatedAt?: string;
};

export type FinanceInvoiceApplicationStats = {
  totalCount: number;
  pendingIssueCount: number;
  issuedCount: number;
  pendingRedFlushCount: number;
  redFlushedCount: number;
  exceptionCount: number;
  issuedAmount: number;
  unissuedAmount: number;
};

function buildRepeatedParams(params?: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  Object.entries(params ?? {}).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "") {
      return;
    }
    if (Array.isArray(value)) {
      value.forEach((item) => {
        if (item !== undefined && item !== null && item !== "") {
          searchParams.append(key, String(item));
        }
      });
      return;
    }
    searchParams.append(key, String(value));
  });
  return searchParams;
}

export async function fetchFinanceInvoiceOrderCandidates(params?: {
  keyword?: string;
  orderIds?: number[];
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceInvoiceOrderCandidate[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/finance/invoice/candidates/orders", {
    params: buildRepeatedParams(params),
  });
  return response.data.data;
}

export async function fetchFinanceInvoiceContractLedgerCandidates(
  contractId: number,
  params?: {
    keyword?: string;
    onlyAvailable?: boolean;
    page?: number;
    pageSize?: number;
  },
) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceInvoiceContractLedgerCandidate[];
    page: number;
    pageSize: number;
    total: number;
  }>>(`/api/admin/finance/invoice/candidates/contracts/${contractId}/fund-ledgers`, {
    params,
  });
  return response.data.data;
}

export async function fetchFinanceInvoiceChannelLedgerCandidates(
  channelId: number,
  params?: {
    keyword?: string;
    onlyAvailable?: boolean;
    page?: number;
    pageSize?: number;
  },
) {
  const response = await apiClient.get<ApiResponse<{
    items: FinanceInvoiceContractLedgerCandidate[];
    page: number;
    pageSize: number;
    total: number;
  }>>(`/api/admin/finance/invoice/candidates/channels/${channelId}/fund-ledgers`, {
    params,
  });
  return response.data.data;
}

export type FinanceInvoiceOrderApprovalPayload = {
  applicationMode: "SINGLE" | "BATCH";
  batchInvoiceMode?: "INDEPENDENT" | "UNIFIED";
  invoiceSubjectName?: string;
  invoiceTitle?: string;
  titleType?: string;
  taxNo?: string;
  personIdNo?: string;
  invoiceType?: string;
  buyerMobile?: string;
  advanceReason?: string;
  advanceInvoice?: boolean;
  remark?: string;
  items: Array<{
    orderId: number;
    fundLedgerId?: number;
    allocationId?: number;
    requestedAmount: number;
    invoiceTitle?: string;
    titleType?: string;
    taxNo?: string;
    personIdNo?: string;
    invoiceType?: string;
    buyerMobile?: string;
    remark?: string;
  }>;
};

export type FinanceInvoiceContractApprovalPayload = Omit<
  FinanceInvoiceOrderApprovalPayload,
  "applicationMode" | "batchInvoiceMode" | "items"
> & {
  items: Array<{
    fundLedgerId: number;
    allocationId?: number;
    orderId?: number;
    requestedAmount: number;
  }>;
};

export async function submitFinanceInvoiceOrderApprovalRequest(
  payload: FinanceInvoiceOrderApprovalPayload,
) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    "/api/admin/crm/c-deals/invoice-approval-requests",
    payload,
  );
  return response.data.data;
}

export async function submitFinanceInvoiceContractApprovalRequest(
  contractId: number,
  payload: FinanceInvoiceContractApprovalPayload,
) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    `/api/admin/crm/contracts/${contractId}/invoice-approval-requests`,
    payload,
  );
  return response.data.data;
}

export async function submitFinanceInvoiceChannelApprovalRequest(
  channelId: number,
  payload: FinanceInvoiceContractApprovalPayload,
) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    `/api/admin/system/order-channels/${channelId}/invoice-approval-requests`,
    payload,
  );
  return response.data.data;
}

export async function linkCOrderFundLedger(
  orderId: number,
  payload: { fundLedgerId?: number; remark?: string },
) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    `/api/admin/crm/c-deals/${orderId}/fund-ledger-links`,
    payload,
  );
  return response.data.data;
}

export async function batchLinkCOrderFundLedger(
  payload: { orderIds: number[]; fundLedgerId: number; remark?: string },
) {
  const response = await apiClient.post<ApiResponse<Record<string, unknown>>>(
    "/api/admin/crm/c-deals/fund-ledger-links/batch",
    payload,
  );
  return response.data.data;
}

export async function fetchFinanceInvoiceApplications(params?: {
  keyword?: string;
  sourceType?: string;
  status?: string;
  statuses?: string[];
  createdFrom?: string;
  createdTo?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
  issuedAtStart?: string;
  issuedAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const searchParams = buildRepeatedParams(params);
  const response = await apiClient.get<ApiResponse<{
    items: FinanceInvoiceApplication[];
    page: number;
    pageSize: number;
    total: number;
    stats: FinanceInvoiceApplicationStats;
  }>>("/api/admin/finance/invoice-applications", { params: searchParams });
  return response.data.data;
}

export async function fetchMyFinanceInvoices(params?: {
  keyword?: string;
  sourceType?: string;
  status?: string;
  statuses?: string[];
  createdFrom?: string;
  createdTo?: string;
  createdAtStart?: string;
  createdAtEnd?: string;
  issuedAtStart?: string;
  issuedAtEnd?: string;
  page?: number;
  pageSize?: number;
}) {
  const searchParams = buildRepeatedParams(params);
  const response = await apiClient.get<ApiResponse<{
    items: FinanceInvoiceApplication[];
    page: number;
    pageSize: number;
    total: number;
    stats: FinanceInvoiceApplicationStats;
  }>>("/api/admin/finance/my-invoices", { params: searchParams });
  return response.data.data;
}

export async function fetchFinanceInvoiceApplicationDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}`,
  );
  return response.data.data;
}

export async function fetchMyFinanceInvoiceDetail(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/my-invoices/${id}`,
  );
  return response.data.data;
}

export async function issueFinanceInvoiceApplication(id: number, payload: {
  invoiceNo: string;
  invoiceCode?: string;
  issuedAt: string;
  issuedAmount: number;
  invoiceFiles: FileAsset[];
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/issue`,
    payload,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function redFlushFinanceInvoiceApplication(id: number, payload: {
  amount: number;
  redFlushInvoiceNo: string;
  redFlushFiles: FileAsset[];
  reason: string;
  triggerType?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/red-flush`,
    payload,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function onlineRedFlushFinanceInvoiceApplication(id: number, payload: {
  amount: number;
  reason: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/online-red-flush`,
    payload,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function reissueMyFinanceInvoiceApplication(id: number, payload: {
  invoiceTitle: string;
  titleType: string;
  taxNo?: string;
  personIdNo?: string;
  invoiceType: string;
  buyerMobile: string;
  buyerEmail?: string;
  buyerAddress?: string;
  buyerPhone?: string;
  buyerBankName?: string;
  buyerBankAccount?: string;
  reason: string;
  remark?: string;
}) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/my-invoices/${id}/reissue`,
    payload,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function voidFinanceInvoiceApplication(id: number, payload: {
  reason: string;
  files?: FileAsset[];
}) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/void`,
    payload,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export type FinanceInvoiceExternalRecord = {
  id: number;
  applicationId: number;
  adjustmentId?: number;
  operationType: string;
  externalPlatform: string;
  serialNo: string;
  requestId: string;
  status: string;
  errorCode?: string;
  errorMessage?: string;
  retryCount: number;
  submittedAt?: string;
  completedAt?: string;
  createdAt?: string;
};

export async function retryAutoIssueFinanceInvoiceApplication(id: number) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/retry-auto-issue`,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function retryAutoRedFlushFinanceInvoiceApplication(id: number) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/retry-auto-red-flush`,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function syncFinanceInvoiceApplicationStatus(id: number) {
  const response = await apiClient.post<ApiResponse<FinanceInvoiceApplication>>(
    `/api/admin/finance/invoice-applications/${id}/sync-status`,
  );
  notifyBadgeCountsRefresh();
  return response.data.data;
}

export async function fetchFinanceInvoiceExternalRecords(id: number) {
  const response = await apiClient.get<ApiResponse<FinanceInvoiceExternalRecord[]>>(
    `/api/admin/finance/invoice-applications/${id}/external-records`,
  );
  return response.data.data;
}
