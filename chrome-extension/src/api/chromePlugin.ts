import { request, saveTokens } from "./http";
import type {
  FillLogPayload,
  ExamScoreDetail,
  ExamScoreSavePayload,
  ExamRuleResponse,
  FireOperatorExamArrangementPayload,
  FireOperatorPreRegistrationPayload,
  FireLoginCredential,
  FireRegisterCredential,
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
  examStatus?: string;
}) {
  return request<PendingStudentResponse>({
    url: "/api/admin/chrome-plugin/students/pending",
    params,
  });
}

/** Register a fire-operator pre-registration number using the admin lifecycle API. */
export function registerFireOperatorPreRegistration(orderId: number, payload: FireOperatorPreRegistrationPayload) {
  return request<{ id: number; orderId: number; preRegistrationNo: string }>({
    method: "POST",
    url: `/api/admin/education/lifecycle/fire-operator/students/${orderId}/pre-registration`,
    data: payload,
  });
}

/** Update fire-operator exam arrangement fields using the admin lifecycle API. */
export function updateFireOperatorExamArrangement(orderId: number, payload: FireOperatorExamArrangementPayload) {
  return request<{ id: number; orderId: number }>({
    method: "PUT",
    url: `/api/admin/education/lifecycle/fire-operator/students/${orderId}/exam-arrangements`,
    data: payload,
  });
}

/** Fetch the existing exam record detail for one order. */
export function getExamScoreDetail(orderId: number) {
  return request<ExamScoreDetail>({
    url: `/api/admin/education/exam-scores/${orderId}`,
  });
}

/** Fetch active exam rules so score editing can follow the admin drawer behavior. */
export function listExamRules(params: { workTypeId?: number; status?: string; page?: number; pageSize?: number }) {
  return request<ExamRuleResponse>({
    url: "/api/admin/education/exam-rules",
    params,
  });
}

/** Save edited exam score records for one order. */
export function saveExamScoreDetail(orderId: number, payload: ExamScoreSavePayload) {
  return request<ExamScoreDetail>({
    method: "PUT",
    url: `/api/admin/education/exam-scores/${orderId}`,
    data: payload,
  });
}

export function getFireLoginCredential(studentId: number) {
  return request<FireLoginCredential>({
    method: "POST",
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-login-credential`,
  });
}

/** Fetch short-lived register fields for one fire platform student account. */
export function getFireRegisterCredential(studentId: number) {
  return request<FireRegisterCredential>({
    method: "POST",
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-register-credential`,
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

/** Record one fire platform register autofill result for operation audit. */
export function recordFireRegisterFillLog(studentId: number, payload: FillLogPayload) {
  return request<{ success: boolean }>({
    method: "POST",
    url: `/api/admin/chrome-plugin/students/${studentId}/fire-register/fill-log`,
    data: payload,
  });
}
