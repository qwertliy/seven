import type { StudentToken, StudentUser } from "@/types/auth";

const ACCESS_TOKEN_KEY = "studentPortal.accessToken";
const REFRESH_TOKEN_KEY = "studentPortal.refreshToken";
const STUDENT_KEY = "studentPortal.student";

export function saveAuthSession(token: StudentToken, student: StudentUser) {
  localStorage.setItem(ACCESS_TOKEN_KEY, token.accessToken);
  localStorage.setItem(REFRESH_TOKEN_KEY, token.refreshToken);
  localStorage.setItem(STUDENT_KEY, JSON.stringify(student));
}

export function clearAuthSession() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(STUDENT_KEY);
}

export function readAccessToken() {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function readRefreshToken() {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function readStudent(): StudentUser | null {
  const raw = localStorage.getItem(STUDENT_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as StudentUser;
  } catch {
    return null;
  }
}

export function isLoggedIn() {
  return Boolean(readAccessToken());
}
