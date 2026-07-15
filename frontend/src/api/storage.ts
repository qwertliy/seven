import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type FileAsset = {
  name: string;
  key: string;
  url?: string;
  previewUrl?: string;
  size?: number;
  type?: string;
  hash?: string;
  provider?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  uploadedAt?: string;
  uploadedBy?: {
    id: number;
    name: string;
    avatar?: string;
  };
};

function isTemporaryObjectUrl(value?: string) {
  return typeof value === "string" && value.startsWith("blob:");
}

/**
 * Return a file asset payload suitable for API persistence.
 */
export function sanitizeFileAssetForSubmit(file?: FileAsset | null): FileAsset | null {
  if (!file?.key) return null;
  const { previewUrl, url, ...rest } = file;
  return {
    ...rest,
    url: isTemporaryObjectUrl(url) ? undefined : url,
    previewUrl: previewUrl && !isTemporaryObjectUrl(previewUrl) ? previewUrl : undefined,
  } satisfies FileAsset;
}

/**
 * Return file asset payloads suitable for API persistence.
 */
export function sanitizeFileAssetsForSubmit(files?: FileAsset[] | null) {
  return (files || [])
    .map((file) => sanitizeFileAssetForSubmit(file))
    .filter((file): file is FileAsset => file !== null);
}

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

export async function fetchUploadCredential(payload: {
  filename: string;
  bizType: string;
  visibility?: "PUBLIC" | "PRIVATE";
}) {
  const response = await apiClient.post<ApiResponse<UploadCredential>>(
    "/api/admin/storage/upload-credential",
    payload,
  );
  return response.data.data;
}

export type FileAccessUrl = {
  url: string;
  expiresAt?: number | null;
  visibility: "PUBLIC" | "PRIVATE";
};

export async function fetchFilePreviewHtml(payload: {
  key: string;
  filename?: string;
  visibility?: "PUBLIC" | "PRIVATE";
  expiresSeconds?: number;
  bizType?: string;
  bizId?: number;
}) {
  const response = await apiClient.post<string>(
    "/api/admin/storage/preview-html",
    payload,
    {
      responseType: "text",
    },
  );
  return response.data;
}

export async function fetchFileAccessUrl(payload: {
  key: string;
  visibility?: "PUBLIC" | "PRIVATE";
  expiresSeconds?: number;
  bizType?: string;
  bizId?: number;
}) {
  const response = await apiClient.post<ApiResponse<FileAccessUrl>>(
    "/api/admin/storage/access-url",
    payload,
  );
  return response.data.data;
}

export async function uploadFileToQiniu(
  file: File,
  bizType: string,
  visibility: "PUBLIC" | "PRIVATE" = "PRIVATE",
  uploadedBy?: FileAsset["uploadedBy"],
) {
  const credential = await fetchUploadCredential({
    filename: file.name,
    bizType,
    visibility,
  });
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
    previewUrl: undefined,
    size: result.size || file.size,
    type: result.mimeType || file.type,
    hash: result.hash,
    provider: credential.provider,
    visibility: credential.visibility,
    uploadedAt: new Date().toISOString(),
    uploadedBy,
  } satisfies FileAsset;
}
