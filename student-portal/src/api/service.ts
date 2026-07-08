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
  status: string;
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
  capacityStatus?: string;
  submittedAt: string;
  confirmedAt?: string;
  canceledAt?: string;
  handleRemark?: string;
};

export type StudentInvoiceRecord = {
  id: number;
  applicationNo: string;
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
  invoiceFiles?: Array<Record<string, unknown>>;
  createdAt?: string;
};

export type StudentInvoiceOverview = {
  summary: {
    orderId: number;
    orderNo: string;
    paidAmount: number;
    issuedInvoiceAmount: number;
    approvingInvoiceAmount: number;
    availableInvoiceAmount: number;
    canApply: boolean;
    applyMessage: string;
  };
  items: StudentInvoiceRecord[];
  total: number;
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
  const response = await apiRequest<ApiEnvelope<{ items: StudentBookingSchedule[]; total: number; rights: { hasBookingRight: boolean; emptyReason?: string | null } }>>({
    url: `/api/student/services/${orderId}/booking-schedules?pageSize=10`,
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

/** Fetch invoice summary and records for one student service. */
export async function fetchStudentInvoiceOverview(orderId: number) {
  const response = await apiRequest<ApiEnvelope<StudentInvoiceOverview>>({
    url: `/api/student/services/${orderId}/invoices`,
  });
  return response.data;
}
