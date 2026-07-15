import { apiClient } from "./client";
import type { OperationLogListResponse } from "./operationLogs";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type EducationClassStatus = "ACTIVE" | "DISABLED";
export type EducationClassGenerationMethod = "MANUAL" | "RULE" | "SYSTEM";
export type EducationClassAssignmentStatus = "SUCCESS" | "FAILED" | "IGNORED" | "PENDING_CONFIRM";

export type EducationClassItem = {
  id: number;
  className: string;
  classNo: string;
  generationMethod: EducationClassGenerationMethod;
  ruleId?: number;
  certificateId?: number;
  productId?: number;
  headTeacherId: number;
  headTeacherName: string;
  headTeacherWechatQrCodeUrl?: string;
  studentCount: number;
  capacity?: number;
  autoAssignEnabled?: boolean;
  sourceOrderId?: number;
  sourceBatchNo?: string;
  status: EducationClassStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationClassStudent = {
  id: number;
  classId: number;
  studentId: number;
  orderId?: number;
  orderHeadTeacherId?: number;
  orderHeadTeacherName?: string;
  productId?: number;
  productName?: string;
  certificateId?: number;
  certificateName?: string;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  joinedAt?: string;
  joinMethod: string;
  status: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationClassDetail = EducationClassItem & {
  students: EducationClassStudent[];
};

export type EducationClassPayload = {
  className: string;
  ruleId?: number;
  generationMethod: EducationClassGenerationMethod;
  headTeacherId: number;
  status: EducationClassStatus;
  remark?: string;
};

export type EligibleClassStudent = {
  orderId: number;
  orderNo: string;
  studentId: number;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  productId?: number;
  productName?: string;
  certificateId?: number;
  certificateName?: string;
  paymentStatus: string;
  orderEffectStatus: string;
  existingClassId?: number;
  inCurrentClass: boolean;
};

export type EducationClassRuleTeacher = {
  id?: number;
  teacherId: number;
  teacherName?: string;
  weight: number;
};

export type EducationClassRuleProduct = {
  id: number;
  productId: number;
  productName: string;
};

export type EducationClassRuleItem = {
  id: number;
  ruleName: string;
  certificateId: number;
  certificateName: string;
  products: EducationClassRuleProduct[];
  productIds: number[];
  productCount: number;
  teachers: EducationClassRuleTeacher[];
  defaultCapacity: number;
  status: EducationClassStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationClassRulePayload = {
  ruleName: string;
  certificateId: number;
  productIds: number[];
  teachers: { teacherId: number; weight: number }[];
  defaultCapacity: number;
  status: EducationClassStatus;
  remark?: string;
};

export type EducationClassAssignmentRecord = {
  id: number;
  orderId: number;
  orderNo?: string;
  studentId?: number;
  studentName?: string;
  phone?: string;
  idCardNo?: string;
  productId?: number;
  productName?: string;
  certificateId?: number;
  certificateName?: string;
  ruleId?: number;
  ruleName?: string;
  classId?: number;
  className?: string;
  headTeacherId?: number;
  headTeacherName?: string;
  status: EducationClassAssignmentStatus;
  failureReason?: string;
  retryCount: number;
  handledBy?: number;
  handledAt?: string;
  source: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationClassAssignmentBackfillResult = {
  items: {
    orderId: number;
    orderNo?: string;
    recordId?: number;
    status: string;
    failureReason?: string;
  }[];
  totalCount: number;
  successCount: number;
  failedCount: number;
  skippedCount: number;
};

export type EducationClassAssignmentStats = {
  pendingCount: number;
  pendingConfirmCount: number;
  autoAssignedCount: number;
  manualAssignedCount: number;
  todayHeadTeacherAssignedCount: number;
  totalCount: number;
};

export type EducationClassAssignmentBatchAssignResult = {
  items: {
    orderId: number;
    orderNo?: string;
    recordId?: number;
    classId?: number;
    className?: string;
    headTeacherId?: number;
    headTeacherName?: string;
    status: string;
    failureReason?: string;
  }[];
  totalCount: number;
  successCount: number;
  failedCount: number;
  skippedCount: number;
};

export type EducationClassAssignmentBatchConfirmResult = EducationClassAssignmentBatchAssignResult;

export type EducationClassStudentImportRowPayload = {
  rowNo: number;
  studentName?: string;
  idCardNo?: string;
  certificateName?: string;
};

export type EducationClassStudentImportPreviewRow = EducationClassStudentImportRowPayload & {
  status: "SUCCESS" | "FAILED";
  reason: string;
  orderId?: number;
  orderNo?: string;
  studentId?: number;
  productName?: string;
  matchedStudentName?: string;
  matchedIdCardNo?: string;
  matchedPhone?: string;
  matchedCertificateName?: string;
};

export type EducationClassStudentImportPreviewResult = {
  total: number;
  successCount: number;
  failedCount: number;
  items: EducationClassStudentImportPreviewRow[];
};

export type EducationClassStudentImportConfirmResult = {
  total: number;
  successCount: number;
  failedCount: number;
  detail: EducationClassDetail;
};

export type SystemUserOption = {
  id: number;
  realName?: string;
  username?: string;
  avatar?: string;
  phone?: string;
  email?: string;
  departmentId?: number;
  departmentName?: string;
  postId?: number;
  postName?: string;
  status: string;
};

export type ListResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

function cleanParams(params?: Record<string, unknown>) {
  return Object.fromEntries(
    Object.entries(params || {}).filter(([, value]) => value !== undefined && value !== "")
  );
}

export async function fetchEducationClasses(params?: {
  keyword?: string;
  headTeacherId?: number;
  status?: EducationClassStatus;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationClassItem>>>(
    "/api/admin/education/classes",
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchEducationClass(id: number) {
  const response = await apiClient.get<ApiResponse<EducationClassDetail>>(
    `/api/admin/education/classes/${id}`,
  );
  return response.data.data;
}

export async function createEducationClass(payload: EducationClassPayload) {
  const response = await apiClient.post<ApiResponse<EducationClassItem>>(
    "/api/admin/education/classes",
    payload,
  );
  return response.data.data;
}

export async function updateEducationClass(id: number, payload: EducationClassPayload) {
  const response = await apiClient.put<ApiResponse<EducationClassItem>>(
    `/api/admin/education/classes/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchClassEligibleStudents(classId: number, params?: {
  keyword?: string;
  productId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ListResponse<EligibleClassStudent>>>(
    `/api/admin/education/classes/${classId}/eligible-students`,
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function pullEducationClassStudents(classId: number, orderIds: number[]) {
  const response = await apiClient.post<ApiResponse<EducationClassDetail>>(
    `/api/admin/education/classes/${classId}/students`,
    { orderIds },
  );
  return response.data.data;
}

export async function downloadEducationClassStudentImportTemplate() {
  const response = await apiClient.get<Blob>(
    "/api/admin/education/classes/students/import-template",
    { responseType: "blob" },
  );
  return response.data;
}

export async function previewEducationClassStudentImport(
  classId: number,
  rows: EducationClassStudentImportRowPayload[],
) {
  const response = await apiClient.post<ApiResponse<EducationClassStudentImportPreviewResult>>(
    `/api/admin/education/classes/${classId}/students/import-preview`,
    { rows },
  );
  return response.data.data;
}

export async function confirmEducationClassStudentImport(classId: number, orderIds: number[]) {
  const response = await apiClient.post<ApiResponse<EducationClassStudentImportConfirmResult>>(
    `/api/admin/education/classes/${classId}/students/import-confirm`,
    { orderIds },
  );
  return response.data.data;
}

export async function exportEducationClassStudents(classId: number) {
  const response = await apiClient.get<Blob>(
    `/api/admin/education/classes/${classId}/students/export`,
    { responseType: "blob" },
  );
  return response.data;
}

export async function removeEducationClassStudent(classId: number, classStudentId: number) {
  const response = await apiClient.delete<ApiResponse<EducationClassDetail>>(
    `/api/admin/education/classes/${classId}/students/${classStudentId}`,
  );
  return response.data.data;
}

export async function transferEducationClassStudent(classId: number, classStudentId: number, targetClassId: number) {
  const response = await apiClient.post<ApiResponse<EducationClassDetail>>(
    `/api/admin/education/classes/${classId}/students/${classStudentId}/transfer`,
    { targetClassId },
  );
  return response.data.data;
}

export async function fetchEducationClassOperationLogs(classId: number, params?: { page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<OperationLogListResponse>>(
    `/api/admin/education/classes/${classId}/operation-logs`,
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchEducationClassRules(params?: {
  keyword?: string;
  certificateId?: number;
  status?: EducationClassStatus;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationClassRuleItem>>>(
    "/api/admin/education/class-rules",
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchEducationClassRule(id: number) {
  const response = await apiClient.get<ApiResponse<EducationClassRuleItem>>(
    `/api/admin/education/class-rules/${id}`,
  );
  return response.data.data;
}

export async function createEducationClassRule(payload: EducationClassRulePayload) {
  const response = await apiClient.post<ApiResponse<EducationClassRuleItem>>(
    "/api/admin/education/class-rules",
    payload,
  );
  return response.data.data;
}

export async function updateEducationClassRule(id: number, payload: EducationClassRulePayload) {
  const response = await apiClient.put<ApiResponse<EducationClassRuleItem>>(
    `/api/admin/education/class-rules/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEducationClassRule(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/education/class-rules/${id}`,
  );
  return response.data.data;
}

export async function fetchEducationHeadTeacherOptions(params?: { keyword?: string; page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<ListResponse<SystemUserOption>>>(
    "/api/admin/education/classes/head-teachers/options",
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchEducationClassAssignments(params?: {
  keyword?: string;
  productName?: string;
  productId?: number;
  ruleId?: number;
  headTeacherId?: number;
  assignedAtStart?: string;
  assignedAtEnd?: string;
  status?: EducationClassAssignmentStatus;
  assignmentScope?: "PENDING" | "PENDING_CONFIRM" | "ASSIGNED";
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationClassAssignmentRecord>>>(
    "/api/admin/education/class-assignments",
    { params: cleanParams(params) },
  );
  return response.data.data;
}

export async function fetchEducationClassAssignmentStats() {
  const response = await apiClient.get<ApiResponse<EducationClassAssignmentStats>>(
    "/api/admin/education/class-assignments/stats",
  );
  return response.data.data;
}

export async function retryEducationClassAssignment(recordId: number) {
  const response = await apiClient.post<ApiResponse<EducationClassAssignmentRecord>>(
    `/api/admin/education/class-assignments/${recordId}/retry`,
  );
  return response.data.data;
}

export async function batchRetryEducationClassAssignments(recordIds: number[]) {
  const response = await apiClient.post<ApiResponse<{ items: { recordId: number; status: string; failureReason?: string }[]; successCount: number }>>(
    "/api/admin/education/class-assignments/batch-retry",
    { recordIds },
  );
  return response.data.data;
}

export async function backfillEducationClassAssignments(limit = 100) {
  const response = await apiClient.post<ApiResponse<EducationClassAssignmentBackfillResult>>(
    "/api/admin/education/class-assignments/backfill",
    { limit },
  );
  return response.data.data;
}

export async function batchAssignEducationClassStudents(payload: {
  classId: number;
  recordIds: number[];
}) {
  const response = await apiClient.post<ApiResponse<EducationClassAssignmentBatchAssignResult>>(
    "/api/admin/education/class-assignments/batch-assign",
    payload,
  );
  return response.data.data;
}

export async function batchConfirmEducationClassStudents(payload: { recordIds: number[] }) {
  const response = await apiClient.post<ApiResponse<EducationClassAssignmentBatchConfirmResult>>(
    "/api/admin/education/class-assignments/batch-confirm",
    payload,
  );
  return response.data.data;
}
