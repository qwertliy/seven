import { apiClient, type ApiEnvelope } from "@/api/client";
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

export async function fetchUploadCredential(payload: { filename: string; fieldCode?: string }) {
  const response = await apiClient.post<ApiEnvelope<UploadCredential>>("/api/student/storage/upload-credential", payload);
  return response.data.data;
}

export async function fetchFileAccessUrl(payload: { key: string; fieldCode?: string; expiresSeconds?: number }) {
  const response = await apiClient.post<ApiEnvelope<{ url: string; expiresIn: number }>>("/api/student/storage/access-url", payload);
  return response.data.data;
}

export async function uploadFileToQiniu(file: File, fieldCode?: string) {
  const credential = await fetchUploadCredential({ filename: file.name, fieldCode });
  const formData = new FormData();
  formData.append("token", credential.token);
  formData.append("key", credential.key);
  formData.append("file", file, file.name);
  const uploadResponse = await fetch(credential.uploadUrl, {
    method: "POST",
    body: formData,
  });
  if (!uploadResponse.ok) {
    throw new Error("文件上传失败，请稍后重试");
  }
  const result = (await uploadResponse.json()) as {
    key?: string;
    hash?: string;
    name?: string;
    size?: number;
    mimeType?: string;
  };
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
