import { apiRequest, type ApiEnvelope } from "@/api/client";

export type StudentTodoStatus =
  | "PENDING"
  | "VIEWED"
  | "IN_PROGRESS"
  | "SUBMITTED"
  | "REJECTED"
  | "COMPLETED"
  | "CANCELED"
  | "EXPIRED";

export type StudentTodoTaskType =
  | "MATERIAL_FILL"
  | "MATERIAL_REJECTED"
  | "PAYMENT_PENDING"
  | "EXAM_NOTICE_CONFIRM"
  | "EXAM_REGISTRATION_CONFIRM"
  | "COURSE_BOOKING_CONFIRM"
  | "INVOICE_RESUBMIT"
  | "CERTIFICATE_RECEIVE_CONFIRM"
  | "CUSTOM_NOTICE";

export type StudentTodoPriority = "LOW" | "NORMAL" | "HIGH" | "URGENT";

export type StudentTodoActionType =
  | "OPEN_MATERIAL_FORM"
  | "OPEN_PAYMENT"
  | "CONFIRM_EXAM_NOTICE"
  | "OPEN_CUSTOM_URL"
  | "CONFIRM_ONLY";

export type StudentTodoTask = {
  id: number;
  taskNo: string;
  studentId: number;
  orderId?: number | null;
  taskType: StudentTodoTaskType;
  title: string;
  content: string;
  status: StudentTodoStatus;
  priority: StudentTodoPriority;
  dueAt?: string | null;
  actionType?: StudentTodoActionType | null;
  actionUrl?: string | null;
  readAt?: string | null;
  submittedAt?: string | null;
  completedAt?: string | null;
  canceledAt?: string | null;
  expiredAt?: string | null;
  lastUrgedAt?: string | null;
  urgeCount: number;
  createdAt?: string | null;
  updatedAt?: string | null;
  remark?: string | null;
  events?: StudentTodoEvent[];
};

export type StudentTodoEvent = {
  id: number;
  taskId: number;
  eventType: string;
  actorType: string;
  actorName?: string | null;
  content: string;
  createdAt?: string | null;
};

export type StudentTodoSummary = {
  total: number;
  items: StudentTodoTask[];
};

export type StudentTodoListResponse = {
  items: StudentTodoTask[];
  page: number;
  pageSize: number;
  total: number;
};

/** Fetch current student's active todo summary. */
export async function fetchStudentTodoSummary(limit = 3) {
  const response = await apiRequest<ApiEnvelope<StudentTodoSummary>>({
    url: `/api/student/todos/summary?limit=${encodeURIComponent(String(limit))}`,
  });
  return response.data;
}

/** Fetch current student's todo list. */
export async function fetchStudentTodos(params: { status?: StudentTodoStatus; page?: number; pageSize?: number }) {
  const query = new URLSearchParams();
  if (params.status) query.set("status", params.status);
  if (params.page) query.set("page", String(params.page));
  if (params.pageSize) query.set("pageSize", String(params.pageSize));
  const response = await apiRequest<ApiEnvelope<StudentTodoListResponse>>({
    url: `/api/student/todos${query.toString() ? `?${query.toString()}` : ""}`,
  });
  return response.data;
}

/** Fetch one todo task detail and mark it viewed when needed. */
export async function fetchStudentTodoDetail(id: number) {
  const response = await apiRequest<ApiEnvelope<StudentTodoTask>>({ url: `/api/student/todos/${id}` });
  return response.data;
}

/** Mark one todo task as started. */
export async function startStudentTodo(id: number) {
  const response = await apiRequest<ApiEnvelope<StudentTodoTask>>({
    url: `/api/student/todos/${id}/start`,
    method: "POST",
  });
  return response.data;
}

/** Confirm and complete one confirmation todo. */
export async function confirmStudentTodo(id: number, content?: string) {
  const response = await apiRequest<ApiEnvelope<StudentTodoTask>>({
    url: `/api/student/todos/${id}/confirm`,
    method: "POST",
    data: { content },
  });
  return response.data;
}
