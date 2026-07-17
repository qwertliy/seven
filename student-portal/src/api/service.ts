import { apiRequest, type ApiEnvelope } from "@/api/client";

export type StudentServiceItem = {
  id: number;
  orderNo: string;
  serviceName: string;
  certificateName?: string | null;
  classTag?: string | null;
  statusCode: "ACTIVE" | "COMPLETED" | "CANCELED" | "EXPIRED";
  statusText: string;
  createdAt?: string | null;
  expireAt?: string | null;
  amount: string;
  paidAmount: string;
  materialStatus: string;
  rights: Array<{ code: string; title: string; enabled: boolean; summary: string }>;
  actions: Array<{ code: string; title: string; enabled: boolean }>;
};

export type StudentBookingSchedule = {
  id: number;
  courseName: string;
  certificateShortName?: string;
  courseType: string;
  teacherName?: string;
  teacherNames?: string[];
  siteName?: string;
  startTime: string;
  endTime: string;
  capacity?: number;
  bookedCount: number;
  remainingCapacity?: number | null;
  status: string;
  canBook?: boolean;
  bookBlockReason?: string | null;
  cancelDeadlineAt?: string | null;
};

export type StudentBookingRecord = {
  id: number;
  scheduleId: number;
  courseName: string;
  certificateShortName?: string;
  courseType: string;
  teacherName?: string;
  teacherNames?: string[];
  siteName?: string;
  startTime: string;
  endTime: string;
  status: string;
  statusText?: string;
  capacityStatus?: string;
  entitlementStatus?: string;
  bookingCostCount?: number;
  cancelDeadlineAt?: string | null;
  rejectedAt?: string | null;
  rejectReason?: string | null;
  canCancel?: boolean;
  cancelWillRelease?: boolean;
  cancelTip?: string;
  submittedAt: string;
  confirmedAt?: string;
  canceledAt?: string;
  handleRemark?: string;
};

export type StudentBookingRightsSummary = {
  id?: number;
  hasBookingRight: boolean;
  isUnlimited: boolean;
  totalCount: number | null;
  usedCount: number;
  frozenCount: number;
  remainingCount: number | null;
  freeCancelBeforeHours?: number;
  approvalMode?: string;
  emptyReason?: string | null;
};

export type StudentBookingScheduleOverview = {
  items: StudentBookingSchedule[];
  total: number;
  rights: StudentBookingRightsSummary;
  rightsSummary?: StudentBookingRightsSummary;
  filters?: {
    dates?: Array<{ label: string; value: string }>;
    sites?: Array<{ label: string; value: number }>;
    courseTypes?: Array<{ label: string; value: string }>;
  };
};

export type StudentInvoiceRecord = {
  id: number;
  applicationNo: string;
  orderId?: number;
  orderNo?: string;
  productName?: string;
  certificateName?: string;
  sourceNo?: string;
  invoiceTitle?: string;
  invoiceType?: string;
  invoiceAmount: number;
  issuedAmount: number;
  status: string;
  invoiceNo?: string;
  invoiceCode?: string;
  issuedAt?: string;
  eInvoiceUrl?: string;
  buyerEmail?: string;
  rejectReason?: string | null;
  redFlushedAt?: string | null;
  redFlushReason?: string | null;
  invoiceFiles?: Array<Record<string, unknown>>;
  createdAt?: string;
  updatedAt?: string;
};

export type StudentInvoiceFeeItem = {
  id?: number;
  componentName: string;
  componentType?: string;
  amount: number;
  paidAmount: number;
  refundedAmount?: number;
};

export type StudentInvoiceOrderSummary = {
  orderId: number;
  orderNo: string;
  productName?: string | null;
  certificateName?: string | null;
  paidAmount: number;
  invoiceBaseAmount?: number;
  issuedInvoiceAmount: number;
  approvingInvoiceAmount: number;
  availableInvoiceAmount: number;
  feeItems?: StudentInvoiceFeeItem[];
  canApply: boolean;
  applyMessage: string;
};

export type StudentInvoiceOverview = {
  summary: StudentInvoiceOrderSummary;
  summaries?: StudentInvoiceOrderSummary[];
  items: StudentInvoiceRecord[];
  total: number;
};

export type StudentInvoiceApplyPayload = {
  invoiceTitle: string;
  titleType: "PERSONAL" | "ENTERPRISE";
  taxNo?: string;
  personIdNo?: string;
  buyerEmail?: string;
  buyerMobile?: string;
  invoiceContent?: string;
  requestedAmount: number;
  remark?: string;
};

export type StudentServiceOverview = {
  student: { id: number; studentName: string; phone: string; studentNo: string };
  displayName: string;
  services: StudentServiceItem[];
  stats: { total: number; active: number; completed: number; inactive: number };
};

/** Fetch current student's service list overview. */
export async function fetchStudentServicesOverview() {
  const response = await apiRequest<ApiEnvelope<StudentServiceOverview>>({ url: "/api/student/services/overview" });
  return response.data;
}

/** Fetch available booking schedules for one student service. */
export async function fetchStudentBookingSchedules(orderId: number) {
  const response = await apiRequest<ApiEnvelope<StudentBookingScheduleOverview>>({
    url: `/api/student/services/${orderId}/booking-schedules?pageSize=10`,
  });
  return response.data;
}

/** Fetch available booking schedules for one student service with filters. */
export async function fetchStudentBookingSchedulesWithFilters(
  orderId: number,
  params: { date?: string; siteId?: number; courseType?: string; pageSize?: number } = {},
) {
  const query = new URLSearchParams();
  query.set("pageSize", String(params.pageSize || 10));
  if (params.date) query.set("date", params.date);
  if (params.siteId) query.set("siteId", String(params.siteId));
  if (params.courseType) query.set("courseType", params.courseType);
  const response = await apiRequest<ApiEnvelope<StudentBookingScheduleOverview>>({
    url: `/api/student/services/${orderId}/booking-schedules?${query.toString()}`,
  });
  return response.data;
}

/** Fetch current student's booking records for one service. */
export async function fetchStudentBookings(orderId: number) {
  const response = await apiRequest<ApiEnvelope<{ items: StudentBookingRecord[]; total: number }>>({
    url: `/api/student/services/${orderId}/bookings`,
  });
  return response.data;
}

/** Create one student-side booking. */
export async function createStudentBooking(orderId: number, scheduleId: number, remark?: string) {
  const response = await apiRequest<ApiEnvelope<StudentBookingRecord>>({
    url: `/api/student/services/${orderId}/bookings`,
    method: "POST",
    data: { scheduleId, remark },
  });
  return response.data;
}

/** Cancel one student-side booking. */
export async function cancelStudentBooking(orderId: number, bookingId: number, handleRemark?: string) {
  const response = await apiRequest<ApiEnvelope<StudentBookingRecord>>({
    url: `/api/student/services/${orderId}/bookings/${bookingId}/cancel`,
    method: "POST",
    data: { handleRemark },
  });
  return response.data;
}

/** Fetch invoice summaries and records for current student's services. */
export async function fetchStudentInvoiceOverview(orderId?: number) {
  const response = await apiRequest<ApiEnvelope<StudentInvoiceOverview>>({
    url: orderId ? `/api/student/services/${orderId}/invoices` : "/api/student/services/invoices/overview",
  });
  return response.data;
}

/** Submit one student-side invoice application for approval. */
export async function submitStudentInvoiceApplication(orderId: number, payload: StudentInvoiceApplyPayload) {
  const response = await apiRequest<ApiEnvelope<StudentInvoiceRecord>>({
    url: `/api/student/services/${orderId}/invoices/apply`,
    method: "POST",
    data: payload,
  });
  return response.data;
}

/** Resubmit one rejected student-side invoice application without changing its application number. */
export async function resubmitStudentInvoiceApplication(orderId: number, requestId: number, payload: StudentInvoiceApplyPayload) {
  const response = await apiRequest<ApiEnvelope<StudentInvoiceRecord>>({
    url: `/api/student/services/${orderId}/invoices/${requestId}/resubmit`,
    method: "POST",
    data: payload,
  });
  return response.data;
}
