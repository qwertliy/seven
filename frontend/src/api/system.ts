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
  status?: string;
};

export type SystemOrderChannel = {
  id: number;
  channelCode: string;
  channelName: string;
  channelType: string;
  isSystem: boolean;
  status: string;
  sort: number;
  remark?: string;
  productPrices: SystemOrderChannelProductPrice[];
  createdAt?: string;
  updatedAt?: string;
};

export type SystemOrderChannelListResponse = {
  items: SystemOrderChannel[];
  page: number;
  pageSize: number;
  total: number;
};

export type SystemOrderChannelOption = {
  value: number;
  label: string;
  channelType: string;
  isSystem: boolean;
};

export type SystemOrderChannelPayload = {
  channelCode?: string;
  channelName: string;
  channelType: string;
  status: string;
  sort: number;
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
  const response = await apiClient.get<ApiResponse<SystemOrderChannelListResponse>>(
    "/api/admin/system/order-channels",
    { params },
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

export async function deleteSystemOrderChannel(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/system/order-channels/${id}`,
  );
  return response.data.data;
}
