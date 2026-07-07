import Taro from "@tarojs/taro";
import { clearAuthSession, readAccessToken, readRefreshToken, saveAuthSession } from "@/stores/authStore";
import { getApiBaseUrl, getRequestTimeout, joinApiUrl, redirectToLogin } from "@/utils/platform";

type ApiEnvelope<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

type ApiMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

type ApiRequestOptions = {
  url: string;
  method?: ApiMethod;
  data?: unknown;
  headers?: Record<string, string>;
  skipAuthRefresh?: boolean;
  retry?: boolean;
};

let refreshRequest: Promise<string> | null = null;

function buildApiError(error: unknown) {
  if (error instanceof Error) return error;
  if (typeof error === "object" && error) {
    const response = error as { data?: { message?: string }; errMsg?: string };
    return new Error(response.data?.message || response.errMsg || "请求失败，请稍后重试");
  }
  return new Error("请求失败，请稍后重试");
}

async function refreshAccessToken() {
  if (!refreshRequest) {
    const refreshToken = readRefreshToken();
    if (!refreshToken) {
      throw new Error("missing refresh token");
    }
    refreshRequest = request<ApiEnvelope<{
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
      }>>({
        url: "/api/student/auth/refresh",
        method: "POST",
        data: { refreshToken },
        skipAuthRefresh: true,
      })
      .then((response) => {
        saveAuthSession(response.data.token, response.data.student);
        return response.data.token.accessToken;
      })
      .finally(() => {
        refreshRequest = null;
      });
  }
  return refreshRequest;
}

async function request<T>({ url, method = "GET", data, headers = {}, skipAuthRefresh = false, retry = false }: ApiRequestOptions): Promise<T> {
  const baseURL = getApiBaseUrl();
  const token = readAccessToken();
  const requestHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...headers,
  };
  if (token) {
    requestHeaders.Authorization = `Bearer ${token}`;
  }

  try {
    const response = await Taro.request<T>({
      url: joinApiUrl(baseURL, url),
      method,
      data,
      header: requestHeaders,
      timeout: getRequestTimeout(),
    });
    if (response.statusCode === 401 && !skipAuthRefresh && !retry) {
      const nextToken = await refreshAccessToken();
      return request<T>({
        url,
        method,
        data,
        headers: { ...headers, Authorization: `Bearer ${nextToken}` },
        skipAuthRefresh,
        retry: true,
      });
    }
    if (response.statusCode === 401 && !skipAuthRefresh) {
      clearAuthSession();
      redirectToLogin();
      throw new Error("登录已过期，请重新登录");
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw response;
    }
    return response.data;
  } catch (error) {
    if (!skipAuthRefresh && retry) {
      clearAuthSession();
      redirectToLogin();
    }
    throw buildApiError(error);
  }
}

/** Send an authenticated API request with token refresh recovery. */
export async function apiRequest<T>(options: ApiRequestOptions) {
  return request<T>(options);
}

export type { ApiEnvelope };
