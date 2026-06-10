import { request, saveTokens } from "./http";
import type {
  FillLogPayload,
  FireLoginCredential,
  FireSignupProfile,
  LoginResponse,
  PendingStudentResponse,
  PluginMeResponse,
} from "../types/chromePlugin";

export async function loginChromePlugin(payload: { username: string; password: string }) {
  const data = await request<LoginResponse>({
    method: "POST",
    url: "/api/admin/chrome-plugin/auth/login",
    data: payload,
    auth: false,
  });
  await saveTokens(data.token.accessToken, data.token.refreshToken);
  return data;
}

export function getChromePluginMe() {
  return request<PluginMeResponse>({ url: "/api/admin/chrome-plugin/me" });
}

export function listPendingStudents(params: {
  page: number;
  pageSize: number;
  keyword?: string;
  status?: string;
}) {
  return request<PendingStudentResponse>({
    url: "/api/admin/chrome-plugin/students/pending",
    params,
  });
}

export function getFireLoginCredential(studentId: number) {
  return request<FireLoginCredential>({
    method: "POST",
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-login-credential`,
  });
}

export function getFireSignupProfile(studentId: number) {
  return request<FireSignupProfile>({
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-signup-profile`,
  });
}

export function recordFireSignupFillLog(studentId: number, payload: FillLogPayload) {
  return request<{ success: boolean }>({
    method: "POST",
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-signup-profile/fill-log`,
    data: payload,
  });
}

