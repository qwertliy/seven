import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type StudentStatus = "ACTIVE" | "PENDING" | "COMPLETED" | "REFUNDED";

export type StudentListItem = {
  id: number;
  studentNo: string;
  studentName: string;
  phone: string;
  idCardNo?: string;
  gender: string;
  age?: number;
  wechat?: string;
  studentStatus: StudentStatus;
  orderCount: number;
  orderPreviews: StudentOrderPreview[];
  ownerId?: number;
  ownerName?: string;
  sourceOwnerId?: number;
  sourceOwnerName?: string;
  latestOrderId?: number;
  latestOrderNo?: string;
  latestProductId?: number;
  latestProductName?: string;
  latestCertificateId?: number;
  latestCertificateName?: string;
  latestPaymentStatus?: string;
  latestOrderStatus?: string;
  latestEnrollmentStatus?: string;
  latestExamStatus?: string;
  latestRefundStatus?: string;
  latestAmount: number;
  latestPaidAmount: number;
  firstEnrolledAt?: string;
  lastEnrolledAt?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type StudentOrderPreview = {
  id: number;
  orderNo: string;
  productId?: number;
  productName?: string;
  certificateId?: number;
  certificateName?: string;
  amount: number;
  paidAmount: number;
  paymentStatus?: string;
  status?: string;
  enrollmentStatus?: string;
  examStatus?: string;
  refundStatus?: string;
  createdAt?: string;
};

export type StudentListStats = {
  total: number;
  activeCount: number;
  pendingCount: number;
  completedCount: number;
  refundedCount: number;
};

export type StudentListResponse = {
  items: StudentListItem[];
  page: number;
  pageSize: number;
  total: number;
  stats: StudentListStats;
};

export type StudentQuery = {
  keyword?: string;
  studentStatus?: StudentStatus;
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

export async function fetchStudents(params: StudentQuery) {
  const response = await apiClient.get<ApiResponse<StudentListResponse>>(
    "/api/admin/students",
    { params },
  );
  return response.data.data;
}
