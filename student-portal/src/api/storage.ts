import Taro from "@tarojs/taro";
import { apiRequest, type ApiEnvelope } from "@/api/client";
import type { FileAsset } from "@/types/material";

export type UploadCredential = {
  provider: "qiniu";
  bucket: string;
  visibility: "PUBLIC" | "PRIVATE";
  uploadUrl: string;
  token: string;
  key: string;
  url?: string;
  expiresIn: number;
};

export type LocalUploadFile = {
  path: string;
  name: string;
  size?: number;
  type?: string;
};

type QiniuUploadResponse = {
  key?: string;
  hash?: string;
  name?: string;
  size?: number;
  mimeType?: string;
};

/** Fetch a Qiniu upload credential for a student-side file. */
export async function fetchUploadCredential(payload: { filename: string; fieldCode?: string }) {
  const response = await apiRequest<ApiEnvelope<UploadCredential>>({
    url: "/api/student/storage/upload-credential",
    method: "POST",
    data: payload,
  });
  return response.data;
}

/** Fetch a temporary readable URL for a stored private file. */
export async function fetchFileAccessUrl(payload: { key: string; fieldCode?: string; expiresSeconds?: number }) {
  const response = await apiRequest<ApiEnvelope<{ url: string; expiresIn: number }>>({
    url: "/api/student/storage/access-url",
    method: "POST",
    data: payload,
  });
  return response.data;
}

function parseUploadData(data: string | Record<string, unknown>): QiniuUploadResponse {
  if (typeof data !== "string") return data as QiniuUploadResponse;
  try {
    return JSON.parse(data) as QiniuUploadResponse;
  } catch {
    return {};
  }
}

/** Upload one local file to Qiniu using platform upload APIs. */
export async function uploadFileToQiniu(file: LocalUploadFile, fieldCode?: string) {
  const credential = await fetchUploadCredential({ filename: file.name, fieldCode });
  const uploadResponse = await Taro.uploadFile({
    url: credential.uploadUrl,
    filePath: file.path,
    name: "file",
    header: {},
    withCredentials: false,
    formData: {
      token: credential.token,
      key: credential.key,
    },
  });
  if (uploadResponse.statusCode < 200 || uploadResponse.statusCode >= 300) {
    throw new Error("文件上传失败，请稍后重试");
  }
  const result = parseUploadData(uploadResponse.data);
  return {
    name: result.name || file.name,
    key: result.key || credential.key,
    url: credential.visibility === "PUBLIC" ? credential.url : undefined,
    size: result.size || file.size,
    type: result.mimeType || file.type,
    hash: result.hash,
    provider: credential.provider,
    visibility: credential.visibility,
    uploadedAt: new Date().toISOString(),
  } satisfies FileAsset;
}
