import { apiRequest, type ApiEnvelope } from "@/api/client";
import type { StudentToken, StudentUser } from "@/types/auth";
import type { StudentLoginChoices } from "@/types/material";

/** Request an SMS login code for the student mobile phone. */
export async function sendSmsCode(phone: string) {
  const response = await apiRequest<ApiEnvelope<{
    code?: string;
    expiresIn: number;
    debug: boolean;
  }>>({ url: "/api/student/auth/sms-code", method: "POST", data: { phone } });
  return response.data;
}

/** Login with mobile phone and SMS verification code. */
export async function loginWithCode(phone: string, code: string) {
  const response = await apiRequest<ApiEnvelope<{
    token: StudentToken;
    student: StudentUser;
    loginChoices?: StudentLoginChoices;
  }>>({ url: "/api/student/auth/login", method: "POST", data: { phone, code }, skipAuthRefresh: true });
  return response.data;
}

/** Fetch the login matching choices for a student phone number. */
export async function fetchLoginChoices(phone: string) {
  const response = await apiRequest<ApiEnvelope<StudentLoginChoices>>({
    url: `/api/student/auth/login-choices?phone=${encodeURIComponent(phone)}`,
  });
  return response.data;
}

/** Fetch the current logged-in student profile. */
export async function fetchCurrentStudent() {
  const response = await apiRequest<ApiEnvelope<StudentUser>>({ url: "/api/student/me" });
  return response.data;
}

/** Save the current logged-in student profile fields. */
export async function updateCurrentStudent(payload: {
  avatar?: string | null;
  studentName?: string | null;
  gender?: string | null;
  email?: string | null;
  nation?: string | null;
  householdRegion?: Record<string, unknown> | null;
}) {
  const response = await apiRequest<ApiEnvelope<StudentUser>>({
    url: "/api/student/profile/basic",
    method: "PUT",
    data: payload,
  });
  return response.data;
}

/** Logout the current student session on the server. */
export async function logoutStudent() {
  await apiRequest<ApiEnvelope<unknown>>({ url: "/api/student/auth/logout", method: "POST" });
}
