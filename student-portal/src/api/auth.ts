import { apiClient, type ApiEnvelope } from "@/api/client";
import type { StudentToken, StudentUser } from "@/types/auth";

export async function sendSmsCode(phone: string) {
  const response = await apiClient.post<ApiEnvelope<{
    code?: string;
    expiresIn: number;
    debug: boolean;
  }>>("/api/student/auth/sms-code", { phone });
  return response.data.data;
}

export async function loginWithCode(phone: string, code: string) {
  const response = await apiClient.post<ApiEnvelope<{
    token: StudentToken;
    student: StudentUser;
  }>>("/api/student/auth/login", { phone, code });
  return response.data.data;
}

export async function fetchCurrentStudent() {
  const response = await apiClient.get<ApiEnvelope<StudentUser>>("/api/student/me");
  return response.data.data;
}

export async function logoutStudent() {
  await apiClient.post("/api/student/auth/logout");
}
