import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type SystemOrderChannelProductPrice = {
  id?: number;
  channelId?: number;
  productId: number;
  productNameSnapshot?: string;
  basePrice: number;
  originalPrice?: number;
  trainingFeeOriginalPrice?: number;
  rebateAmount?: number;
  sourceType?: string;
  sourceId?: number;
  status?: string;
  createdBy?: number;
  creatorName?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemOrderChannelChangeRequest = {
  id: number;
  requestNo: string;
  requestType: string;
  requestTypeLabel?: string;
  channelId?: number;
  approvalStatus: string;
  approvalStatusLabel?: string;
  approvalInstanceId?: number;
  productPrices?: Array<{
    productId: number;
    productNameSnapshot?: string;
    basePrice: number;
  }>;
  applicantId?: number;
  applicantName?: string;
  appliedAt?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemOrderChannelRelatedContract = {
  id: number;
  contractNo: string;
  contractName?: string;
  contractType?: string;
  subjectType?: string;
  entityId?: number;
  entityName?: string;
  enterpriseId?: number;
  amount?: number;
  paidAmount?: number;
  currency?: string;
  status?: string;
  statusLabel?: string;
  signDate?: string;
  startDate?: string;
  endDate?: string;
  ownerId?: number;
  ownerName?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemOrderChannel = {
  id: number;
  channelCode: string;
  channelName: string;
  channelType: string;
  channelTypeLabel?: string;
  sourceType?: string;
  sourceId?: number;
  legacyId?: number;
  isSystem: boolean;
  approvalStatus: string;
  approvalStatusLabel?: string;
  approvalInstanceId?: number;
  locked?: boolean;
  status: string;
  statusLabel?: string;
  remark?: string;
  latestRequest?: SystemOrderChannelChangeRequest | null;
  productPrices: SystemOrderChannelProductPrice[];
  relatedContracts?: SystemOrderChannelRelatedContract[];
  createdBy?: number;
  creatorName?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemOrderChannelListResponse = {
  items: SystemOrderChannel[];
  page: number;
  pageSize: number;
  total: number;
};

export type SystemOrderChannelOrder = {
  id: number;
  orderNo: string;
  studentId?: number;
  customerName: string;
  phone?: string;
  productId?: number;
  productName?: string;
  amount: number;
  paidAmount: number;
  paymentStatus?: string;
  status?: string;
  refundStatus?: string;
  orderEffectStatus?: string;
  channelId?: number;
  ownerId?: number;
  ownerName?: string;
  rebatePaid: boolean;
  rebateApplicationId?: number;
  rebateApplicationNo?: string;
  rebateApprovalStatus?: string;
  rebatePaymentStatus?: string;
  rebateAmount?: number;
  createdAt?: string;
  paidAt?: string;
};

export type SystemOrderChannelOrderListResponse = {
  items: SystemOrderChannelOrder[];
  page: number;
  pageSize: number;
  total: number;
};

export type SystemOrderChannelFundLedger = {
  id: number;
  fundLedgerId: number;
  ledgerNo?: string;
  allocatedAmount?: number;
  ledgerAmount?: number;
  ledgerUnsettledAmount?: number;
  invoiceAvailableAmount?: number;
  accountName?: string;
  accountNoMasked?: string;
  counterpartyName?: string;
  payMethod?: string;
  payMethodLabel?: string;
  transactionNo?: string;
  occurredAt?: string;
  ownerId?: number;
  relatedContractId?: number;
  relatedContractNo?: string;
  relatedContractName?: string;
  remark?: string;
  createdAt?: string;
};

export type SystemOrderChannelOption = {
  value: number;
  label: string;
  channelCode?: string;
  channelType: string;
  isSystem: boolean;
  productPrices?: SystemOrderChannelProductPrice[];
};

export type SystemOrderChannelPayload = {
  channelName: string;
  channelType: string;
  status: string;
  remark?: string;
  productPrices: Array<{
    productId: number;
    basePrice: number;
  }>;
};

export async function fetchSystemOrderChannels(params?: {
  keyword?: string;
  channelType?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const requestParams = params
    ? {
        keyword: params.keyword,
        channel_type: params.channelType,
        status: params.status,
        page: params.page,
        pageSize: params.pageSize,
      }
    : undefined;
  const response = await apiClient.get<ApiResponse<SystemOrderChannelListResponse>>(
    "/api/admin/system/order-channels",
    { params: requestParams },
  );
  return response.data.data;
}

export async function fetchSystemOrderChannelOptions() {
  const response = await apiClient.get<ApiResponse<SystemOrderChannelOption[]>>(
    "/api/admin/system/order-channels/options",
  );
  return response.data.data;
}

export async function fetchSystemOrderChannelDetail(id: number) {
  const response = await apiClient.get<ApiResponse<SystemOrderChannel>>(
    `/api/admin/system/order-channels/${id}`,
  );
  return response.data.data;
}

export async function fetchSystemOrderChannelRequests(id: number) {
  const response = await apiClient.get<ApiResponse<SystemOrderChannelChangeRequest[]>>(
    `/api/admin/system/order-channels/${id}/requests`,
  );
  return response.data.data;
}

export async function fetchSystemOrderChannelOrders(
  id: number,
  params?: { keyword?: string; page?: number; pageSize?: number },
) {
  const response = await apiClient.get<ApiResponse<SystemOrderChannelOrderListResponse>>(
    `/api/admin/system/order-channels/${id}/orders`,
    { params },
  );
  return response.data.data;
}

export async function fetchSystemOrderChannelFundLedgers(id: number) {
  const response = await apiClient.get<ApiResponse<SystemOrderChannelFundLedger[]>>(
    `/api/admin/system/order-channels/${id}/fund-ledgers`,
  );
  return response.data.data;
}

export async function createSystemOrderChannel(payload: SystemOrderChannelPayload) {
  const response = await apiClient.post<ApiResponse<SystemOrderChannel>>(
    "/api/admin/system/order-channels",
    payload,
  );
  return response.data.data;
}

export async function updateSystemOrderChannel(id: number, payload: SystemOrderChannelPayload) {
  const response = await apiClient.put<ApiResponse<SystemOrderChannel>>(
    `/api/admin/system/order-channels/${id}`,
    payload,
  );
  return response.data.data;
}

export async function saveSystemOrderChannelPrices(
  id: number,
  productPrices: Array<{ productId: number; basePrice: number }>,
) {
  const response = await apiClient.post<ApiResponse<SystemOrderChannel>>(
    `/api/admin/system/order-channels/${id}/product-prices`,
    { productPrices },
  );
  return response.data.data;
}

export async function resubmitSystemOrderChannelPriceRequest(
  id: number,
  requestId: number,
  productPrices: Array<{ productId: number; basePrice: number }>,
) {
  const response = await apiClient.post<ApiResponse<SystemOrderChannel>>(
    `/api/admin/system/order-channels/${id}/requests/${requestId}/resubmit`,
    { productPrices },
  );
  return response.data.data;
}

export async function deleteSystemOrderChannel(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/system/order-channels/${id}`,
  );
  return response.data.data;
}

export type SystemSupplierProductPrice = {
  id?: number;
  supplierId?: number;
  productId: number;
  productNameSnapshot?: string;
  supplyPrice: number;
  priceUnit?: string;
  effectiveStartAt?: string;
  effectiveEndAt?: string;
  status?: string;
  statusLabel?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemSupplierPaymentAccount = {
  id: number;
  supplierId: number;
  accountName: string;
  taxpayerNo?: string;
  accountNo: string;
  bankName: string;
  isDefault: boolean;
  status: string;
  statusLabel?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type SystemSupplier = {
  id: number;
  supplierCode: string;
  supplierName: string;
  supplierType: string;
  supplierTypeLabel?: string;
  unifiedSocialCreditCode?: string;
  contactName?: string;
  contactPhone?: string;
  address?: string;
  settlementCycle?: string;
  paymentAccountSnapshot?: Record<string, unknown>;
  paymentAccounts?: SystemSupplierPaymentAccount[];
  qualificationFiles?: Array<Record<string, unknown>>;
  ownerId?: number;
  ownerName?: string;
  status: string;
  statusLabel?: string;
  remark?: string;
  productPriceCount?: number;
  productPrices: SystemSupplierProductPrice[];
  createdAt?: string;
  updatedAt?: string;
};

export type SystemSupplierPayload = {
  supplierName: string;
  supplierType: string;
  unifiedSocialCreditCode?: string;
  contactName?: string;
  contactPhone?: string;
  address?: string;
  settlementCycle?: string;
  paymentAccountSnapshot?: Record<string, unknown>;
  qualificationFiles?: Array<Record<string, unknown>>;
  ownerId?: number;
  status: string;
  remark?: string;
  productPrices: Array<{
    productId: number;
    supplyPrice: number;
    priceUnit?: string;
    effectiveStartAt?: string;
    effectiveEndAt?: string;
    status?: string;
    remark?: string;
  }>;
};

export type SystemSupplierPaymentAccountPayload = {
  accountName: string;
  taxpayerNo: string;
  accountNo: string;
  bankName: string;
  isDefault?: boolean;
  status?: string;
  remark?: string;
};

export type SystemSupplierProductPriceOption = {
  id: number;
  supplierId: number;
  supplierName: string;
  supplierType?: string;
  supplierTypeLabel?: string;
  productId: number;
  productNameSnapshot?: string;
  supplyPrice: number;
  priceUnit?: string;
};

export type SystemSupplierOrder = {
  id: number;
  orderNo: string;
  studentId?: number;
  customerId?: number;
  customerName?: string;
  phone?: string;
  productId?: number;
  productName?: string;
  amount: number;
  paidAmount: number;
  paymentStatus?: string;
  status?: string;
  refundStatus?: string;
  orderEffectStatus?: string;
  supplierId?: number;
  supplierProductPriceId?: number;
  supplierProductNameSnapshot?: string;
  supplierPriceSnapshot?: number;
  supplierPriceUnitSnapshot?: string;
  supplierExpenseId?: number;
  supplierExpenseNo?: string;
  supplierExpensePaymentStatus?: string;
  supplierExpenseApplicationId?: number;
  supplierExpenseApplicationNo?: string;
  supplierExpenseApprovalStatus?: string;
  ownerId?: number;
  ownerName?: string;
  createdAt?: string;
  paidAt?: string;
};

export async function fetchSystemSuppliers(params?: {
  keyword?: string;
  supplierType?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: SystemSupplier[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/system/suppliers", { params });
  return response.data.data;
}

export async function fetchSystemSupplierProductPriceOptions(params?: {
  keyword?: string;
  productId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<{
    items: SystemSupplierProductPriceOption[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/system/supplier-product-prices/options", { params });
  return response.data.data;
}

export async function fetchSystemSupplierDetail(id: number) {
  const response = await apiClient.get<ApiResponse<SystemSupplier>>(
    `/api/admin/system/suppliers/${id}`,
  );
  return response.data.data;
}

export async function fetchSystemSupplierOrders(
  id: number,
  params?: { keyword?: string; page?: number; pageSize?: number },
) {
  const response = await apiClient.get<ApiResponse<{
    items: SystemSupplierOrder[];
    page: number;
    pageSize: number;
    total: number;
  }>>(`/api/admin/system/suppliers/${id}/orders`, { params });
  return response.data.data;
}

export async function createSystemSupplier(payload: SystemSupplierPayload) {
  const response = await apiClient.post<ApiResponse<SystemSupplier>>(
    "/api/admin/system/suppliers",
    payload,
  );
  return response.data.data;
}

export async function updateSystemSupplier(id: number, payload: SystemSupplierPayload) {
  const response = await apiClient.put<ApiResponse<SystemSupplier>>(
    `/api/admin/system/suppliers/${id}`,
    payload,
  );
  return response.data.data;
}

export async function saveSystemSupplierPrices(
  id: number,
  productPrices: SystemSupplierPayload["productPrices"],
) {
  const response = await apiClient.post<ApiResponse<SystemSupplier>>(
    `/api/admin/system/suppliers/${id}/product-prices`,
    { productPrices },
  );
  return response.data.data;
}

export async function setSystemSupplierEnabled(id: number, enabled: boolean) {
  const response = await apiClient.post<ApiResponse<SystemSupplier>>(
    `/api/admin/system/suppliers/${id}/${enabled ? "enable" : "disable"}`,
  );
  return response.data.data;
}

export async function fetchSystemSupplierPaymentAccounts(supplierId: number) {
  const response = await apiClient.get<ApiResponse<SystemSupplierPaymentAccount[]>>(
    `/api/admin/system/suppliers/${supplierId}/payment-accounts`,
  );
  return response.data.data;
}

export async function createSystemSupplierPaymentAccount(
  supplierId: number,
  payload: SystemSupplierPaymentAccountPayload,
) {
  const response = await apiClient.post<ApiResponse<SystemSupplierPaymentAccount>>(
    `/api/admin/system/suppliers/${supplierId}/payment-accounts`,
    payload,
  );
  return response.data.data;
}

export async function updateSystemSupplierPaymentAccount(
  supplierId: number,
  accountId: number,
  payload: SystemSupplierPaymentAccountPayload,
) {
  const response = await apiClient.put<ApiResponse<SystemSupplierPaymentAccount>>(
    `/api/admin/system/suppliers/${supplierId}/payment-accounts/${accountId}`,
    payload,
  );
  return response.data.data;
}

export async function deleteSystemSupplierPaymentAccount(supplierId: number, accountId: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/system/suppliers/${supplierId}/payment-accounts/${accountId}`,
  );
  return response.data.data;
}

export async function setSystemSupplierPaymentAccountDefault(supplierId: number, accountId: number) {
  const response = await apiClient.post<ApiResponse<SystemSupplierPaymentAccount>>(
    `/api/admin/system/suppliers/${supplierId}/payment-accounts/${accountId}/default`,
  );
  return response.data.data;
}
