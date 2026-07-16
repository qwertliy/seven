import { apiClient } from "./client";
import type { FileAsset } from "./storage";
import type { AppraisalFeeAdvancePaymentItem, AppraisalFeeCreateResponse, AppraisalFeePreviewResponse } from "./crm";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type LifecycleNode =
  | "MATERIAL_REGISTRATION"
  | "PRE_REGISTRATION"
  | "EXAM_TIME_CONFIRMING"
  | "MAKEUP_STUDENT"
  | "PASSED_STUDENT"
  | "SIMPLE_MATERIAL_REGISTRATION"
  | "SIMPLE_EXAM_TIME_CONFIRMING"
  | "SIMPLE_EXAM_FAILED"
  | "SIMPLE_EXAM_PASSED";

export type LifecycleFlowType = "FIRE_OPERATOR" | "SIMPLE_EXAM";

export type LifecycleWorkType = {
  id: number;
  code: string;
  name: string;
  sort: number;
  flowType: LifecycleFlowType;
  nodes: Array<{ node: LifecycleNode; nodeName: string; nextAction?: string }>;
};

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
      options: Array<Record<string, unknown>>;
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

export type ExamRuleSitePayload = {
  siteName: string;
  sort: number;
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
  sites: Array<ExamRuleSitePayload & { id: number }>;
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
  sites: ExamRuleSitePayload[];
  freeMakeupCount: number;
  freeMakeupValidDays?: number;
  status: "ACTIVE" | "DISABLED";
  remark?: string;
};

export type ExamScoreStatus =
  | "WAIT_EXAM"
  | "PARTIAL_FAILED"
  | "FAILED"
  | "PASSED";

export type ExamScoreSubjectSummary = {
  subjectType: string;
  subjectName: string;
  passScore?: number | null;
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
  examNextAction?: string | null;
  examNextActionName?: string | null;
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
  canUpdate?: boolean;
  student: { id: number; name: string; phone?: string; idCardNo?: string };
  order: {
    id: number;
    orderNo: string;
    productName: string;
    ownerId?: number;
    sourceOwnerId?: number;
    recruiterId?: number;
    teacherId?: number;
    createdBy?: number;
  };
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
  nextAction?: string;
  nextActionName?: string;
  batches: Array<{
    roundNo: number;
    paymentNo: number;
    preRegistrationNo?: string | null;
    records: ExamScoreDetailRecord[];
  }>;
  records: ExamScoreDetailRecord[];
  summary: ExamScoreRow["summary"];
  lastSyncedAt?: string;
};

export type ExamScoreDetailRecord = {
  arrangementId?: number;
  roundNo: number;
  attemptNo: number;
  paymentNo: number;
  makeupType: string;
  makeupTypeName?: string;
  isMakeup?: boolean;
  isFreeRetake?: boolean;
  preRegistrationNo?: string | null;
  isShortlisted?: boolean;
  shortlistedAt?: string | null;
  preselectedExamTime?: string | null;
  admissionExamTime?: string | null;
  examSite?: string | null;
  examAddress?: string | null;
  admissionTicketNo?: string | null;
  nextAction?: string;
  nextActionName?: string;
  subjects: Array<ExamScoreSubjectSummary & {
    id: number;
    ruleSubjectId?: number;
    passScore?: number | null;
    makeupType: string;
    legacyExamId?: number;
    legacyStudentId?: number;
    syncedAt?: string;
    rawSnapshot?: Record<string, unknown>;
  }>;
};

export type ExamScoreSubjectSavePayload = {
  id?: number;
  ruleSubjectId?: number;
  subjectType?: string;
  subjectName?: string;
  score?: number | null;
  passStatus: string;
  examTime?: string | null;
  examTimePeriod?: string | null;
  remark?: string;
};

export type ExamScoreAttemptSavePayload = {
  roundNo: number;
  paymentNo?: number;
  attemptNo: number;
  makeupType: string;
  subjects: ExamScoreSubjectSavePayload[];
};

export type ExamScoreAttemptDeletePayload = {
  roundNo: number;
  paymentNo?: number;
  attemptNo: number;
};

export type ExamScoreSavePayload = {
  batches: ExamScoreAttemptSavePayload[];
  deletedAttempts?: ExamScoreAttemptDeletePayload[];
};

export type MaterialSubmissionItemPayload = {
  fieldId: number;
  valueText?: string;
  valueJson?: unknown;
  fileItems?: Array<Record<string, unknown>>;
};

export type MaterialReviewStatus =
  | "PENDING_REVIEW"
  | "WAIT_SUPPLEMENT"
  | "APPROVED"
  | "REJECTED";

export type MaterialReviewListItem = {
  id: number;
  orderId: number;
  orderNo: string;
  studentId: number;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  productName?: string;
  certificateName?: string;
  workTypeId?: number;
  workTypeName?: string;
  batchName?: string | null;
  reviewStatus: MaterialReviewStatus;
  reviewStatusName: string;
  issueReason?: string | null;
  stayHours: number;
  warningStatus: "NORMAL" | "TIMEOUT";
  teacherId?: number;
  teacherName?: string;
  materialItems: Array<{
    id: number;
    fieldId: number;
    fieldCode: string;
    fieldName: string;
    reviewStatus: string;
    issueReason?: string | null;
    hasValue: boolean;
    fileCount: number;
    submittedAt?: string | null;
  }>;
  submittedAt?: string | null;
  updatedAt?: string | null;
};

export type MaterialReviewListResponse = {
  items: MaterialReviewListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: {
    total: number;
    pendingReview: number;
    waitSupplement: number;
    approved: number;
    rejected: number;
    timeout: number;
  };
};

export type MaterialReviewPayload = {
  items: Array<{
    fieldId: number;
    reviewStatus: "APPROVED" | "REJECTED" | "PENDING";
    issueReason?: string;
  }>;
  remark?: string;
};

export type LifecycleOverview = {
  total: number;
  flowType?: LifecycleFlowType;
  nodeCounts: Array<{ node: LifecycleNode; nodeName: string; count: number }>;
  cards: {
    materialUnfilled: number;
    materialReadyToSubmit: number;
    materialRejected: number;
    materialSubmitted: number;
    shortlistPending: number;
    unselectedExamTime: number;
    examTimeSelected: number;
    appraisalFeePending?: number;
    makeupPending: number;
    makeupSingle: number;
    makeupReapply: number;
    makeupFreeRetake: number;
    passedUnreceived: number;
    passedReceived: number;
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
  flowType?: LifecycleFlowType;
  currentNode: LifecycleNode;
  currentNodeName: string;
  nodeStatus: string;
  nodeStatusName: string;
  warningStatus: string;
  warningStatusName: string;
  materialStatus: string;
  materialStatusName: string;
  materialIssueReason?: string | null;
  examStatus?: ExamScoreStatus;
  examStatusName?: string;
  examNextAction?: string;
  examNextActionName?: string;
  certificateStatus?: "WAIT_CERTIFICATE" | "CERTIFICATE_RECEIVED";
  certificateStatusName?: string;
  certificateReceiverType?: "SELF" | "DELEGATE";
  certificateReceiverTypeName?: string;
  certificateReceivedAt?: string | null;
  certificateReceiveFile?: FileAsset[];
  certificateNumber?: string | null;
  examTimeStage?: "TO_SELECT" | "TO_CONFIRM";
  examTimeStageName?: string;
  preselectedExamTime?: string | null;
  admissionExamTime?: string | null;
  admissionTicketNo?: string | null;
  examSite?: string | null;
  examAddress?: string | null;
  paymentMethod?: string | null;
  makeupType?: string | null;
  makeupTypeName?: string | null;
  appraisalFeeCanApply?: boolean;
  appraisalFeeApplyReason?: string | null;
  appraisalFeeStatus?: string | null;
  appraisalFeeStatusName?: string | null;
  appraisalFeeAmount?: number | null;
  appraisalFeePayoutLimit?: number | null;
  appraisalFeePayoutCount?: number | null;
  appraisalFeeExamArrangementId?: number | null;
  examArrangementRemark?: string | null;
  timeMismatch?: boolean;
  preRegistrationNo?: string;
  canAdvanceLifecycle?: boolean;
  canUpdateMaterial?: boolean;
  canRegisterPreRegistration?: boolean;
  canUpdateExamTime?: boolean;
  canSyncStation?: boolean;
  canApplyAppraisalFee?: boolean;
  canCreateAppraisalFeeAdvancePayment?: boolean;
  canReceiveCertificate?: boolean;
  roundNo: number;
  stayDays: number;
  latestExamTime?: string | null;
  scoreSummary?: {
    subjectCount: number;
    passedSubjectCount: number;
    latestAttemptNo: number;
    latestExamTime?: string | null;
    subjects: ExamScoreSubjectSummary[];
  };
  nextAction?: string;
  isMakeup?: boolean;
  isFreeMakeup: boolean;
  isDoubleFailedFreeRetake?: boolean;
  teacherId?: number;
  teacherName?: string;
  ownerId?: number;
  ownerName?: string;
  lastSyncedAt?: string;
  latestSyncMessage?: string | null;
  createdAt?: string;
  updatedAt?: string;
};

export type FireOperatorSyncTask = {
  id: number;
  orderId?: number;
  studentId?: number;
  taskType: string;
  taskTypeName?: string;
  taskStatus: string;
  errorType?: string | null;
  errorMessage?: string | null;
  requestPayload?: Record<string, unknown>;
  remark?: string | null;
  responseSummary?: Record<string, unknown>;
  createdAt?: string | null;
  startedAt?: string | null;
  finishedAt?: string | null;
};

export type PagedResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

export type LifecycleListResponse = PagedResponse<LifecycleStudent>;

export async function fetchLifecycleWorkTypes() {
  const response = await apiClient.get<ApiResponse<LifecycleWorkType[]>>(
    "/api/admin/education/lifecycle/work-types",
  );
  return response.data.data;
}

export async function fetchMaterialReviews(params: {
  keyword?: string;
  workTypeId?: number;
  reviewStatus?: string;
  warningStatus?: string;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<MaterialReviewListResponse>>(
    "/api/admin/education/student-material-reviews",
    { params },
  );
  return response.data.data;
}

export async function fetchMaterialReviewDetail(orderId: number) {
  const response = await apiClient.get<ApiResponse<{
    lifecycleId: number;
    studentId: number;
    orderId: number;
    materialStatus: string;
    currentNode: string;
    template: WorkMaterialTemplate | null;
    items: Array<{
      id: number;
      fieldId: number;
      fieldCode: string;
      fieldName: string;
      valueText?: string | null;
      valueJson?: unknown;
      fileItems?: Array<Record<string, unknown>>;
      reviewStatus?: string;
      issueReason?: string | null;
      submittedAt?: string | null;
      reviewedAt?: string | null;
    }>;
  }>>(`/api/admin/education/student-material-reviews/${orderId}`);
  return response.data.data;
}

export async function reviewMaterialSubmissions(orderId: number, payload: MaterialReviewPayload) {
  const response = await apiClient.post<ApiResponse<unknown>>(
    `/api/admin/education/student-material-reviews/${orderId}/review`,
    payload,
  );
  return response.data.data;
}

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
  workLevelId?: number;
  workDirectionId?: number;
  certificateId?: number;
  roundNo?: number;
  examStatus?: ExamScoreStatus;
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

export async function saveExamScoreDetail(orderId: number, payload: ExamScoreSavePayload) {
  const response = await apiClient.put<ApiResponse<ExamScoreDetail>>(
    `/api/admin/education/exam-scores/${orderId}`,
    payload,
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
  examTimeStage?: string;
  appraisalFeeStatus?: string;
  examNextAction?: string;
  certificateStatus?: string;
  nodeStatus?: string;
  warningStatus?: string;
  materialStatus?: string;
  teacherId?: number;
  workTypeId?: number;
  sortField?: "stayDays" | "lastSyncedAt" | "preselectedExamTime" | "admissionExamTime";
  sortOrder?: "ascend" | "descend";
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<LifecycleListResponse>>(
    "/api/admin/education/lifecycle/fire-operator/students",
    { params },
  );
  return response.data.data;
}

export async function fetchLifecycles(params: {
  keyword?: string;
  currentNode?: string;
  examTimeStage?: string;
  appraisalFeeStatus?: string;
  examNextAction?: string;
  certificateStatus?: string;
  nodeStatus?: string;
  warningStatus?: string;
  materialStatus?: string;
  teacherId?: number;
  workTypeId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<LifecycleListResponse>>(
    "/api/admin/education/lifecycle/students",
    { params },
  );
  return response.data.data;
}

export async function saveFireOperatorCertificateReceive(
  id: number,
  payload: {
    receiverType: "SELF" | "DELEGATE";
    receivedAt: string;
    certificateNumber?: string;
    receiveFile?: FileAsset[];
  },
) {
  const response = await apiClient.put<ApiResponse<{
    id: number;
    orderId: number;
    studentId: number;
    certificateStatus: string;
    certificateStatusName: string;
    certificateReceiverType?: string;
    certificateReceiverTypeName?: string;
    certificateReceivedAt?: string | null;
    certificateNumber?: string | null;
    certificateReceiveFile?: FileAsset[];
  }>>(`/api/admin/education/lifecycle/fire-operator/students/${id}/certificate-receive`, payload);
  return response.data.data;
}

export type FireOperatorExamArrangementPayload = {
  preselectedExamTime?: string | null;
  admissionExamTime?: string | null;
  examSite?: string | null;
  examAddress?: string | null;
  paymentMethod?: string | null;
  admissionTicketNo?: string | null;
  remark?: string | null;
};

/** Update the latest fire-operator exam arrangement time information. */
export async function updateFireOperatorExamArrangement(
  id: number,
  payload: FireOperatorExamArrangementPayload,
) {
  const response = await apiClient.put<ApiResponse<{
    id: number;
    lifecycleId: number;
    orderId: number;
    roundNo: number;
    paymentNo: number;
    attemptNo: number;
    preRegistrationNo?: string | null;
    preselectedExamTime?: string | null;
    admissionExamTime?: string | null;
    examSite?: string | null;
    examAddress?: string | null;
    paymentMethod?: string | null;
    timeMismatch: boolean;
    admissionTicketNo?: string | null;
    remark?: string | null;
  }>>(`/api/admin/education/lifecycle/fire-operator/students/${id}/exam-arrangements`, payload);
  return response.data.data;
}

export type FireOperatorPreRegistrationPayload = {
  preRegistrationNo: string;
  roundNo?: number;
  paymentNo?: number;
  attemptNo?: number;
  remark?: string;
};

/** Register one fire-operator pre-registration number. */
export async function registerFireOperatorPreRegistration(
  id: number,
  payload: FireOperatorPreRegistrationPayload,
) {
  const response = await apiClient.post<ApiResponse<{
    id: number;
    orderId: number;
    studentId: number;
    roundNo: number;
    paymentNo: number;
    attemptNo: number;
    preRegistrationNo: string;
    isShortlisted: boolean;
    shortlistedAt?: string | null;
  }>>(`/api/admin/education/lifecycle/fire-operator/students/${id}/pre-registration`, payload);
  return response.data.data;
}

/** Update the latest lifecycle exam arrangement time information. */
export async function updateLifecycleExamArrangement(
  id: number,
  payload: FireOperatorExamArrangementPayload,
) {
  const response = await apiClient.put<ApiResponse<{
    id: number;
    lifecycleId: number;
    orderId: number;
    roundNo: number;
    paymentNo: number;
    attemptNo: number;
    preRegistrationNo?: string | null;
    preselectedExamTime?: string | null;
    admissionExamTime?: string | null;
    examSite?: string | null;
    examAddress?: string | null;
    paymentMethod?: string | null;
    timeMismatch: boolean;
    admissionTicketNo?: string | null;
    remark?: string | null;
  }>>(`/api/admin/education/lifecycle/students/${id}/exam-arrangements`, payload);
  return response.data.data;
}

export async function fetchFireOperatorLifecycleOverview(params?: { workTypeId?: number }) {
  const response = await apiClient.get<ApiResponse<LifecycleOverview>>(
    "/api/admin/education/lifecycle/fire-operator/overview",
    { params },
  );
  return response.data.data;
}

export async function fetchLifecycleOverview(params?: { workTypeId?: number }) {
  const response = await apiClient.get<ApiResponse<LifecycleOverview>>(
    "/api/admin/education/lifecycle/overview",
    { params },
  );
  return response.data.data;
}

export async function advanceLifecycle(
  id: number,
  payload: { toNode: LifecycleNode; reason?: string },
) {
  const response = await apiClient.post<ApiResponse<{
    id: number;
    currentNode: LifecycleNode;
    currentNodeName: string;
    arrangementId?: number;
  }>>(`/api/admin/education/lifecycle/students/${id}/advance`, payload);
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
  const response = await apiClient.post<ApiResponse<{
    id: number;
    taskType: string;
    taskTypeName?: string;
    taskStatus: string;
    remark?: string;
    errorMessage?: string;
    responseSummary?: Record<string, unknown>;
  }>>(
    `/api/admin/education/lifecycle/fire-operator/students/${id}/sync-tasks`,
    null,
    {
      params: { taskType },
      timeout: 120000,
    },
  );
  return response.data.data;
}

export async function fetchFireOperatorSyncTasks(id: number, params?: { page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<PagedResponse<FireOperatorSyncTask>>>(
    `/api/admin/education/lifecycle/fire-operator/students/${id}/sync-tasks`,
    { params },
  );
  return response.data.data;
}

export type FireOperatorExamTimeImportResultRow = {
  rowNo: number;
  idCardNo?: string;
  workDirection?: string;
  workLevel?: string;
  status: "SUCCESS" | "FAILED";
  reason: string;
  orderId?: number;
};

export type FireOperatorExamTimeImportResult = {
  matchedCount: number;
  unmatchedCount: number;
  matchedOrderIds: number[];
  unmatchedRows: Array<Record<string, unknown>>;
  resultRows: FireOperatorExamTimeImportResultRow[];
};

export type LifecycleScoreImportSubjectPayload = {
  subjectCode: string;
  subjectName: string;
  score?: number | null;
};

export type LifecycleScoreImportRowPayload = {
  rowNo: number;
  studentName?: string;
  idCardNo?: string;
  examTime?: string;
  subjects: LifecycleScoreImportSubjectPayload[];
};

export type LifecycleScoreImportResultRow = {
  rowNo: number;
  studentName?: string;
  idCardNo?: string;
  examTime?: string;
  status: "SUCCESS" | "FAILED";
  reason: string;
  orderId?: number;
  orderNo?: string;
  subjects: Array<LifecycleScoreImportSubjectPayload & {
    passStatus?: string;
    passStatusName?: string;
  }>;
};

export type LifecycleScoreImportResult = {
  total: number;
  successCount: number;
  failedCount: number;
  successOrderIds: number[];
  items: LifecycleScoreImportResultRow[];
};

export type LifecycleScoreImportTemplate = {
  workTypeId: number;
  workTypeName: string;
  subjectMode: "SINGLE" | "MULTI";
  subjects: Array<{
    subjectCode: string;
    subjectName: string;
    passScore?: number | null;
    sort: number;
  }>;
  columns: string[];
};

export async function importFireOperatorExamTimeShortlist(items: Array<Record<string, unknown>>) {
  const response = await apiClient.post<ApiResponse<FireOperatorExamTimeImportResult>>(
    "/api/admin/education/lifecycle/fire-operator/exam-time/import",
    { items },
    { timeout: 120000 },
  );
  return response.data.data;
}

export async function fetchLifecycleScoreImportTemplate(workTypeId: number) {
  const response = await apiClient.get<ApiResponse<LifecycleScoreImportTemplate>>(
    "/api/admin/education/lifecycle/exam-scores/import-template",
    { params: { workTypeId } },
  );
  return response.data.data;
}

export async function importLifecycleExamScores(payload: {
  workTypeId: number;
  rows: LifecycleScoreImportRowPayload[];
}) {
  const response = await apiClient.post<ApiResponse<LifecycleScoreImportResult>>(
    "/api/admin/education/lifecycle/exam-scores/import",
    payload,
    { timeout: 120000 },
  );
  return response.data.data;
}

export async function previewFireOperatorAppraisalFeeApplication(payload: { orderIds: number[]; appraisalOrgName?: string }) {
  const response = await apiClient.post<ApiResponse<AppraisalFeePreviewResponse>>(
    "/api/admin/education/lifecycle/fire-operator/appraisal-fee-applications/preview",
    payload,
  );
  return response.data.data;
}

export async function createFireOperatorAppraisalFeeApplication(payload: { orderIds: number[]; appraisalOrgName?: string; applyReason?: string }) {
  const response = await apiClient.post<ApiResponse<AppraisalFeeCreateResponse>>(
    "/api/admin/education/lifecycle/fire-operator/appraisal-fee-applications",
    payload,
  );
  return response.data.data;
}

export async function createFireOperatorAppraisalFeeAdvancePayment(
  id: number,
  payload?: { amount?: number; remark?: string },
) {
  const response = await apiClient.post<ApiResponse<{
    advancePaymentId: number;
    advanceNo: string;
    sourceOrderId: number;
    sourceOrderNo: string;
    amount: number;
    reused: boolean;
  } & AppraisalFeeAdvancePaymentItem>>(
    `/api/admin/education/lifecycle/fire-operator/students/${id}/appraisal-fee-advance-payments`,
    payload ?? {},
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

export async function saveLifecycleMaterials(
  id: number,
  payload: { items: MaterialSubmissionItemPayload[] },
) {
  const response = await apiClient.post<ApiResponse<{
    lifecycleId: number;
    orderId: number;
    studentId: number;
    materialStatus: string;
    currentNode: LifecycleNode;
  }>>(`/api/admin/education/lifecycle/students/${id}/materials`, payload);
  return response.data.data;
}

export async function fetchLifecycleMaterials(id: number) {
  const response = await apiClient.get<ApiResponse<{
    lifecycleId: number;
    orderId: number;
    studentId: number;
    materialStatus: string;
    currentNode: LifecycleNode;
    template?: WorkMaterialTemplate | null;
    items: Array<{
      id: number;
      fieldId: number;
      fieldCode?: string;
      fieldName?: string;
      valueText?: string | null;
      valueJson?: unknown;
      fileItems?: Array<Record<string, unknown>>;
    }>;
  }>>(`/api/admin/education/lifecycle/students/${id}/materials`);
  return response.data.data;
}
