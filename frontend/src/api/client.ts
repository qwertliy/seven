import axios from "axios";
import {
  clearAuthSession,
  persistAuthSession,
  readAccessToken,
  readRefreshToken,
  readStoredUser,
} from "../components/auth/authStorage";

const rawBaseURL = import.meta.env.VITE_API_BASE_URL;
const baseURL =
  (typeof rawBaseURL === "string" ? rawBaseURL.trim() : "") || "http://127.0.0.1:8000";

export const apiClient = axios.create({
  baseURL,
  timeout: Number(import.meta.env.VITE_REQUEST_TIMEOUT ?? 30000),
});

function buildApiError(error: unknown) {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error : new Error("请求失败，请稍后重试");
  }

  const responseData = error.response?.data as
    | {
        message?: string;
        code?: string;
        details?: unknown;
      }
    | undefined;
  const normalizedError = new Error(
    responseData?.message || error.message || "请求失败，请稍后重试",
  ) as Error & {
    code?: string;
    details?: unknown;
    status?: number;
    response?: typeof error.response;
    cause?: unknown;
  };

  normalizedError.code = responseData?.code;
  normalizedError.details = responseData?.details;
  normalizedError.status = error.response?.status;
  normalizedError.response = error.response;
  normalizedError.cause = error;

  return normalizedError;
}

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
          persistAuthSession({
            accessToken: data.token.accessToken,
            refreshToken: data.token.refreshToken,
            user: data.user,
          });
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
  const token = readAccessToken();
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

    return Promise.reject(buildApiError(error));
  },
);
