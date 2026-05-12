import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type AiPhoneEmployeeItem = {
  employeeName?: string;
  employeeId?: string | number;
  appAccount?: string;
  appNickName?: string;
  mobile?: string;
  department?: string;
  position?: string;
  status?: number | string;
  statusText?: string;
  localUser?: {
    id: number;
    username: string;
    realName: string;
    avatar?: string;
    phone?: string;
    email?: string;
    companyId?: number;
    companyName?: string;
    departmentId?: number;
    departmentName?: string;
    postId?: number;
    postName?: string;
    status: string;
    tokenVersion: number;
    lastLoginAt?: string;
  } | null;
};

export type AiPhoneEmployeeListResponse = {
  items: AiPhoneEmployeeItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type AiPhoneEmployeeQuery = {
  keyword?: string;
  page?: number;
  pageSize?: number;
};

function cleanParams(params: AiPhoneEmployeeQuery) {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== "")
  );
}

export async function fetchAiPhoneEmployees(params: AiPhoneEmployeeQuery) {
  const response = await apiClient.get<ApiResponse<AiPhoneEmployeeListResponse>>(
    "/api/admin/ai-phone/employees",
    { params: cleanParams(params) }
  );
  return response.data.data;
}
