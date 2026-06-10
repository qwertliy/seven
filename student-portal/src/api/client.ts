import axios from "axios";
import { clearAuthSession, readAccessToken, readRefreshToken, saveAuthSession } from "@/stores/authStore";

type ApiEnvelope<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

const rawBaseURL = import.meta.env.VITE_API_BASE_URL;
const baseURL = typeof rawBaseURL === "string" ? rawBaseURL.trim() : "";

export const apiClient = axios.create({
  baseURL,
  timeout: Number(import.meta.env.VITE_REQUEST_TIMEOUT ?? 30000),
});

let refreshRequest: Promise<string> | null = null;

function buildApiError(error: unknown) {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error : new Error("请求失败，请稍后重试");
  }
  const responseData = error.response?.data as { message?: string } | undefined;
  return new Error(responseData?.message || error.message || "请求失败，请稍后重试");
}

async function refreshAccessToken() {
  if (!refreshRequest) {
    const refreshToken = readRefreshToken();
    if (!refreshToken) {
      throw new Error("missing refresh token");
    }
    refreshRequest = axios
      .post<ApiEnvelope<{
        token: {
          accessToken: string;
          refreshToken: string;
          tokenType: "Bearer";
          expiresIn: number;
          refreshExpiresIn: number;
        };
        student: {
          id: number;
          studentNo: string;
          studentName: string;
          phone: string;
        };
      }>>(`${baseURL}/api/student/auth/refresh`, { refreshToken })
      .then((response) => {
        saveAuthSession(response.data.data.token, response.data.data.student);
        return response.data.data.token.accessToken;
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
    const isAuthRequest = requestUrl.includes("/api/student/auth/login") || requestUrl.includes("/api/student/auth/refresh");
    if (error.response?.status === 401 && !isAuthRequest && !error.config?._retry) {
      try {
        error.config._retry = true;
        const token = await refreshAccessToken();
        error.config.headers.Authorization = `Bearer ${token}`;
        return apiClient.request(error.config);
      } catch {
        clearAuthSession();
        window.location.href = "/login";
      }
    }
    if (error.response?.status === 401 && !isAuthRequest) {
      clearAuthSession();
      window.location.href = "/login";
    }
    return Promise.reject(buildApiError(error));
  },
);

export type { ApiEnvelope };
