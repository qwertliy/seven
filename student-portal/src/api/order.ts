import { apiRequest, type ApiEnvelope } from "@/api/client";

export type StudentOrderStatus = "PAID" | "UNPAID" | "CLOSED";

export type StudentOrderTimelineItem = {
  title: string;
  time?: string | null;
};

export type StudentOrderItem = {
  id: number;
  orderNo: string;
  productName: string;
  certificateName?: string | null;
  status: StudentOrderStatus;
  statusText?: string;
  amount: number;
  paidAmount: number;
  createdAt?: string | null;
  paidAt?: string | null;
  paymentMethod?: string | null;
  serviceStatus?: string | null;
  invoiceStatus?: string | null;
  timeline?: StudentOrderTimelineItem[];
};

export type StudentOrderOverview = {
  items: StudentOrderItem[];
  total: number;
  stats?: {
    total: number;
    unpaid: number;
    paid: number;
    closed: number;
  };
};

/** Fetch current student's order list for the learner-side order center. */
export async function fetchStudentOrders() {
  const response = await apiRequest<ApiEnvelope<StudentOrderOverview>>({ url: "/api/student/orders" });
  return response.data;
}
