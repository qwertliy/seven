import { apiRequest, type ApiEnvelope } from "@/api/client";
import { getStorageText, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";
import type { StudentLoginArchive } from "@/types/material";

export type StudentHomeTodoItem = {
  id?: number;
  taskType?: string;
  status?: string;
  actionType?: string | null;
  actionUrl?: string | null;
  orderId?: number | null;
  title: string;
  desc: string;
  tag: string;
  color: "danger" | "warn" | "info" | "success";
  icon: string;
};

export type StudentHomePayload = {
  student: {
    id: number;
    studentNo: string;
    studentName: string;
    phone: string;
  };
  displayName: string;
  selectedArchive: StudentLoginArchive | null;
  archives: StudentLoginArchive[];
  stats: {
    studyCount: string;
    studyHours: string;
    certificateCount: string;
  };
  service: {
    title: string;
    sub: string;
    progressStep: number;
    currentProgress: string;
  } | null;
  todoItems: StudentHomeTodoItem[];
  todoCount: number;
  nextLesson: {
    tag: string;
    title: string;
    startAt?: string | null;
    endAt?: string | null;
    address?: string | null;
    teacher?: string | null;
  } | null;
  practice: {
    title: string;
    summary: string;
  };
  notices: {
    count: number;
    items: Array<{ title: string; time: string }>;
  };
  noticeItems: Array<{ title: string; time: string }>;
  materialStatus: string;
};

function selectedOrderQuery() {
  const orderId = getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
  return orderId ? `?orderId=${encodeURIComponent(orderId)}` : "";
}

/** Fetch the current student home dashboard payload. */
export async function fetchStudentHome() {
  const response = await apiRequest<ApiEnvelope<StudentHomePayload>>({ url: `/api/student/home${selectedOrderQuery()}` });
  return response.data;
}
