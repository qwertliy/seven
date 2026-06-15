export const accessTokenStorageKey = "jh-edu-access-token";
export const refreshTokenStorageKey = "jh-edu-refresh-token";
export const authUserStorageKey = "jh-edu-auth-user";

export type AuthUser = {
  id: number;
  username: string;
  realName: string;
  avatar?: string;
  phone?: string;
  email?: string;
  wechat?: string;
  wechatQrCodeUrl?: string;
  companyId?: number;
  companyName?: string;
  departmentId?: number;
  departmentName?: string;
  postId?: number;
  postName?: string;
  status: string;
  lastLoginAt?: string;
  roleCodes: string[];
  roleNames?: string[];
  permissionCodes: string[];
  feishuBindingStatus?: string;
  feishuLastSyncedAt?: string;
};

type AuthSnapshot = {
  accessToken: string | null;
  refreshToken: string | null;
  user: AuthUser | null;
  isBootstrapping: boolean;
};

type AuthListener = () => void;

const listeners = new Set<AuthListener>();

let authState: AuthSnapshot = {
  accessToken: window.localStorage.getItem(accessTokenStorageKey),
  refreshToken: window.localStorage.getItem(refreshTokenStorageKey),
  user: readStoredUserFromStorage(),
  isBootstrapping: Boolean(window.localStorage.getItem(accessTokenStorageKey)),
};

function emitAuthChange() {
  listeners.forEach((listener) => listener());
}

function readStoredUserFromStorage() {
  const raw = window.localStorage.getItem(authUserStorageKey);

  if (!raw) {
    return null;
  }

  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    window.localStorage.removeItem(accessTokenStorageKey);
    window.localStorage.removeItem(refreshTokenStorageKey);
    window.localStorage.removeItem(authUserStorageKey);
    return null;
  }
}

export function persistAuthSession(payload: {
  accessToken: string;
  refreshToken: string;
  user: AuthUser;
}) {
  window.localStorage.setItem(accessTokenStorageKey, payload.accessToken);
  window.localStorage.setItem(refreshTokenStorageKey, payload.refreshToken);
  window.localStorage.setItem(authUserStorageKey, JSON.stringify(payload.user));
  authState = {
    accessToken: payload.accessToken,
    refreshToken: payload.refreshToken,
    user: payload.user,
    isBootstrapping: false,
  };
  emitAuthChange();
}

export function updateStoredUser(user: AuthUser) {
  window.localStorage.setItem(authUserStorageKey, JSON.stringify(user));
  authState = {
    ...authState,
    user,
  };
  emitAuthChange();
}

export function clearAuthSession() {
  window.localStorage.removeItem(accessTokenStorageKey);
  window.localStorage.removeItem(refreshTokenStorageKey);
  window.localStorage.removeItem(authUserStorageKey);
  authState = {
    accessToken: null,
    refreshToken: null,
    user: null,
    isBootstrapping: false,
  };
  emitAuthChange();
}

export function setAuthBootstrapping(isBootstrapping: boolean) {
  authState = {
    ...authState,
    isBootstrapping,
  };
  emitAuthChange();
}

export function readStoredUser() {
  return authState.user;
}

export function readAccessToken() {
  return authState.accessToken;
}

export function readRefreshToken() {
  return authState.refreshToken;
}

export function getAuthSnapshot() {
  return authState;
}

export function subscribeAuthChange(listener: AuthListener) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
