import axios from "axios";
import {
  accessTokenStorageKey,
  clearAuthSession,
  readRefreshToken,
  readStoredUser,
  refreshTokenStorageKey,
} from "../components/auth/authStorage";

const baseURL = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

export const apiClient = axios.create({
  baseURL,
  timeout: Number(import.meta.env.VITE_REQUEST_TIMEOUT ?? 30000),
});

let refreshRequest: Promise<{
  accessToken: string;
  refreshToken: string;
}> | null = null;

async function refreshAccessToken() {
  if (!refreshRequest) {
    const refreshToken = readRefreshToken();

    if (!refreshToken) {
      throw new Error("missing refresh token");
    }

    refreshRequest = axios
      .post(`${baseURL}/api/auth/refresh`, { refreshToken })
      .then((response) => {
        const data = response.data.data as {
          token: { accessToken: string; refreshToken: string };
          user: ReturnType<typeof readStoredUser>;
        };

        if (data.user) {
          window.localStorage.setItem(
            accessTokenStorageKey,
            data.token.accessToken,
          );
          window.localStorage.setItem(
            refreshTokenStorageKey,
            data.token.refreshToken,
          );
          window.localStorage.setItem(
            "jh-edu-auth-user",
            JSON.stringify(data.user),
          );
        }

        return {
          accessToken: data.token.accessToken,
          refreshToken: data.token.refreshToken,
        };
      })
      .finally(() => {
        refreshRequest = null;
      });
  }

  return refreshRequest;
}

apiClient.interceptors.request.use((config) => {
  const token = window.localStorage.getItem(accessTokenStorageKey);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const requestUrl = String(error.config?.url ?? "");
    const isRefreshRequest = requestUrl.includes("/api/auth/refresh");
    const isLoginRequest = requestUrl.includes("/api/auth/login");

    if (
      error.response?.status === 401 &&
      !isLoginRequest &&
      !isRefreshRequest &&
      !error.config?._retry
    ) {
      try {
        error.config._retry = true;
        const token = await refreshAccessToken();
        error.config.headers.Authorization = `Bearer ${token.accessToken}`;
        return apiClient.request(error.config);
      } catch {
        clearAuthSession();
        window.location.href = "/login";
      }
    }

    if (error.response?.status === 401 && !isLoginRequest) {
      clearAuthSession();
      window.location.href = "/login";
    }

    return Promise.reject(error);
  },
);
