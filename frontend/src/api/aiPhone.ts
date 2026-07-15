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
  bindStatus?: string;
  bindReason?: string;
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
  bindStatus?: string;
  bindReason?: string;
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
  stats?: {
    totalCount?: number;
    totalDurationSeconds?: number;
    averageDurationSeconds?: number;
    receiveCount?: number;
    sendCount?: number;
    unknownCount?: number;
    boundCount?: number;
    unboundCount?: number;
    deletedCount?: number;
  };
};

function cleanParams(params: Record<string, unknown>) {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== "",
    ),
  );
}

function buildRepeatedParams(params: Record<string, unknown>) {
  const searchParams = new URLSearchParams();
  Object.entries(cleanParams(params)).forEach(([key, value]) => {
    if (Array.isArray(value)) {
      value.forEach((item) => {
        if (item !== undefined && item !== null && item !== "") {
          searchParams.append(key, String(item));
        }
      });
      return;
    }
    if (value !== null) {
      searchParams.set(key, String(value));
    }
  });
  return searchParams;
}

export async function fetchAiPhoneEmployees(params: AiPhoneEmployeeQuery) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneEmployeeListResponse>
  >("/api/admin/ai-phone/employees", { params: cleanParams(params) });
  return response.data.data;
}

export async function fetchAiPhoneDevices(params: AiPhoneDeviceQuery) {
  const response = await apiClient.get<ApiResponse<AiPhoneDeviceListResponse>>(
    "/api/admin/ai-phone/devices",
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceDetail(deviceSn: string) {
  const response = await apiClient.get<ApiResponse<AiPhoneDeviceItem>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}`,
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceApps(
  deviceSn: string,
  params: { deviceId?: string; keyword?: string },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneSimpleListResponse<AiPhoneDeviceAppItem>>
  >(`/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/apps`, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneDeviceUsageSummary(
  deviceSn: string,
  params: {
    deviceId?: string;
    beginDate?: string;
    endDate?: string;
    packageName?: string;
  },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneSimpleListResponse<AiPhoneAppUsageSummaryItem>>
  >(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/usage-summary`,
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceUsageTimeline(
  deviceSn: string,
  params: { deviceId?: string; today?: string },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneSimpleListResponse<AiPhoneAppUsageTimelineItem>>
  >(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/usage-timeline`,
    { params: cleanParams(params) },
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
  },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneOperationLogItem>>
  >(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/operation-logs`,
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchAiPhoneDeviceFootprints(
  deviceSn: string,
  params: { beginDate?: string; endDate?: string },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneSimpleListResponse<AiPhoneFootprintItem>>
  >(`/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/footprints`, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function executeAiPhoneDeviceAction(
  deviceSn: string,
  payload: { action: string; deviceId?: string; employeeNo?: string },
) {
  const response = await apiClient.post<ApiResponse<{ submitted: boolean }>>(
    `/api/admin/ai-phone/devices/${encodeURIComponent(deviceSn)}/actions`,
    payload,
  );
  return response.data.data;
}

export type AiPhoneDepartmentItem = {
  id?: number;
  externalId?: string;
  parentExternalId?: string | null;
  departmentName?: string;
  departmentPath?: string | null;
  sort?: number;
  status?: string;
  lastSyncedAt?: string | null;
};

export type AiPhoneCustomerItem = {
  id: number;
  externalId?: string;
  customerName?: string | null;
  customerPhone?: string | null;
  customerStatus?: string | null;
  source?: string | null;
  tags?: string[];
  tagIds?: number[];
  interestItems?: string[];
  channelId?: number | null;
  followStatusId?: number | string | null;
  remark?: string | null;
  creatorExternalId?: string | null;
  creatorName?: string | null;
  creatorLocalUserId?: number | null;
  employeeExternalId?: string | null;
  employeeName?: string | null;
  localUserId?: number | null;
  departmentExternalId?: string | null;
  departmentName?: string | null;
  assignedAt?: string | null;
  thirdCreatedAt?: string | null;
  basicDetailSyncedAt?: string | null;
  followDetailSyncedAt?: string | null;
  lastSyncedAt?: string | null;
};

export type AiPhoneCustomerLeadItem = AiPhoneCustomerItem & {
  leadId?: number | null;
  leadNo?: string | null;
  leadStatus?: string | null;
  ownerId?: number | null;
  ownerName?: string | null;
  businessAssignedAt?: string | null;
  inPublicPool?: boolean;
  recycledAt?: string | null;
  recycleReason?: string | null;
  claimedAt?: string | null;
  claimCount?: number;
  lastFollowUserName?: string | null;
  lastFollowAt?: string | null;
};

export type AiPhoneCustomerLeadView = "pending" | "assigned" | "pool";

export type AiPhonePendingCustomerFormOptions = {
  channels: Array<{
    id: number;
    externalId?: string;
    channelName?: string | null;
    channelCode?: string | null;
  }>;
  tags: Array<{
    id: number;
    externalId?: string;
    tagName?: string | null;
  }>;
  followStatuses: Array<{
    id: number | string;
    name?: string | null;
    groupId?: string | null;
    groupName?: string | null;
  }>;
  interestFields: Array<{
    id: number;
    externalId?: string;
    fieldName?: string | null;
    fieldKey?: string | null;
    isRequired?: boolean;
    options?: Array<Record<string, unknown>>;
  }>;
};

export type AiPhonePendingCustomerCreateResult = {
  remoteResponse?: Record<string, unknown> | null;
  createdCustomer?: AiPhoneCustomerLeadItem | null;
  localSyncedCount?: number;
};

export type AiPhonePendingCustomerImportResult = {
  submitted: boolean;
  fileUrl: string;
  importTaskId?: string | number | null;
  message?: string;
};

export type AiPhonePendingCustomerImportHistoryItem = {
  importTaskId?: string | number;
  startAt?: string | null;
  typeText?: string | null;
  status?: string | number | null;
  statusText?: string | null;
  successNum?: number;
  failNum?: number;
  fileUrl?: string | null;
  remark?: string | null;
};

export type AiPhonePendingCustomerImportRecordItem = {
  autoId?: string | number;
  rowNum?: string | number;
  failReason?: string | null;
  createdAt?: string | null;
  importData?: Record<string, unknown>;
};

export type AiPhoneCustomerLeadListResponse =
  AiPhonePagedListResponse<AiPhoneCustomerLeadItem> & {
    stats?: {
      total?: number;
      pending?: number;
      assigned?: number;
      pool?: number;
    };
  };

export type AiPhoneCustomerDetail = {
  customer: AiPhoneCustomerItem;
  profile?: {
    customerName?: string | null;
    customerPhone?: string | null;
    wechat?: string | null;
    source?: string | null;
    sourceCode?: string | null;
    channelType?: string | null;
    createType?: string | null;
    customerStatus?: string | null;
    remark?: string | null;
    createdAt?: string | null;
    groups?: string[];
    tags?: string[];
    interestItems?: string[];
    wechatCustomer?: unknown;
  };
  basicDetail?: {
    id?: number;
    externalCustomerId?: string;
    summary?: string | null;
    profile?: Record<string, unknown>;
    basicInfo?: Record<string, unknown>;
    salesInteractionStats?: Array<Record<string, unknown>>;
    lastSyncedAt?: string | null;
  } | null;
  followRecords: Array<{
    id?: number;
    externalId?: string;
    followTypeCode?: string | null;
    followType?: string | null;
    followContent?: string | null;
    followUserName?: string | null;
    followDepartmentName?: string | null;
    title?: string | null;
    images?: unknown[];
    videos?: unknown[];
    addedTags?: string[];
    removedTags?: string[];
    rawData?: Record<string, unknown>;
    rawDetail?: Record<string, unknown>;
    followAt?: string | null;
    lastSyncedAt?: string | null;
  }>;
  interaction: {
    callCount?: number;
    callDurationSeconds?: number;
    latestCallAt?: string | null;
    followCount?: number;
    lastFollowAt?: string | null;
    primaryUser?: {
      userId?: string | null;
      userName?: string | null;
      userMobile?: string | null;
      employeeTypeName?: string | null;
    } | null;
    callStats?: {
      totalCalls?: number;
      totalDuration?: number;
      connectedCalls?: number;
      unconnectedCalls?: number;
      outgoingCalls?: number;
      incomingCalls?: number;
      effectiveCalls?: number;
      averageDuration?: number;
    };
  };
};

export type AiPhoneCallRecordItem = {
  id?: number;
  externalId?: string;
  employeeExternalId?: string | null;
  employeeName?: string | null;
  departmentName?: string | null;
  customerName?: string | null;
  selfNumber?: string | null;
  peerNumber?: string | null;
  peerNormalizedPhone?: string | null;
  callType?: string | null;
  durationSeconds?: number;
  startedAt?: string | null;
  recordingUrl?: string | null;
  detailSynced?: boolean;
  transcriptStatus?: string | null;
  insightStatus?: string | null;
  bindStatus?: string | null;
  bindStatusLabel?: string | null;
  bindReason?: string | null;
  matchedCustomerCount?: number;
  matchedLeadCount?: number;
  autoCreatedLeadId?: number | null;
  matches?: Array<{
    id?: number;
    targetType?: string;
    targetId?: number;
    targetName?: string | null;
    targetPhone?: string | null;
    ownerId?: number | null;
    matchType?: string;
    isSelected?: boolean;
  }>;
  detail?: {
    transcriptSegments?: Array<Record<string, unknown>>;
    transcriptText?: string | null;
    aiInsight?: string | null;
    aiInsightJson?: unknown;
    generatedAt?: string | null;
  } | null;
};

export type AiPhoneSmsRecordItem = {
  id?: number;
  externalId?: string;
  employeeName?: string | null;
  departmentName?: string | null;
  senderNumber?: string | null;
  receiverNumber?: string | null;
  content?: string | null;
  direction?: string | null;
  sentAt?: string | null;
};

export type AiPhoneWechatCallRecordItem = {
  id?: number;
  externalId?: string;
  employeeName?: string | null;
  departmentName?: string | null;
  wechatNickname?: string | null;
  wechatAccount?: string | null;
  durationSeconds?: number;
  startedAt?: string | null;
  recordingUrl?: string | null;
};

export type AiPhoneVisitRecordItem = {
  id?: number;
  externalId?: string;
  employeeName?: string | null;
  departmentName?: string | null;
  customerName?: string | null;
  customerPhone?: string | null;
  checkinStatus?: string | null;
  bindStatus?: string | null;
  startedAt?: string | null;
  startLocation?: string | null;
  endedAt?: string | null;
  endLocation?: string | null;
  faceImageUrl?: string | null;
  audioItems?: Array<Record<string, unknown>>;
};

export type AiPhoneSyncJobItem = {
  id?: number;
  jobCode?: string;
  jobName?: string;
  syncType?: string;
  handlerKey?: string;
  intervalMinutes?: number;
  lookbackMinutes?: number;
  enabled?: boolean;
  lastRunAt?: string | null;
  nextRunAt?: string | null;
  lastSuccessAt?: string | null;
  lastError?: string | null;
  settings?: Record<string, unknown>;
  status?: string;
  syncTypeLabel?: string;
  handlerLabel?: string;
};

export type AiPhoneSyncRunSummary = {
  scanned?: number;
  sent?: number;
  failed?: number;
  fetched?: number;
  created?: number;
  updated?: number;
};

export type AiPhoneSyncRunItem = {
  id?: number;
  jobId?: number;
  syncType?: string;
  windowStart?: string | null;
  windowEnd?: string | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  status?: string;
  fetchedCount?: number;
  createdCount?: number;
  updatedCount?: number;
  failedCount?: number;
  errorMessage?: string | null;
  requestPayload?: Record<string, unknown>;
  responseSummary?: Record<string, unknown>;
};

export type AiPhoneSyncRunLogItem = {
  id?: number;
  runId?: number;
  stage?: string;
  level?: string;
  message?: string;
  detail?: unknown;
  createdAt?: string | null;
};

export async function fetchAiPhoneMessageDepartments() {
  const response = await apiClient.get<
    ApiResponse<{ items: AiPhoneDepartmentItem[] }>
  >("/api/admin/ai-phone/messages/departments");
  return response.data.data.items;
}

export async function fetchAiPhoneCustomerLeadDepartments() {
  const response = await apiClient.get<
    ApiResponse<{ items: AiPhoneDepartmentItem[] }>
  >("/api/admin/ai-phone/customer-leads/departments");
  return response.data.data.items;
}

export async function fetchAiPhoneCustomerLeads(params: {
  view?: AiPhoneCustomerLeadView;
  keyword?: string;
  departmentExternalId?: string;
  customerStatus?: string;
  tag?: string;
  interestItem?: string;
  source?: string;
  sources?: string[];
  ownerEmployeeId?: string;
  startTime?: string;
  endTime?: string;
  recycledStartTime?: string;
  recycledEndTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhoneCustomerLeadListResponse>
  >("/api/admin/ai-phone/customer-leads", {
    params: cleanParams(params),
    paramsSerializer: {
      serialize: (value) => buildRepeatedParams(value as Record<string, unknown>).toString(),
    },
  });
  return response.data.data;
}

export async function fetchAiPhonePendingCustomerFormOptions() {
  const response = await apiClient.get<ApiResponse<AiPhonePendingCustomerFormOptions>>(
    "/api/admin/ai-phone/customer-leads/form-options",
  );
  return response.data.data;
}

export async function createAiPhonePendingCustomer(payload: {
  customerName: string;
  customerPhone: string;
  channelId: number;
  tagIds?: number[];
  interestValues?: string[];
}) {
  const response = await apiClient.post<ApiResponse<AiPhonePendingCustomerCreateResult>>(
    "/api/admin/ai-phone/customer-leads/create",
    payload,
  );
  return response.data.data;
}

export async function importAiPhonePendingCustomers(payload: {
  fileUrl: string;
}) {
  const response = await apiClient.post<ApiResponse<AiPhonePendingCustomerImportResult>>(
    "/api/admin/ai-phone/customer-leads/import",
    payload,
  );
  return response.data.data;
}

export async function fetchAiPhonePendingCustomerImportHistories(params: {
  page?: number;
  pageSize?: number;
  detailPage?: number;
  detailPageSize?: number;
  importTaskId?: string | number;
}) {
  const response = await apiClient.get<
    ApiResponse<{
      items: AiPhonePendingCustomerImportHistoryItem[];
      page: number;
      pageSize: number;
      total: number;
      detail?: {
        items: AiPhonePendingCustomerImportRecordItem[];
        page: number;
        pageSize: number;
        total: number;
        importTaskId: string;
      } | null;
    }>
  >("/api/admin/ai-phone/customer-leads/import-histories", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneAllCustomersForLeads(params: {
  keyword?: string;
  departmentExternalId?: string;
  employeeName?: string;
  tag?: string;
  interestItem?: string;
  source?: string;
  assignedStartTime?: string;
  assignedEndTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerItem>>
  >("/api/admin/ai-phone/customer-leads/all-customers", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function syncAiPhoneAllCustomersForLeads(payload?: {
  view?: "pending" | "assigned" | "pool";
  pageSize?: number;
  maxPages?: number;
  pageConcurrency?: number;
  detailConcurrency?: number;
  basicDetailLimit?: number;
  followDetailLimit?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<{
      scannedCount?: number;
      queuedCount?: number;
      successCount?: number;
      failedCount?: number;
      createdCount?: number;
      updatedCount?: number;
      thirdPartyTotal?: number;
      localTotalBefore?: number;
      localTotalAfter?: number;
      remainingDiffCount?: number;
      totalCheckPassed?: boolean;
      totalCheckMessage?: string;
      pageFetchSuccessCount?: number;
      pageFetchFailedCount?: number;
      pageFetchRequestedCount?: number;
      hasMore?: boolean;
      latestLocalCreatedAt?: string | null;
      manualWindowMode?: string;
      normalizedCreatedTimeCount?: number;
    }>
  >("/api/admin/ai-phone/customer-leads/sync", payload || {});
  return response.data.data;
}

export type AiPhoneCustomerConsistencyCheckItem = {
  view: AiPhoneCustomerLeadView;
  thirdPartyTotal: number;
  localTotalBefore: number;
  localTotalAfter: number;
  needsSync: boolean;
  synced: boolean;
  createdCount: number;
  updatedCount: number;
  failedCount: number;
  remainingDiffCount: number;
  totalCheckPassed: boolean;
  totalCheckMessage?: string;
};

export async function checkAiPhoneCustomerLeadConsistency(payload?: {
  views?: AiPhoneCustomerLeadView[];
  pageSize?: number;
  maxPages?: number;
  pageConcurrency?: number;
  detailConcurrency?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<{
      items: AiPhoneCustomerConsistencyCheckItem[];
      checkedCount: number;
      syncedCount: number;
      syncedViews: AiPhoneCustomerLeadView[];
      totalCheckPassed: boolean;
    }>
  >("/api/admin/ai-phone/customer-leads/sync/consistency-check", payload || {});
  return response.data.data;
}

export type AiPhoneCustomerSyncLogItem = {
  id: number;
  syncType: string;
  triggerType: string;
  status: string;
  operatorId?: number | null;
  operatorName?: string | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  durationMs?: number | null;
  windowStart?: string | null;
  windowEnd?: string | null;
  latestLocalCreatedAt?: string | null;
  scannedCount: number;
  queuedCount: number;
  successCount: number;
  failedCount: number;
  fetchedCount: number;
  createdCount: number;
  updatedCount: number;
  thirdPartyTotal: number;
  localTotalBefore: number;
  localTotalAfter: number;
  remainingDiffCount: number;
  totalCheckPassed: boolean;
  totalCheckMessage?: string | null;
  pageFetchRequestedCount: number;
  pageFetchSuccessCount: number;
  pageFetchFailedCount: number;
  basicDetailTargetCount: number;
  basicDetailSyncedCount: number;
  basicDetailFailedCount: number;
  followDetailTargetCount: number;
  followDetailSyncedCount: number;
  followDetailFailedCount: number;
  hasMore: boolean;
  requestPayload?: Record<string, unknown> | null;
  responseSummary?: Record<string, unknown> | null;
  responseSnapshot?: unknown;
  errorMessage?: string | null;
  createdAt?: string | null;
};

export async function syncAiPhoneAllCustomersFullRepair(payload?: {
  pageSize?: number;
  maxPages?: number;
  pageConcurrency?: number;
  detailConcurrency?: number;
  basicDetailLimit?: number;
  followDetailLimit?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<{
      scannedCount?: number;
      queuedCount?: number;
      successCount?: number;
      failedCount?: number;
      createdCount?: number;
      updatedCount?: number;
      thirdPartyTotal?: number;
      localTotalBefore?: number;
      localTotalAfter?: number;
      remainingDiffCount?: number;
      totalCheckPassed?: boolean;
      totalCheckMessage?: string;
      pageFetchSuccessCount?: number;
      pageFetchFailedCount?: number;
      pageFetchRequestedCount?: number;
      hasMore?: boolean;
      manualWindowMode?: string;
    }>
  >("/api/admin/ai-phone/customer-leads/sync/full-repair", payload || {});
  return response.data.data;
}

export async function syncAiPhoneCustomerDetailsForLeads(payload?: {
  limit?: number;
  detailConcurrency?: number;
  detailTtlHours?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<{
      scannedCount?: number;
      queuedCount?: number;
      successCount?: number;
      failedCount?: number;
      basicDetailTargetCount?: number;
      basicDetailSyncedCount?: number;
      basicDetailFailedCount?: number;
      followDetailTargetCount?: number;
      followDetailSyncedCount?: number;
      followDetailFailedCount?: number;
      remainingDiffCount?: number;
      totalCheckPassed?: boolean;
      totalCheckMessage?: string;
      hasMore?: boolean;
    }>
  >("/api/admin/ai-phone/customer-leads/sync/details", payload || {});
  return response.data.data;
}

export async function fetchAiPhoneCustomerSyncLogs(params: {
  syncType?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerSyncLogItem>>
  >("/api/admin/ai-phone/customer-leads/sync-logs", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function assignAiPhoneCustomerLeads(payload: {
  customerIds: number[];
  ownerId: number;
  view?: AiPhoneCustomerLeadView;
}) {
  const response = await apiClient.post<
    ApiResponse<{ assignedCount: number }>
  >("/api/admin/ai-phone/customer-leads/assign", payload);
  return response.data.data;
}

export async function recycleAiPhoneCustomerLeads(payload: {
  customerIds: number[];
  view?: AiPhoneCustomerLeadView;
}) {
  const response = await apiClient.post<
    ApiResponse<{ recycledCount: number }>
  >("/api/admin/ai-phone/customer-leads/recycle", payload);
  return response.data.data;
}

export async function claimAiPhoneCustomerLeads(payload: {
  customerIds: number[];
}) {
  const response = await apiClient.post<
    ApiResponse<{
      claimedCount: number;
      failedCount: number;
      failedItems?: Array<{ customerId?: number; customerName?: string; reason?: string }>;
    }>
  >("/api/admin/ai-phone/customer-leads/claim", payload);
  return response.data.data;
}

export async function updateAiPhoneCustomerLead(
  customerId: number,
  payload: {
    view: AiPhoneCustomerLeadView;
    customerName?: string;
    channelId?: number;
    tagIds?: number[];
    interestValues?: string[];
    followStatusId?: number;
    remark?: string;
  },
) {
  const response = await apiClient.put<ApiResponse<{ updated: boolean; customerId: number }>>(
    `/api/admin/ai-phone/customer-leads/${customerId}`,
    payload,
  );
  return response.data.data;
}

export async function deleteAiPhoneCustomerLeads(payload: {
  customerIds: number[];
  view: AiPhoneCustomerLeadView;
}) {
  const response = await apiClient.post<ApiResponse<{ deletedCount: number }>>(
    "/api/admin/ai-phone/customer-leads/delete",
    payload,
  );
  return response.data.data;
}

export async function fetchAiPhoneCustomerDetail(customerId: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneCustomerDetail>>(
    `/api/admin/ai-phone/customer-leads/${customerId}`,
  );
  return response.data.data;
}

export async function syncAiPhoneCustomerDetail(customerId: number) {
  const response = await apiClient.post<
    ApiResponse<{
      customerId: number;
      basicSynced: boolean;
      basicFailed: boolean;
      basicMessage?: string | null;
      followSynced: boolean;
      followFailed: boolean;
      followMessage?: string | null;
      followCreatedCount: number;
      followUpdatedCount: number;
    }>
  >(`/api/admin/ai-phone/customer-leads/${customerId}/sync-detail`);
  return response.data.data;
}

export async function fetchAiPhoneCustomerLeadMatchDetail(phone?: string | null) {
  const response = await apiClient.get<
    ApiResponse<{
      matched: boolean;
      matchedCount: number;
      detail: AiPhoneCustomerDetail | null;
      lead: AiPhoneCustomerLeadItem | null;
    }>
  >("/api/admin/ai-phone/customer-leads/match-detail", {
    params: cleanParams({ phone }),
  });
  return response.data.data;
}

export type AiPhoneCustomerFieldItem = {
  id: number;
  externalId: string;
  fieldName?: string | null;
  fieldKey?: string | null;
  fieldType?: string | null;
  fieldCategory?: string | null;
  isRequired: boolean;
  enabled: boolean;
  sort: number;
  options?: unknown;
  thirdUpdatedAt?: string | null;
  lastSyncedAt?: string | null;
  rawPayload?: Record<string, unknown> | null;
  createdAt?: string | null;
  updatedAt?: string | null;
};

export type AiPhoneCustomerFieldSyncResult = {
  fetchedCount: number;
  createdCount: number;
  updatedCount: number;
  items: AiPhoneCustomerFieldItem[];
};

export type AiPhoneCustomerFieldUpdatePayload = {
  fieldName: string;
  inputType: number;
  fieldType?: string;
  itemEnums: Array<{ label: string; value?: string }>;
  required: boolean;
  enable: boolean;
  remark?: string;
};

export async function fetchAiPhoneCustomerFields(params: {
  keyword?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerFieldItem>>
  >("/api/admin/ai-phone/customer-fields", { params: cleanParams(params) });
  return response.data.data;
}

export async function syncAiPhoneCustomerFields() {
  const response = await apiClient.post<
    ApiResponse<AiPhoneCustomerFieldSyncResult>
  >("/api/admin/ai-phone/customer-fields/sync");
  return response.data.data;
}

export async function fetchAiPhoneCustomerFieldDetail(fieldId: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneCustomerFieldItem>>(
    `/api/admin/ai-phone/customer-fields/${fieldId}`,
  );
  return response.data.data;
}

export async function updateAiPhoneCustomerField(
  fieldId: number,
  payload: AiPhoneCustomerFieldUpdatePayload,
) {
  const response = await apiClient.put<ApiResponse<AiPhoneCustomerFieldItem>>(
    `/api/admin/ai-phone/customer-fields/${fieldId}`,
    payload,
  );
  return response.data.data;
}

export async function deleteAiPhoneCustomerField(fieldId: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean; id: number }>>(
    `/api/admin/ai-phone/customer-fields/${fieldId}`,
  );
  return response.data.data;
}

export type AiPhoneCustomerLifecycleStatus = {
  id: string;
  name: string;
  sort: number;
  timeFlag: boolean;
  amountFlag: boolean;
  isDealed: boolean;
  createdAt?: string | null;
  updatedAt?: string | null;
  rawPayload?: Record<string, unknown> | null;
};

export type AiPhoneCustomerLifecycleGroup = {
  id: string;
  name: string;
  remark?: string;
  isDefault: boolean;
  createdBy?: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  departments: Array<{ id: string; name: string }>;
  statuses: AiPhoneCustomerLifecycleStatus[];
  rawPayload?: Record<string, unknown> | null;
};

export type AiPhoneCustomerGroupItem = {
  id: string;
  name: string;
  level: number;
  levelText: string;
  type: number;
  typeText: string;
  customerCount: number;
  description?: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  rawPayload?: Record<string, unknown> | null;
};

export type AiPhoneCustomerChannelItem = {
  id: string;
  name: string;
  code?: string;
  type: number;
  customerCount: number;
  canDelete: boolean;
  status: number;
  statusText: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  rawPayload?: Record<string, unknown> | null;
};

export type AiPhoneCustomerTagItem = {
  id: string;
  name: string;
  description?: string;
  type: number;
  typeText: string;
  objectType: number;
  customerCount: number;
  createdBy?: string;
  createdAt?: string | null;
  updatedAt?: string | null;
  departments: Array<{ id: string; name: string }>;
  rawPayload?: Record<string, unknown> | null;
};

export async function fetchAiPhoneCustomerLifecycleGroups() {
  const response = await apiClient.get<
    ApiResponse<{ items: AiPhoneCustomerLifecycleGroup[]; total: number }>
  >("/api/admin/ai-phone/customer-config/lifecycles");
  return response.data.data;
}

export async function syncAiPhoneCustomerLifecycleGroups() {
  const response = await apiClient.post<
    ApiResponse<{ items: AiPhoneCustomerLifecycleGroup[]; total: number }>
  >("/api/admin/ai-phone/customer-config/lifecycles/sync");
  return response.data.data;
}

export async function fetchAiPhoneCustomerGroups(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerGroupItem>>
  >("/api/admin/ai-phone/customer-config/groups", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function syncAiPhoneCustomerGroups(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerGroupItem>>
  >("/api/admin/ai-phone/customer-config/groups/sync", undefined, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneCustomerChannels(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerChannelItem>>
  >("/api/admin/ai-phone/customer-config/channels", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function syncAiPhoneCustomerChannels(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerChannelItem>>
  >("/api/admin/ai-phone/customer-config/channels/sync", undefined, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneCustomerTags(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerTagItem> & {
      statistics?: Record<string, number>;
    }>
  >("/api/admin/ai-phone/customer-config/tags", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function syncAiPhoneCustomerTags(params: {
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.post<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCustomerTagItem> & {
      statistics?: Record<string, number>;
    }>
  >("/api/admin/ai-phone/customer-config/tags/sync", undefined, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneCallRecords(params: {
  keyword?: string;
  departmentExternalId?: string;
  employeeName?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneCallRecordItem>>
  >("/api/admin/ai-phone/messages/calls", { params: cleanParams(params) });
  return response.data.data;
}

export async function fetchAiPhoneCallRecordDetail(callRecordId: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneCallRecordItem>>(
    `/api/admin/ai-phone/messages/calls/${callRecordId}`,
  );
  return response.data.data;
}

export async function syncAiPhoneCallRecordDetail(callRecordId: number) {
  const response = await apiClient.post<ApiResponse<{ detail: number }>>(
    `/api/admin/ai-phone/messages/calls/${callRecordId}/sync-detail`,
  );
  return response.data.data;
}

export async function fetchAiPhoneSmsRecords(params: {
  keyword?: string;
  departmentExternalId?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneSmsRecordItem>>
  >("/api/admin/ai-phone/messages/sms", { params: cleanParams(params) });
  return response.data.data;
}

export async function fetchAiPhoneWechatCallRecords(params: {
  keyword?: string;
  departmentExternalId?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneWechatCallRecordItem>>
  >("/api/admin/ai-phone/messages/wechat-calls", {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneVisitRecords(params: {
  keyword?: string;
  departmentExternalId?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneVisitRecordItem>>
  >("/api/admin/ai-phone/messages/visits", { params: cleanParams(params) });
  return response.data.data;
}

export async function fetchAiPhoneVisitRecordDetail(visitRecordId: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneVisitRecordItem>>(
    `/api/admin/ai-phone/messages/visits/${visitRecordId}`,
  );
  return response.data.data;
}

export async function fetchAiPhoneSyncJobs() {
  const response = await apiClient.get<
    ApiResponse<{ items: AiPhoneSyncJobItem[] }>
  >("/api/admin/ai-phone/messages/sync-jobs");
  return response.data.data.items;
}

export async function fetchAiPhoneSyncJobDetail(jobId: number) {
  const response = await apiClient.get<ApiResponse<AiPhoneSyncJobItem>>(
    `/api/admin/ai-phone/messages/sync-jobs/${jobId}`,
  );
  return response.data.data;
}

export async function fetchAiPhoneSyncJobRuns(
  jobId: number,
  params: { page?: number; pageSize?: number },
) {
  const response = await apiClient.get<
    ApiResponse<AiPhonePagedListResponse<AiPhoneSyncRunItem>>
  >(`/api/admin/ai-phone/messages/sync-jobs/${jobId}/runs`, {
    params: cleanParams(params),
  });
  return response.data.data;
}

export async function fetchAiPhoneSyncJobRunLogs(runId: number) {
  const response = await apiClient.get<
    ApiResponse<{ items: AiPhoneSyncRunLogItem[] }>
  >(`/api/admin/ai-phone/messages/sync-runs/${runId}/logs`);
  return response.data.data;
}

export async function createAiPhoneSyncJob(payload: Record<string, unknown>) {
  const response = await apiClient.post<ApiResponse<AiPhoneSyncJobItem>>(
    "/api/admin/ai-phone/messages/sync-jobs",
    payload,
  );
  return response.data.data;
}

export async function updateAiPhoneSyncJob(
  jobId: number,
  payload: Record<string, unknown>,
) {
  const response = await apiClient.put<ApiResponse<AiPhoneSyncJobItem>>(
    `/api/admin/ai-phone/messages/sync-jobs/${jobId}`,
    payload,
  );
  return response.data.data;
}

export async function runAiPhoneSyncJob(jobId: number) {
  const response = await apiClient.post<ApiResponse<AiPhoneSyncRunSummary>>(
    `/api/admin/ai-phone/messages/sync-jobs/${jobId}/run`,
  );
  return response.data.data;
}
