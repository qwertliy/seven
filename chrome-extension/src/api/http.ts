import axios from "axios";
import type { ApiEnvelope } from "../types/chromePlugin";

const API_BASE_URL_KEY = "jhEduApiBaseUrl";
const ACCESS_TOKEN_KEY = "jhEduAccessToken";
const REFRESH_TOKEN_KEY = "jhEduRefreshToken";
const DEFAULT_API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "https://bns.hlxfjy.cn").replace(/\/$/, "");

export async function getApiBaseUrl() {
  const stored = await chrome.storage.local.get(API_BASE_URL_KEY);
  return String(stored[API_BASE_URL_KEY] || DEFAULT_API_BASE_URL).replace(/\/$/, "");
}

export async function setApiBaseUrl(baseUrl: string) {
  await chrome.storage.local.set({ [API_BASE_URL_KEY]: baseUrl.replace(/\/$/, "") });
}

export async function getAccessToken() {
  const stored = await chrome.storage.local.get(ACCESS_TOKEN_KEY);
  return stored[ACCESS_TOKEN_KEY] ? String(stored[ACCESS_TOKEN_KEY]) : "";
}

export async function saveTokens(accessToken: string, refreshToken: string) {
  await chrome.storage.local.set({
    [ACCESS_TOKEN_KEY]: accessToken,
    [REFRESH_TOKEN_KEY]: refreshToken,
  });
}

export async function clearTokens() {
  await chrome.storage.local.remove([ACCESS_TOKEN_KEY, REFRESH_TOKEN_KEY]);
}

function buildApiError(error: unknown) {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error : new Error("请求失败，请稍后重试");
  }
  const data = error.response?.data as { message?: string; code?: string } | undefined;
  const normalized = new Error(data?.message || error.message || "请求失败，请稍后重试") as Error & {
    code?: string;
    status?: number;
  };
  normalized.code = data?.code;
  normalized.status = error.response?.status;
  return normalized;
}

export async function request<T>(config: {
  method?: "GET" | "POST" | "PUT";
  url: string;
  params?: Record<string, unknown>;
  data?: unknown;
  auth?: boolean;
}) {
  const baseURL = await getApiBaseUrl();
  const token = await getAccessToken();
  try {
    const response = await axios.request<ApiEnvelope<T>>({
      baseURL,
      method: config.method || "GET",
      url: config.url,
      params: config.params,
      data: config.data,
      timeout: 30000,
      headers: config.auth === false || !token ? undefined : { Authorization: `Bearer ${token}` },
    });
    return response.data.data;
  } catch (error) {
    throw buildApiError(error);
  }
}
