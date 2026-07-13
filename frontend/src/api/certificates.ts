import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type StatusValue = "ACTIVE" | "DISABLED";

export type WorkTypeItem = {
  id: number;
  legacyId?: number;
  code: string;
  name: string;
  workTypeCategory?: string;
  sort: number;
  status: StatusValue;
  remark?: string;
  updatedAt?: string;
};

export type WorkTypeCourseNameItem = {
  id: number;
  workTypeId: number;
  workTypeName?: string;
  courseName: string;
  sort: number;
  status: StatusValue;
  remark?: string;
  updatedAt?: string;
};

export type WorkLevelItem = {
  id: number;
  legacyId?: number;
  workTypeId: number;
  workTypeName?: string;
  code: string;
  name: string;
  sort: number;
  status: StatusValue;
  remark?: string;
  updatedAt?: string;
};

export type WorkDirectionItem = {
  id: number;
  legacyId?: number;
  workTypeId: number;
  workTypeName?: string;
  workLevelId?: number;
  workLevelName?: string;
  code: string;
  name: string;
  sort: number;
  status: StatusValue;
  remark?: string;
  updatedAt?: string;
};

export type WorkDimensionTreeNode = WorkTypeItem & {
  levels: WorkLevelItem[];
  directions: WorkDirectionItem[];
};

export type CertificateItem = {
  id: number;
  certificateName: string;
  certificateShortName?: string;
  certificateCode: string;
  certificateCategory?: string;
  workTypeId: number;
  workTypeName?: string;
  workLevelId?: number;
  workLevelName?: string;
  workDirectionId?: number;
  workDirectionName?: string;
  issuer?: string;
  validityPeriod?: number;
  renewalRequired: boolean;
  renewalPeriod?: number;
  status: StatusValue;
  description?: string;
  remark?: string;
  updatedAt?: string;
};

export type CertificateListResponse = {
  items: CertificateItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type CertificateOptionItem = {
  id: number;
  certificateName: string;
  certificateShortName?: string;
  certificateCode: string;
  workTypeId: number;
  workLevelId?: number;
  workDirectionId?: number;
  label: string;
};

export type WorkTypeFormPayload = {
  name: string;
  workTypeCategory?: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

export type WorkTypeCourseNameFormPayload = {
  workTypeId: number;
  courseName: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

export type WorkLevelFormPayload = {
  workTypeId: number;
  name: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

export type WorkDirectionFormPayload = {
  workTypeId: number;
  workLevelId?: number;
  name: string;
  sort: number;
  status: StatusValue;
  remark?: string;
};

export type CertificateFormPayload = {
  certificateName: string;
  certificateShortName?: string;
  certificateCategory?: string;
  workTypeId: number;
  workLevelId?: number;
  workDirectionId?: number;
  issuer?: string;
  validityPeriod?: number;
  renewalRequired: boolean;
  renewalPeriod?: number;
  status: StatusValue;
  description?: string;
  remark?: string;
};

export type CertificateQuery = {
  keyword?: string;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  status?: StatusValue;
  page?: number;
  pageSize?: number;
};

export async function fetchWorkTypes(params?: {
  keyword?: string;
  status?: StatusValue;
}) {
  const response = await apiClient.get<ApiResponse<WorkTypeItem[]>>(
    "/api/admin/work-types",
    { params },
  );
  return response.data.data;
}

export async function fetchWorkTypeCourseNames(params?: {
  workTypeId?: number;
  keyword?: string;
  status?: StatusValue;
}) {
  const response = await apiClient.get<ApiResponse<WorkTypeCourseNameItem[]>>(
    "/api/admin/work-type-course-names",
    { params },
  );
  return response.data.data;
}

export async function createWorkTypeCourseName(payload: WorkTypeCourseNameFormPayload) {
  const response = await apiClient.post<ApiResponse<WorkTypeCourseNameItem>>(
    "/api/admin/work-type-course-names",
    payload,
  );
  return response.data.data;
}

export async function updateWorkTypeCourseName(id: number, payload: WorkTypeCourseNameFormPayload) {
  const response = await apiClient.put<ApiResponse<WorkTypeCourseNameItem>>(
    `/api/admin/work-type-course-names/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateWorkTypeCourseNameStatus(id: number, status: StatusValue) {
  const response = await apiClient.put<ApiResponse<WorkTypeCourseNameItem>>(
    `/api/admin/work-type-course-names/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function deleteWorkTypeCourseName(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/work-type-course-names/${id}`,
  );
  return response.data.data;
}

export async function createWorkType(payload: WorkTypeFormPayload) {
  const response = await apiClient.post<ApiResponse<WorkTypeItem>>(
    "/api/admin/work-types",
    payload,
  );
  return response.data.data;
}

export async function updateWorkType(id: number, payload: WorkTypeFormPayload) {
  const response = await apiClient.put<ApiResponse<WorkTypeItem>>(
    `/api/admin/work-types/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateWorkTypeStatus(id: number, status: StatusValue) {
  const response = await apiClient.put<ApiResponse<WorkTypeItem>>(
    `/api/admin/work-types/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchWorkLevels(params?: {
  workTypeId?: number;
  keyword?: string;
  status?: StatusValue;
}) {
  const response = await apiClient.get<ApiResponse<WorkLevelItem[]>>(
    "/api/admin/work-levels",
    { params },
  );
  return response.data.data;
}

export async function createWorkLevel(payload: WorkLevelFormPayload) {
  const response = await apiClient.post<ApiResponse<WorkLevelItem>>(
    "/api/admin/work-levels",
    payload,
  );
  return response.data.data;
}

export async function updateWorkLevel(
  id: number,
  payload: WorkLevelFormPayload,
) {
  const response = await apiClient.put<ApiResponse<WorkLevelItem>>(
    `/api/admin/work-levels/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateWorkLevelStatus(id: number, status: StatusValue) {
  const response = await apiClient.put<ApiResponse<WorkLevelItem>>(
    `/api/admin/work-levels/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchWorkDirections(params?: {
  workTypeId?: number;
  workLevelId?: number;
  keyword?: string;
  status?: StatusValue;
}) {
  const response = await apiClient.get<ApiResponse<WorkDirectionItem[]>>(
    "/api/admin/work-directions",
    { params },
  );
  return response.data.data;
}

export async function createWorkDirection(payload: WorkDirectionFormPayload) {
  const response = await apiClient.post<ApiResponse<WorkDirectionItem>>(
    "/api/admin/work-directions",
    payload,
  );
  return response.data.data;
}

export async function updateWorkDirection(
  id: number,
  payload: WorkDirectionFormPayload,
) {
  const response = await apiClient.put<ApiResponse<WorkDirectionItem>>(
    `/api/admin/work-directions/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateWorkDirectionStatus(
  id: number,
  status: StatusValue,
) {
  const response = await apiClient.put<ApiResponse<WorkDirectionItem>>(
    `/api/admin/work-directions/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchWorkDimensionTree() {
  const response = await apiClient.get<ApiResponse<WorkDimensionTreeNode[]>>(
    "/api/admin/work-dimension-tree",
  );
  return response.data.data;
}

export async function fetchCertificates(params?: CertificateQuery) {
  const response = await apiClient.get<ApiResponse<CertificateListResponse>>(
    "/api/admin/certificates",
    { params },
  );
  return response.data.data;
}

export async function fetchCertificateDetail(id: number) {
  const response = await apiClient.get<ApiResponse<CertificateItem>>(
    `/api/admin/certificates/${id}`,
  );
  return response.data.data;
}

export async function createCertificate(payload: CertificateFormPayload) {
  const response = await apiClient.post<ApiResponse<CertificateItem>>(
    "/api/admin/certificates",
    payload,
  );
  return response.data.data;
}

export async function updateCertificate(
  id: number,
  payload: CertificateFormPayload,
) {
  const response = await apiClient.put<ApiResponse<CertificateItem>>(
    `/api/admin/certificates/${id}`,
    payload,
  );
  return response.data.data;
}

export async function updateCertificateStatus(
  id: number,
  status: StatusValue,
) {
  const response = await apiClient.put<ApiResponse<CertificateItem>>(
    `/api/admin/certificates/${id}/status`,
    { status },
  );
  return response.data.data;
}

export async function fetchCertificateOptions() {
  const response = await apiClient.get<ApiResponse<CertificateOptionItem[]>>(
    "/api/admin/certificate-options",
  );
  return response.data.data;
}
