export const accessTokenStorageKey = "jh-edu-access-token";
export const refreshTokenStorageKey = "jh-edu-refresh-token";
export const authUserStorageKey = "jh-edu-auth-user";

export type AuthUser = {
  id: number;
  username: string;
  realName: string;
  status: string;
  roleCodes: string[];
  permissionCodes: string[];
};

export function persistAuthSession(payload: {
  accessToken: string;
  refreshToken: string;
  user: AuthUser;
}) {
  window.localStorage.setItem(accessTokenStorageKey, payload.accessToken);
  window.localStorage.setItem(refreshTokenStorageKey, payload.refreshToken);
  window.localStorage.setItem(authUserStorageKey, JSON.stringify(payload.user));
}

export function clearAuthSession() {
  window.localStorage.removeItem(accessTokenStorageKey);
  window.localStorage.removeItem(refreshTokenStorageKey);
  window.localStorage.removeItem(authUserStorageKey);
}

export function readStoredUser() {
  const raw = window.localStorage.getItem(authUserStorageKey);

  if (!raw) {
    return null;
  }

  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    clearAuthSession();
    return null;
  }
}

export function readAccessToken() {
  return window.localStorage.getItem(accessTokenStorageKey);
}

export function readRefreshToken() {
  return window.localStorage.getItem(refreshTokenStorageKey);
}
