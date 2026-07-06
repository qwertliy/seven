import type { StudentToken, StudentUser } from "@/types/auth";
import { getStorageText, removeStorageItem, setStorageText } from "@/utils/platform";

const ACCESS_TOKEN_KEY = "studentPortal.accessToken";
const REFRESH_TOKEN_KEY = "studentPortal.refreshToken";
const STUDENT_KEY = "studentPortal.student";

export function saveAuthSession(token: StudentToken, student: StudentUser) {
  setStorageText(ACCESS_TOKEN_KEY, token.accessToken);
  setStorageText(REFRESH_TOKEN_KEY, token.refreshToken);
  setStorageText(STUDENT_KEY, JSON.stringify(student));
}

/** Clear persisted student login credentials. */
export function clearAuthSession() {
  removeStorageItem(ACCESS_TOKEN_KEY);
  removeStorageItem(REFRESH_TOKEN_KEY);
  removeStorageItem(STUDENT_KEY);
}

/** Read the current access token from cross-end storage. */
export function readAccessToken() {
  return getStorageText(ACCESS_TOKEN_KEY);
}

/** Read the current refresh token from cross-end storage. */
export function readRefreshToken() {
  return getStorageText(REFRESH_TOKEN_KEY);
}

/** Read the cached current student profile. */
export function readStudent(): StudentUser | null {
  const raw = getStorageText(STUDENT_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as StudentUser;
  } catch {
    return null;
  }
}

/** Return whether the student currently has a cached access token. */
export function isLoggedIn() {
  return Boolean(readAccessToken());
}
