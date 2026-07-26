import { apiRequest, type ApiEnvelope } from "@/api/client";
import { getStorageText, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";

export type StudentQuizHome = {
  student: { id: number; studentName: string; phone: string; studentNo: string };
  displayName: string;
  selectedArchive: { id: number; productName: string; certificateName?: string | null } | null;
  bank: { id: number; bankName: string; bankType: string; questionCount: number } | null;
  rights: {
    hasQuizRight: boolean;
    basicEnabled: boolean;
    sprintEnabled: boolean;
    sprintOpenAt?: string | null;
    emptyReason?: string | null;
  };
  todayPractice: { title: string; summary: string; enabled: boolean };
  entries: Array<{ code: string; title: string; desc: string; enabled: boolean; message: string }>;
  chapters: Array<{
    id: number;
    chapterName: string;
    questionCount: number;
    answeredCount: number;
    wrongCount: number;
    progressPercent: number;
    summary: string;
    enabled: boolean;
    accessStatus?: "OPEN" | "TRY" | "LOCKED";
  }>;
  stats: {
    questionCount: number;
    answeredCount: number;
    continuousDays: number;
    averageAccuracy: number;
    wrongTodoCount: number;
    favoriteCount: number;
  };
};

function selectedOrderQuery() {
  const orderId = getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
  return orderId ? `?orderId=${encodeURIComponent(orderId)}` : "";
}

/** Fetch the current student's quiz home overview. */
export async function fetchStudentQuizHome() {
  const response = await apiRequest<ApiEnvelope<StudentQuizHome>>({ url: `/api/student/quiz/home${selectedOrderQuery()}` });
  return response.data;
}
