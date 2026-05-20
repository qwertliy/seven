import axios, { type AxiosResponse, type InternalAxiosRequestConfig } from "axios";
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

const rawApiClientRequest: typeof apiClient.request =
  apiClient.request.bind(apiClient);
const pendingGetRequests = new Map<string, Promise<unknown>>();

function normalizeParams(value: unknown): unknown {
  if (Array.isArray(value)) {
    return value.map(normalizeParams);
  }
  if (value && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .filter(([, item]) => item !== undefined)
      .sort(([left], [right]) => left.localeCompare(right))
      .reduce<Record<string, unknown>>((result, [key, item]) => {
        result[key] = normalizeParams(item);
        return result;
      }, {});
  }
  return value;
}

function buildPendingGetKey(config: InternalAxiosRequestConfig) {
  const method = String(config.method ?? "get").toLowerCase();

  if (method !== "get") {
    return null;
  }

  return JSON.stringify({
    baseURL: config.baseURL ?? "",
    url: config.url ?? "",
    params: normalizeParams(config.params),
  });
}

apiClient.request = function dedupeGetRequest<T = unknown, R = AxiosResponse<T>, D = unknown>(
  config: InternalAxiosRequestConfig<D>,
) {
  const key = buildPendingGetKey(config);

  if (!key) {
    return rawApiClientRequest<T, R, D>(config);
  }

  const pendingRequest = pendingGetRequests.get(key) as Promise<R> | undefined;

  if (pendingRequest) {
    return pendingRequest;
  }

  const request = rawApiClientRequest<T, R, D>(config).finally(() => {
    pendingGetRequests.delete(key);
  });
  pendingGetRequests.set(key, request);
  return request;
};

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
