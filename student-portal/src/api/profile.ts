import { apiClient, type ApiEnvelope } from "@/api/client";
import type { MaterialContext, MaterialSubmissionItem } from "@/types/material";

export async function fetchMaterialContext() {
  const response = await apiClient.get<ApiEnvelope<MaterialContext>>("/api/student/profile/materials");
  return response.data.data;
}

export async function saveMaterialContext(items: MaterialSubmissionItem[]) {
  const response = await apiClient.put<ApiEnvelope<MaterialContext>>("/api/student/profile/materials", { items });
  return response.data.data;
}
