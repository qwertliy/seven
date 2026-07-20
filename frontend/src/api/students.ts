import { apiClient } from "./client";
import type { FileAsset } from "./storage";
import type { COrderItem } from "./crm";
import type { MaterialSubmissionItemPayload, WorkMaterialTemplate } from "./educationLifecycle";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type StudentStatus = "ACTIVE" | "PENDING" | "COMPLETED" | "REFUNDED";

export type StudentFileAsset = {
  name?: string;
  key: string;
  url?: string;
  size?: number;
  type?: string;
  hash?: string;
  provider?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  uploadedAt?: string;
};

export type StudentListItem = {
  id: number;
  studentNo: string;
  studentName: string;
  phone: string;
  idCardNo: string;
  gender: string;
  age?: number;
  wechat?: string;
  region?: string;
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardFrontFile?: StudentFileAsset | null;
  idCardBackFile?: StudentFileAsset | null;
  idCardOcrStatus?: string;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: StudentFileAsset | null;
  educationCertificateOcrStatus?: string;
  isEmployed?: boolean;
  studentStatus: StudentStatus;
  orderCount: number;
  orderPreviews: StudentOrderPreview[];
  ownerId?: number;
  ownerName?: string;
  sourceOwnerId?: number;
  sourceOwnerName?: string;
  recruiterId?: number;
  recruiterName?: string;
  academicTeacherId?: number;
  academicTeacherName?: string;
  latestOrderId?: number;
  latestOrderNo?: string;
  latestProductId?: number;
  latestProductName?: string;
  latestCertificateId?: number;
  latestCertificateName?: string;
  latestPaymentStatus?: string;
  latestOrderStatus?: string;
  latestOrderEffectStatus?: string;
  latestOrderEffectReason?: string;
  latestEnrollmentStatus?: string;
  latestExamStatus?: string;
  latestExamNextAction?: string;
  latestRefundStatus?: string;
  latestAmount: number;
  latestPaidAmount: number;
  firstEnrolledAt?: string;
  lastEnrolledAt?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type StudentLearningStats = {
  learningDays: number;
  lessonHours: number;
  learningDurationHours: number;
  averageScore: number;
  studiedLessons?: number;
  completedLessons?: number;
  reviewCount?: number;
  progressPercent?: number;
};

export type StudentLearningCourse = {
  courseId: number;
  courseName: string;
  certificateId?: number;
  certificateName?: string;
  courseType?: string;
  totalLessons: number;
  studiedLessons: number;
  completedLessons: number;
  studyTimeSeconds: number;
  progressPercent: number;
  reviewCount?: number;
  lastStudiedAt?: string;
};

export type StudentLearningRecord = {
  id: number;
  certificateId?: number;
  certificateName?: string;
  courseId: number;
  courseName: string;
  chapterId: number;
  chapterName: string;
  lessonId: number;
  lessonTitle: string;
  lessonDurationSeconds?: number;
  progressSeconds: number;
  maxProgressSeconds: number;
  studyTimeSeconds: number;
  studyNum: number;
  addStudyNum: number;
  watchCount: number;
  allowNum?: number;
  isCompleteWatch: boolean;
  rawIsCompleteWatch?: boolean;
  lastStudiedAt?: string;
};

export type StudentLearningCertificate = {
  certificateId?: number;
  certificateName?: string;
  learningCourses: StudentLearningCourse[];
  learningRecords: StudentLearningRecord[];
  learningStats: StudentLearningStats;
};

export type StudentCertificateSummary = {
  certificateId: number;
  certificateName?: string;
  certificateNumber?: string;
  latestExamStatus?: string;
  latestExamNextAction?: string;
  latestCertificateStatus?: string;
  latestOrderId?: number;
  orderCount: number;
};

export type StudentDetail = StudentListItem & {
  educationLevel?: string;
  isEmployed?: boolean;
  companyName?: string;
  companyPost?: string;
  contactAddress?: string;
  idCardOcrRaw?: Record<string, unknown> | null;
  idCardOcrAt?: string;
  educationCertificateOcrRaw?: Record<string, unknown> | null;
  educationCertificateOcrAt?: string;
  recruiterId?: number;
  recruiterName?: string;
  sourceType?: string;
  sourceDetail?: string;
  orders: StudentOrderPreview[];
  certificates: StudentCertificateSummary[];
  learningCourses: StudentLearningCourse[];
  learningRecords: StudentLearningRecord[];
  learningCertificates: StudentLearningCertificate[];
  learningStats: StudentLearningStats;
};

export type StudentBasicProfile = {
  id: number;
  studentNo: string;
  studentName: string;
  phone: string;
  idCardNo?: string | null;
  gender?: string;
  age?: number | null;
  nation?: string | null;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string | null;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  idCardOcrStatus?: string | null;
  idCardOcrAt?: string | null;
  idCardOcrRaw?: Record<string, unknown> | null;
  schoolName?: string | null;
  graduationDate?: string | null;
  educationCertificateFile?: FileAsset | null;
  educationCertificateOcrStatus?: string | null;
  educationCertificateOcrAt?: string | null;
  educationCertificateOcrRaw?: Record<string, unknown> | null;
  wechat?: string | null;
  educationLevel?: string | null;
  region?: string | null;
  isEmployed?: boolean | null;
  companyName?: string | null;
  companyPost?: string | null;
  contactAddress?: string | null;
};

export type StudentBasicProfilePayload = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
};

export type StudentIdCardOcrResult = {
  status: string;
  message: string;
  recognized?: Record<string, unknown>;
  profile: StudentBasicProfile;
};

export type StudentEducationCertificateOcrResult = {
  status: string;
  message: string;
  recognized?: Record<string, unknown>;
  profile: StudentBasicProfile;
};

export type StudentOrderPreview = {
  id: number;
  orderNo: string;
  productId?: number;
  productName?: string;
  productType?: string;
  certificateId?: number;
  certificateName?: string;
  amount: number;
  paidAmount: number;
  paymentStatus?: string;
  status?: string;
  orderEffectStatus?: string;
  orderEffectReason?: string;
  enrollmentStatus?: string;
  examStatus?: string;
  examNextAction?: string;
  refundStatus?: string;
  teacherId?: number;
  teacherName?: string;
  createdAt?: string;
};

export type StudentListStats = {
  total: number;
  activeCount: number;
  pendingCount: number;
  completedCount: number;
  refundedCount: number;
};

export type StudentOrderListItem = COrderItem & {
  studentId?: number;
  studentName?: string;
  phone?: string;
  idCardNo?: string;
  gender?: string;
  productId?: number;
  productName?: string;
  certificateId?: number;
  certificateName?: string;
  amount: number;
  paidAmount: number;
  paymentStatus?: string;
  status?: string;
  dealPayMethod?: string;
  orderEffectStatus?: string;
  orderEffectReason?: string;
  enrollmentStatus?: string;
  examStatus?: string;
  examNextAction?: string;
  refundStatus?: string;
  ownerId?: number;
  ownerName?: string;
  classId?: number;
  className?: string;
  teacherId?: number;
  teacherName?: string;
  sourceType?: string;
  sourceId?: number;
  supplierId?: number;
  supplierProductPriceId?: number;
  supplierNameSnapshot?: string;
  supplierProductNameSnapshot?: string;
  supplierPriceSnapshot?: number;
  supplierPriceUnitSnapshot?: string;
  supplierBoundAt?: string;
  supplierBoundBy?: number;
  supplierExpenseId?: number;
  supplierExpenseNo?: string;
  supplierExpensePaymentStatus?: string;
  supplierExpenseApplicationId?: number;
  supplierExpenseApplicationNo?: string;
  supplierExpenseApprovalStatus?: string;
  supplierExpenseApprovalInstanceId?: number;
  supplierExpenseLocked?: boolean;
  createdAt?: string;
  paidAt?: string;
  effectiveAt?: string;
};

export type StudentOrderListStats = {
  total: number;
  paidCount: number;
  freeServiceCount: number;
  totalAmount: number;
  paidAmount: number;
};

export type StudentListResponse = {
  items: StudentListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: StudentListStats;
};

export type StudentOrderListResponse = {
  items: StudentOrderListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: StudentOrderListStats;
};

export type StudentOrderSupplierPriceOption = {
  id: number;
  supplierId: number;
  supplierName: string;
  productId: number;
  productNameSnapshot?: string;
  supplyPrice: number;
  priceUnit?: string;
};

export type StudentOrderSupplierAssignableItem = StudentOrderListItem;

export type StudentOrderSupplierAssignableGroup = {
  productId: number;
  productName?: string;
  orderCount: number;
  priceOptions: StudentOrderSupplierPriceOption[];
};

export type StudentOrderSupplierAssignableResponse = {
  items: StudentOrderSupplierAssignableItem[];
  groups: StudentOrderSupplierAssignableGroup[];
  page: number;
  pageSize: number;
  total: number;
};

export type StudentOrderSupplierAssignPayload = {
  assignments: Array<{
    productId: number;
    supplierProductPriceId: number;
    orderIds: number[];
  }>;
  remark?: string;
};

export type StudentOrderSupplierAssignResult = {
  assignedCount: number;
  items: Array<{
    orderId: number;
    orderNo: string;
    supplierId?: number;
    supplierName?: string;
    supplierProductPriceId?: number;
    supplierPrice?: number;
  }>;
  skippedItems: Array<{
    orderId: number;
    orderNo?: string;
    reason: string;
  }>;
};

export type StudentQuery = {
  keyword?: string;
  studentStatus?: StudentStatus;
  teacherId?: number;
  productId?: number;
  certificateId?: number;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  enrolledStart?: string;
  enrolledEnd?: string;
  page?: number;
  pageSize?: number;
};

export type StudentOrderQuery = {
  keyword?: string;
  teacherId?: number;
  productId?: number;
  certificateId?: number;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  effectiveStart?: string;
  effectiveEnd?: string;
  page?: number;
  pageSize?: number;
};

export type StudentUpdatePayload = {
  studentName: string;
  phone: string;
  idCardNo: string;
  gender: string;
  age?: number;
  wechat?: string;
  educationLevel?: string;
  region?: string;
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardFrontFile?: StudentFileAsset | null;
  idCardBackFile?: StudentFileAsset | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: StudentFileAsset | null;
  isEmployed?: boolean;
  companyName?: string;
  companyPost?: string;
  contactAddress?: string;
  studentStatus: StudentStatus;
  remark?: string;
};

export type StudentChangeApplicationType = "BASIC_INFO_CHANGE" | "STUDENT_REPLACEMENT";

export type StudentChangeApprovalStatus =
  | "PENDING_APPROVAL"
  | "APPROVING"
  | "APPROVED"
  | "APPROVAL_REJECTED"
  | "CANCELED"
  | "TERMINATED"
  | "APPLIED"
  | "APPLY_CONFLICT";

export type StudentChangeDiffItem = {
  field: string;
  fieldName: string;
  oldValue: string;
  newValue: string;
};

export type StudentChangeApplicationPayload = StudentUpdatePayload & {
  changeReason: string;
};

export type StudentChangeApplicationItem = {
  id: number;
  applicationNo: string;
  studentId: number;
  studentNo?: string;
  studentName?: string;
  phone?: string;
  idCardNo?: string;
  applicationType: StudentChangeApplicationType;
  applicationTypeLabel?: string;
  approvalStatus: StudentChangeApprovalStatus;
  approvalInstanceId?: number;
  beforeSnapshot?: Record<string, unknown>;
  afterSnapshot?: Record<string, unknown>;
  diffItems: StudentChangeDiffItem[];
  changeReason?: string;
  conflictReason?: string;
  applicantName?: string;
  appliedAt?: string;
  approvedAt?: string;
  rejectedAt?: string;
  canceledAt?: string;
  createdBy?: number;
  createdAt?: string;
  updatedAt?: string;
};

export type StudentChangeApplicationListResponse = {
  items: StudentChangeApplicationItem[];
  page: number;
  pageSize: number;
  total: number;
};

export async function fetchStudents(params: StudentQuery) {
  const response = await apiClient.get<ApiResponse<StudentListResponse>>(
    "/api/admin/students",
    { params },
  );
  return response.data.data;
}

export async function fetchStudentOrders(params: StudentOrderQuery) {
  const response = await apiClient.get<ApiResponse<StudentOrderListResponse>>(
    "/api/admin/student-orders",
    { params },
  );
  return response.data.data;
}

export async function fetchStudentOrderSupplierAssignable(params?: {
  keyword?: string;
  productId?: number;
  page?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<StudentOrderSupplierAssignableResponse>>(
    "/api/admin/student-orders/supplier-assignable",
    { params },
  );
  return response.data.data;
}

export async function assignStudentOrderSuppliers(payload: StudentOrderSupplierAssignPayload) {
  const response = await apiClient.post<ApiResponse<StudentOrderSupplierAssignResult>>(
    "/api/admin/student-orders/supplier-assign",
    payload,
  );
  return response.data.data;
}

export async function fetchStudentDetail(id: number) {
  const response = await apiClient.get<ApiResponse<StudentDetail>>(
    `/api/admin/students/${id}`,
  );
  return response.data.data;
}

export async function createStudent(payload: StudentUpdatePayload) {
  const response = await apiClient.post<ApiResponse<StudentDetail>>(
    "/api/admin/students",
    payload,
  );
  return response.data.data;
}

export async function updateStudent(id: number, payload: StudentUpdatePayload) {
  const response = await apiClient.put<ApiResponse<StudentDetail>>(
    `/api/admin/students/${id}`,
    payload,
  );
  return response.data.data;
}

export async function fetchStudentBasicProfile(id: number) {
  const response = await apiClient.get<ApiResponse<StudentBasicProfile>>(`/api/admin/students/${id}/basic-profile`);
  return response.data.data;
}

export async function saveStudentBasicProfile(id: number, payload: StudentBasicProfilePayload) {
  const response = await apiClient.put<ApiResponse<StudentBasicProfile>>(`/api/admin/students/${id}/basic-profile`, payload);
  return response.data.data;
}

export async function runStudentIdCardOcr(
  id: number,
  payload: { frontFile?: FileAsset | null; backFile?: FileAsset | null },
) {
  const response = await apiClient.post<ApiResponse<StudentIdCardOcrResult>>(`/api/admin/students/${id}/id-card-ocr`, payload);
  return response.data.data;
}

export async function runStudentEducationCertificateOcr(
  id: number,
  payload: { file?: FileAsset | null },
) {
  const response = await apiClient.post<ApiResponse<StudentEducationCertificateOcrResult>>(`/api/admin/students/${id}/education-certificate-ocr`, payload);
  return response.data.data;
}

export async function submitStudentChangeApplication(
  id: number,
  payload: StudentChangeApplicationPayload,
) {
  const response = await apiClient.post<ApiResponse<StudentChangeApplicationItem>>(
    `/api/admin/students/${id}/change-applications`,
    payload,
  );
  return response.data.data;
}

export async function fetchStudentChangeApplications(
  id: number,
  params: { page?: number; pageSize?: number } = {},
) {
  const response = await apiClient.get<ApiResponse<StudentChangeApplicationListResponse>>(
    `/api/admin/students/${id}/change-applications`,
    { params },
  );
  return response.data.data;
}

export async function fetchStudentMaterials(id: number, orderId?: number) {
  const response = await apiClient.get<ApiResponse<{
    lifecycleId: number;
    studentId: number;
    orderId: number;
    materialStatus: string;
    currentNode: string;
    template: WorkMaterialTemplate | null;
    items: Array<{
      fieldId: number;
      valueText?: string | null;
      valueJson?: unknown;
      fileItems?: Array<Record<string, unknown>>;
      reviewStatus?: string;
      issueReason?: string;
    }>;
  }>>(`/api/admin/students/${id}/materials`, { params: { orderId } });
  return response.data.data;
}

export async function saveStudentMaterials(
  id: number,
  payload: { items: MaterialSubmissionItemPayload[] },
  orderId?: number,
) {
  const response = await apiClient.post<ApiResponse<{
    lifecycleId: number;
    studentId: number;
    orderId: number;
    materialStatus: string;
    currentNode: string;
    items: Array<Record<string, unknown>>;
  }>>(`/api/admin/students/${id}/materials`, payload, { params: { orderId } });
  return response.data.data;
}
