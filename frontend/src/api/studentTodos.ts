import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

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

export type StudentTodoQuery = {
  studentId?: number;
  orderId?: number;
  taskType?: StudentTodoTaskType;
  status?: StudentTodoStatus;
  keyword?: string;
  startTime?: string;
  endTime?: string;
  page?: number;
  pageSize?: number;
};

export type StudentTodoStudentSnapshot = {
  id: number;
  studentNo?: string;
  studentName?: string;
  phone?: string;
};

export type StudentTodoOrderSnapshot = {
  id: number;
  orderNo?: string;
  productName?: string;
  certificateName?: string;
  paymentStatus?: string;
  status?: string;
};

export type StudentTodoTask = {
  id: number;
  taskNo: string;
  studentId: number;
  orderId?: number;
  taskType: StudentTodoTaskType;
  title: string;
  content: string;
  status: StudentTodoStatus;
  priority: StudentTodoPriority;
  dueAt?: string;
  sourceModule?: string;
  sourceBizType?: string;
  sourceBizId?: number;
  actionType?: StudentTodoActionType;
  actionUrl?: string;
  readAt?: string;
  submittedAt?: string;
  completedAt?: string;
  canceledAt?: string;
  expiredAt?: string;
  cancelReason?: string;
  lastUrgedAt?: string;
  urgeCount: number;
  createdAt?: string;
  updatedAt?: string;
  remark?: string;
  payload?: Record<string, unknown>;
  student?: StudentTodoStudentSnapshot | null;
  order?: StudentTodoOrderSnapshot | null;
  events?: StudentTodoEvent[];
  deliveryLogs?: StudentTodoDeliveryLog[];
};

export type StudentTodoEvent = {
  id: number;
  taskId: number;
  eventType: string;
  fromStatus?: string;
  toStatus?: string;
  actorType: string;
  actorId?: number;
  actorName?: string;
  content: string;
  payload?: Record<string, unknown>;
  createdAt?: string;
};

export type StudentTodoDeliveryLog = {
  id: number;
  taskId: number;
  channel: string;
  sendStatus: string;
  receiverStudentId?: number;
  externalReceiver?: string;
  errorMessage?: string;
  sentAt?: string;
  retryCount: number;
  createdAt?: string;
};

export type StudentTodoListResponse = {
  items: StudentTodoTask[];
  page: number;
  pageSize: number;
  total: number;
};

export type StudentTodoCreatePayload = {
  studentId: number;
  orderId?: number;
  taskType: StudentTodoTaskType;
  title: string;
  content: string;
  priority?: StudentTodoPriority;
  dueAt?: string;
  sourceModule?: string;
  sourceBizType?: string;
  sourceBizId?: number;
  actionType?: StudentTodoActionType;
  actionUrl?: string;
  payload?: Record<string, unknown>;
  remark?: string;
};

export async function fetchStudentTodos(params: StudentTodoQuery) {
  const response = await apiClient.get<ApiResponse<StudentTodoListResponse>>(
    "/api/admin/student-todo-tasks",
    { params },
  );
  return response.data.data;
}

export async function fetchStudentTodoDetail(id: number) {
  const response = await apiClient.get<ApiResponse<StudentTodoTask>>(
    `/api/admin/student-todo-tasks/${id}`,
  );
  return response.data.data;
}

export async function createStudentTodo(payload: StudentTodoCreatePayload) {
  const response = await apiClient.post<ApiResponse<StudentTodoTask>>(
    "/api/admin/student-todo-tasks",
    payload,
  );
  return response.data.data;
}

export async function urgeStudentTodo(id: number, content?: string) {
  const response = await apiClient.post<ApiResponse<StudentTodoTask>>(
    `/api/admin/student-todo-tasks/${id}/urge`,
    { content },
  );
  return response.data.data;
}

export async function cancelStudentTodo(id: number, reason?: string) {
  const response = await apiClient.post<ApiResponse<StudentTodoTask>>(
    `/api/admin/student-todo-tasks/${id}/cancel`,
    { reason },
  );
  return response.data.data;
}

export async function reopenStudentTodo(id: number) {
  const response = await apiClient.post<ApiResponse<StudentTodoTask>>(
    `/api/admin/student-todo-tasks/${id}/reopen`,
  );
  return response.data.data;
}
