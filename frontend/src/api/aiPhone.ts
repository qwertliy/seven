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

export type AiPhoneDeviceItem = {
  deviceId?: string;
  deviceSn?: string;
  deviceName?: string;
  employeeName?: string;
  employeeId?: string;
  departmentName?: string;
  areaName?: string;
  status?: number | string | boolean;
  statusText?: string;
  isLocked?: boolean;
  brand?: string;
  model?: string;
  battery?: number | null;
  usedSpace?: number | null;
  actualSpace?: number | null;
  totalSpace?: number | null;
  storagePercent?: number | null;
  currentSimMobile?: string;
  currentSimMobiles?: string[];
  dpcVersion?: string;
  romVersion?: string;
  androidVersion?: string;
  systemVersion?: string;
  harmonyVersion?: string;
  screenStatus?: number | string;
  activeAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type AiPhoneDeviceListResponse = {
  items: AiPhoneDeviceItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type AiPhoneDeviceQuery = {
  keyword?: string;
  departmentIds?: string[];
  page?: number;
  pageSize?: number;
};

export type AiPhoneDeviceAppItem = {
  deviceAppId?: string | number;
  appIcon?: string;
  appName?: string;
  packageName?: string;
  versionText?: string;
  statusText?: string;
  typeText?: string;
  controlStatusText?: string;
  isRunning?: boolean;
  firstInstallTime?: string;
  lastUpdateTime?: string;
  createdAt?: string;
};

export type AiPhoneAppUsageSummaryItem = {
  deviceAppId?: string | number;
  appIcon?: string;
  appName?: string;
  packageName?: string;
  useTime?: string;
  launchCount?: number;
  millisecond?: number;
  tm?: string;
  days?: string;
};

export type AiPhoneAppUsageTimelineItem = {
  time?: string;
  code?: string | number;
  codeText?: string;
  millisecond?: number;
  useTime?: string;
  apps: Array<{
    appIcon?: string;
    appName?: string;
    millisecond?: number;
    useTime?: string;
  }>;
};

export type AiPhoneOperationLogItem = {
  logId?: string | number;
  operation?: string;
  content?: string;
  createUser?: string;
  createdAt?: string;
  ip?: string;
  logDate?: string;
  messageType?: string | number;
  remark?: string;
};

export type AiPhoneFootprintItem = {
  date?: string;
  country?: string;
  province?: string;
  city?: string;
  county?: string;
  location?: string;
  address?: string;
  detailAddress?: string;
};

export type AiPhoneSimpleListResponse<T> = {
  items: T[];
  total: number;
  totalUseTime?: string;
  totalMillisecond?: number;
};

export type AiPhonePagedListResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

function cleanParams(params: Record<string, unknown>) {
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

export async function fetchAiPhoneDevices(params: AiPhoneDeviceQuery) {
  const response = await apiClient.get<ApiResponse<AiPhoneDeviceListResponse>>(
    "/api/admin/ai-phone/devices",
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceDetail(deviceSn: string) {
  const response = await apiClient.get<ApiResponse<AiPhoneDeviceItem>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}`
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceApps(
  deviceSn: string,
  params: { deviceId?: string; keyword?: string }
) {
  const response = await apiClient.get<ApiResponse<AiPhoneSimpleListResponse<AiPhoneDeviceAppItem>>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/apps`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceUsageSummary(
  deviceSn: string,
  params: { deviceId?: string; beginDate?: string; endDate?: string; packageName?: string }
) {
  const response = await apiClient.get<ApiResponse<AiPhoneSimpleListResponse<AiPhoneAppUsageSummaryItem>>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/usage-summary`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceUsageTimeline(
  deviceSn: string,
  params: { deviceId?: string; today?: string }
) {
  const response = await apiClient.get<ApiResponse<AiPhoneSimpleListResponse<AiPhoneAppUsageTimelineItem>>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/usage-timeline`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceOperationLogs(
  deviceSn: string,
  params: {
    deviceId?: string;
    page?: number;
    pageSize?: number;
    beginDate?: string;
    endDate?: string;
    keyword?: string;
  }
) {
  const response = await apiClient.get<ApiResponse<AiPhonePagedListResponse<AiPhoneOperationLogItem>>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/operation-logs`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceFootprints(
  deviceSn: string,
  params: { beginDate?: string; endDate?: string }
) {
  const response = await apiClient.get<ApiResponse<AiPhoneSimpleListResponse<AiPhoneFootprintItem>>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/footprints`,
    { params: cleanParams(params) }
  );
  return response.data.data;
}

export async function executeAiPhoneDeviceAction(
  deviceSn: string,
  payload: { action: string; deviceId?: string; employeeNo?: string }
) {
  const response = await apiClient.post<ApiResponse<{ submitted: boolean }>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/actions`,
    payload
  );
  return response.data.data;
}
