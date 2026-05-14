import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type LifecycleNode =
  | "MATERIAL_FILLING"
  | "MATERIAL_REVIEW"
  | "PRE_REGISTRATION"
  | "EXAM_TIME_CONFIRMING"
  | "MAKEUP_STUDENT"
  | "PASSED_STUDENT";

export type MaterialField = {
  id: number;
  fieldCode: string;
  fieldName: string;
  fieldType: string;
  valueSource: string;
  optionSource?: string;
  options: Array<Record<string, unknown>>;
  validationRules: Record<string, unknown>;
  placeholder?: string;
  helpText?: string;
  exampleFileUrl?: string;
  isSensitive: boolean;
  isFile: boolean;
  status: "ACTIVE" | "DISABLED";
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type MaterialFieldPayload = {
  fieldCode: string;
  fieldName: string;
  fieldType: string;
  valueSource: string;
  optionSource?: string;
  options?: Array<Record<string, unknown>>;
  validationRules?: Record<string, unknown>;
  placeholder?: string;
  helpText?: string;
  exampleFileUrl?: string;
  isSensitive: boolean;
  isFile: boolean;
  status: "ACTIVE" | "DISABLED";
  remark?: string;
};

export type TemplateFieldPayload = {
  fieldId: number;
  groupName?: string;
  sort: number;
  isRequired: boolean;
  allowStudentFill: boolean;
  allowAdminFill: boolean;
  needReview: boolean;
  includeInOfficialSubmit: boolean;
  customLabel?: string;
  customPlaceholder?: string;
  customHelpText?: string;
};

export type WorkMaterialTemplate = {
  id: number;
  workTypeId: number;
  workTypeName?: string;
  templateName: string;
  status: "ACTIVE" | "DISABLED";
  description?: string;
  fields: Array<
    TemplateFieldPayload & {
      id: number;
      fieldCode: string;
      fieldName: string;
      originalFieldName?: string;
      fieldType: string;
    }
  >;
  remark?: string;
};

export type WorkMaterialTemplatePayload = {
  workTypeId: number;
  templateName: string;
  status: "ACTIVE" | "DISABLED";
  description?: string;
  fields: TemplateFieldPayload[];
  remark?: string;
};

export type ExamRuleTimeNodePayload = {
  examMonthDay: string;
  nodeCode?: string;
  nodeName?: string;
  sort: number;
  required: boolean;
  remark?: string;
};

export type ExamRuleSubjectPayload = {
  subjectCode: string;
  subjectName: string;
  passScore?: number;
  sort: number;
  required: boolean;
  remark?: string;
};

export type ExamRule = {
  id: number;
  workTypeId: number;
  workTypeName?: string;
  ruleName: string;
  subjectMode: "SINGLE" | "MULTI";
  timeNodes: Array<ExamRuleTimeNodePayload & { id: number }>;
  subjects: Array<ExamRuleSubjectPayload & { id: number }>;
  freeMakeupCount: number;
  freeMakeupValidDays?: number;
  status: "ACTIVE" | "DISABLED";
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ExamRulePayload = {
  workTypeId: number;
  ruleName?: string;
  subjectMode: "SINGLE" | "MULTI";
  timeNodes: ExamRuleTimeNodePayload[];
  subjects: ExamRuleSubjectPayload[];
  freeMakeupCount: number;
  freeMakeupValidDays?: number;
  status: "ACTIVE" | "DISABLED";
  remark?: string;
};

export type ExamScoreStatus =
  | "WAIT_EXAM"
  | "SINGLE_PENDING_MAKEUP"
  | "ALL_PENDING_MAKEUP"
  | "SINGLE_FAILED"
  | "ALL_FAILED"
  | "PASSED";

export type ExamScoreSubjectSummary = {
  subjectType: string;
  subjectName: string;
  score?: number | null;
  passStatus: string;
  passStatusName: string;
  examTime?: string | null;
  examTimePeriod?: string | null;
  attemptNo: number;
};

export type ExamScoreRow = {
  id: number;
  studentId: number;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  orderId: number;
  orderNo: string;
  certificateId?: number;
  certificateName?: string;
  workTypeId?: number;
  workTypeName?: string;
  roundNo: number;
  paymentNo: number;
  examStatus: ExamScoreStatus;
  examStatusName: string;
  teacherId?: number;
  teacherName?: string;
  lastSyncedAt?: string;
  createdAt?: string;
  summary: {
    subjectCount: number;
    passedSubjectCount: number;
    latestAttemptNo: number;
    latestExamTime?: string | null;
    subjects: ExamScoreSubjectSummary[];
  };
};

export type ExamScoreDetail = {
  id: number;
  student: { id: number; name: string; phone?: string; idCardNo?: string };
  order: { id: number; orderNo: string; productName: string };
  certificate: {
    id?: number;
    certificateName?: string;
    workTypeId?: number;
    workTypeName?: string;
  };
  roundNo: number;
  paymentNo: number;
  examStatus: ExamScoreStatus;
  examStatusName: string;
  records: Array<{
    roundNo: number;
    attemptNo: number;
    paymentNo: number;
    makeupType: string;
    subjects: Array<ExamScoreSubjectSummary & {
      id: number;
      ruleSubjectId?: number;
      makeupType: string;
      legacyExamId?: number;
      legacyStudentId?: number;
      syncedAt?: string;
      rawSnapshot?: Record<string, unknown>;
    }>;
  }>;
  summary: ExamScoreRow["summary"];
  lastSyncedAt?: string;
};

export type MaterialSubmissionItemPayload = {
  fieldId: number;
  valueText?: string;
  valueJson?: unknown;
  fileItems?: Array<Record<string, unknown>>;
};

export type LifecycleOverview = {
  total: number;
  nodeCounts: Array<{ node: LifecycleNode; nodeName: string; count: number }>;
  cards: {
    materialPending: number;
    materialIncomplete: number;
    registrationPending: number;
    shortlistPending: number;
    unselectedExamTime: number;
    scorePending: number;
    makeupPending: number;
    warningCount: number;
    archivedPassed: number;
  };
};

export type LifecycleStudent = {
  id: number;
  studentId: number;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  orderId: number;
  orderNo: string;
  productName: string;
  certificateName?: string;
  workTypeId?: number;
  workTypeName?: string;
  currentNode: LifecycleNode;
  currentNodeName: string;
  nodeStatus: string;
  nodeStatusName: string;
  warningStatus: string;
  warningStatusName: string;
  materialStatus: string;
  materialStatusName: string;
  preRegistrationNo?: string;
  roundNo: number;
  stayDays: number;
  nextAction?: string;
  isMakeup?: boolean;
  isFreeMakeup: boolean;
  isDoubleFailedFreeRetake?: boolean;
  teacherId?: number;
  teacherName?: string;
  ownerId?: number;
  ownerName?: string;
  lastSyncedAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type PagedResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

export type LifecycleListResponse = PagedResponse<LifecycleStudent> & {
  overview: LifecycleOverview;
};

export async function fetchMaterialFields(params: {
  keyword?: string;
  fieldType?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<PagedResponse<MaterialField>>>(
    "/api/admin/education/student-material/fields",
    { params },
  );
  return response.data.data;
}

export async function createMaterialField(payload: MaterialFieldPayload) {
  const response = await apiClient.post<ApiResponse<MaterialField>>(
    "/api/admin/education/student-material/fields",
    payload,
  );
  return response.data.data;
}

export async function updateMaterialField(id: number, payload: MaterialFieldPayload) {
  const response = await apiClient.put<ApiResponse<MaterialField>>(
    `/api/admin/education/student-material/fields/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchWorkMaterialTemplates(params: {
  workTypeId?: number;
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<PagedResponse<WorkMaterialTemplate>>>(
    "/api/admin/education/work-material-templates",
    { params },
  );
  return response.data.data;
}

export async function createWorkMaterialTemplate(payload: WorkMaterialTemplatePayload) {
  const response = await apiClient.post<ApiResponse<WorkMaterialTemplate>>(
    "/api/admin/education/work-material-templates",
    payload,
  );
  return response.data.data;
}

export async function updateWorkMaterialTemplate(
  id: number,
  payload: WorkMaterialTemplatePayload,
) {
  const response = await apiClient.put<ApiResponse<WorkMaterialTemplate>>(
    `/api/admin/education/work-material-templates/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchExamRules(params: {
  workTypeId?: number;
  keyword?: string;
  status?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<PagedResponse<ExamRule>>>(
    "/api/admin/education/exam-rules",
    { params },
  );
  return response.data.data;
}

export async function createExamRule(payload: ExamRulePayload) {
  const response = await apiClient.post<ApiResponse<ExamRule>>(
    "/api/admin/education/exam-rules",
    payload,
  );
  return response.data.data;
}

export async function updateExamRule(id: number, payload: ExamRulePayload) {
  const response = await apiClient.put<ApiResponse<ExamRule>>(
    `/api/admin/education/exam-rules/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchExamScores(params: {
  keyword?: string;
  workTypeId?: number;
  certificateId?: number;
  roundNo?: number;
  examStatus?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<PagedResponse<ExamScoreRow> & {
    statusCounts: Record<ExamScoreStatus, number>;
  }>>("/api/admin/education/exam-scores", { params });
  return response.data.data;
}

export async function fetchExamScoreDetail(orderId: number) {
  const response = await apiClient.get<ApiResponse<ExamScoreDetail>>(
    `/api/admin/education/exam-scores/${orderId}`,
  );
  return response.data.data;
}

export async function createExamScoreSyncTask() {
  const response = await apiClient.post<ApiResponse<{ id: number; remark?: string }>>(
    "/api/admin/education/exam-scores/sync-tasks",
  );
  return response.data.data;
}

export async function fetchFireOperatorLifecycles(params: {
  keyword?: string;
  currentNode?: string;
  nodeStatus?: string;
  warningStatus?: string;
  materialStatus?: string;
  teacherId?: number;
  workTypeId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<LifecycleListResponse>>(
    "/api/admin/education/lifecycle/fire-operator/students",
    { params },
  );
  return response.data.data;
}

export async function advanceFireOperatorLifecycle(
  id: number,
  payload: { toNode: string; reason?: string },
) {
  const response = await apiClient.post<ApiResponse<{ id: number }>>(
    `/api/admin/education/lifecycle/fire-operator/students/${id}/advance`,
    payload,
  );
  return response.data.data;
}

export async function createFireOperatorSyncTask(id: number, taskType: string) {
  const response = await apiClient.post<ApiResponse<{ id: number; remark?: string }>>(
    `/api/admin/education/lifecycle/fire-operator/students/${id}/sync-tasks`,
    null,
    { params: { taskType } },
  );
  return response.data.data;
}

export async function saveFireOperatorMaterials(
  id: number,
  payload: { items: MaterialSubmissionItemPayload[] },
) {
  const response = await apiClient.post<ApiResponse<{
    lifecycleId: number;
    orderId: number;
    materialStatus: string;
    currentNode: LifecycleNode;
    items: Array<Record<string, unknown>>;
  }>>(`/api/admin/education/lifecycle/fire-operator/students/${id}/materials`, payload);
  return response.data.data;
}

export async function fetchFireOperatorMaterials(id: number) {
  const response = await apiClient.get<ApiResponse<{
    lifecycleId: number;
    orderId: number;
    materialStatus: string;
    currentNode: LifecycleNode;
    template: WorkMaterialTemplate | null;
    items: Array<{
      fieldId: number;
      valueText?: string | null;
      valueJson?: unknown;
      fileItems?: Array<Record<string, unknown>>;
      reviewStatus?: string;
      issueReason?: string;
    }>;
  }>>(`/api/admin/education/lifecycle/fire-operator/students/${id}/materials`);
  return response.data.data;
}
