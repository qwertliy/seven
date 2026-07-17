import { apiRequest, type ApiEnvelope } from "@/api/client";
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
  idCardValidPeriod?: string | null;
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
  candidatePhotoFile?: FileAsset | null;
};

export type StudentBasicProfilePayload = {
  nation?: string;
  householdRegion?: Record<string, unknown> | null;
  idCardAddress?: string;
  idCardValidPeriod?: string;
  idCardFrontFile?: FileAsset | null;
  idCardBackFile?: FileAsset | null;
  idCardOcrStatus?: string | null;
  schoolName?: string;
  graduationDate?: string;
  educationCertificateFile?: FileAsset | null;
  educationCertificateOcrStatus?: string | null;
  candidatePhotoFile?: FileAsset | null;
};

/** Fetch the basic student profile used by the material form. */
export async function fetchBasicProfile() {
  const response = await apiRequest<ApiEnvelope<StudentBasicProfile>>({ url: "/api/student/profile/basic" });
  return response.data;
}

/** Save editable basic profile fields submitted by the student. */
export async function saveBasicProfile(payload: StudentBasicProfilePayload, orderId?: number) {
  const query = orderId ? `?orderId=${encodeURIComponent(String(orderId))}` : "";
  const response = await apiRequest<ApiEnvelope<StudentBasicProfile>>({
    url: `/api/student/profile/basic${query}`,
    method: "PUT",
    data: payload,
  });
  return response.data;
}

/** Run OCR for uploaded ID card images and return the updated profile. */
export async function runIdCardOcr(payload: { frontFile?: FileAsset | null; backFile?: FileAsset | null }) {
  const response = await apiRequest<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown>;
    profile: StudentBasicProfile;
  }>>({ url: "/api/student/profile/id-card-ocr", method: "POST", data: payload });
  return response.data;
}

/** Validate uploaded ID card images and return OCR patches without saving profile fields. */
export async function validateIdCardOcr(payload: { frontFile?: FileAsset | null; backFile?: FileAsset | null }) {
  const response = await apiRequest<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown> | null;
    profilePatch?: Partial<StudentBasicProfile>;
  }>>({ url: "/api/student/profile/id-card-ocr/validate", method: "POST", data: payload });
  return response.data;
}

/** Run OCR for an uploaded education certificate and return the updated profile. */
export async function runEducationCertificateOcr(payload: { file?: FileAsset | null }) {
  const response = await apiRequest<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown>;
    profile: StudentBasicProfile;
  }>>({ url: "/api/student/profile/education-certificate-ocr", method: "POST", data: payload });
  return response.data;
}

/** Validate uploaded education certificate and return OCR patches without saving profile fields. */
export async function validateEducationCertificateOcr(payload: { file?: FileAsset | null }) {
  const response = await apiRequest<ApiEnvelope<{
    status: string;
    message: string;
    recognized?: Record<string, unknown> | null;
    profilePatch?: Partial<StudentBasicProfile>;
  }>>({ url: "/api/student/profile/education-certificate-ocr/validate", method: "POST", data: payload });
  return response.data;
}

/** Fetch the dynamic material template and existing submissions. */
export async function fetchMaterialContext(orderId?: number) {
  const query = orderId ? `?orderId=${encodeURIComponent(String(orderId))}` : "";
  const response = await apiRequest<ApiEnvelope<MaterialContext>>({ url: `/api/student/profile/materials${query}` });
  return response.data;
}

/** Save all dynamic material submission fields. */
export async function saveMaterialContext(items: MaterialSubmissionItem[], orderId?: number) {
  const query = orderId ? `?orderId=${encodeURIComponent(String(orderId))}` : "";
  const response = await apiRequest<ApiEnvelope<MaterialContext>>({
    url: `/api/student/profile/materials${query}`,
    method: "PUT",
    data: { items },
  });
  return response.data;
}
