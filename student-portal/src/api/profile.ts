import { apiClient, type ApiEnvelope } from "@/api/client";
import type { FileAsset, MaterialContext, MaterialSubmissionItem } from "@/types/material";

export type StudentBasicProfile = {
  id: number;
  studentNo: string;
  studentName: string;
  phone: string;
  idCardNo?: string | null;
  gender?: string;
  age?: number | null;
  nation?: string | null;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string | null;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  idCardOcrStatus?: string | null;
  idCardOcrAt?: string | null;
  idCardOcrRaw?: Record<string, unknown> | null;
  schoolName?: string | null;
  graduationDate?: string | null;
  educationCertificateFile?: FileAsset | null;
  educationCertificateOcrStatus?: string | null;
  educationCertificateOcrAt?: string | null;
  educationCertificateOcrRaw?: Record<string, unknown> | null;
};

export type StudentBasicProfilePayload = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
};

export async function fetchBasicProfile() {
  const response = await apiClient.get<ApiEnvelope<StudentBasicProfile>>("/api/student/profile/basic");
  return response.data.data;
}

export async function saveBasicProfile(payload: StudentBasicProfilePayload) {
  const response = await apiClient.put<ApiEnvelope<StudentBasicProfile>>("/api/student/profile/basic", payload);
  return response.data.data;
}

export async function runIdCardOcr(payload: { frontFile?: FileAsset | null; backFile?: FileAsset | null }) {
  const response = await apiClient.post<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown>;
    profile: StudentBasicProfile;
  }>>("/api/student/profile/id-card-ocr", payload);
  return response.data.data;
}

export async function runEducationCertificateOcr(payload: { file?: FileAsset | null }) {
  const response = await apiClient.post<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown>;
    profile: StudentBasicProfile;
  }>>("/api/student/profile/education-certificate-ocr", payload);
  return response.data.data;
}

export async function fetchMaterialContext() {
  const response = await apiClient.get<ApiEnvelope<MaterialContext>>("/api/student/profile/materials");
  return response.data.data;
}

export async function saveMaterialContext(items: MaterialSubmissionItem[]) {
  const response = await apiClient.put<ApiEnvelope<MaterialContext>>("/api/student/profile/materials", { items });
  return response.data.data;
}
