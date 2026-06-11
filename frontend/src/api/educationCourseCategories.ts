import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type EducationCourseCategoryStatus = "ACTIVE" | "DISABLED";
export type EducationCourseCategoryIcon = "fire" | "shield" | "building" | "badge";

export type EducationCourseCategoryItem = {
  id: number;
  categoryCode: string;
  categoryName: string;
  parentId?: number | null;
  iconKey: EducationCourseCategoryIcon;
  sort: number;
  status: EducationCourseCategoryStatus;
  courseCount: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
  children: EducationCourseCategoryItem[];
};

export type EducationCourseCategoryPayload = {
  categoryName: string;
  parentId?: number | null;
  iconKey: EducationCourseCategoryIcon;
  sort: number;
  status: EducationCourseCategoryStatus;
  remark?: string;
};

export async function fetchEducationCourseCategoryTree() {
  const response = await apiClient.get<ApiResponse<EducationCourseCategoryItem[]>>(
    "/api/admin/education/course-categories/tree",
  );
  return response.data.data;
}

export async function createEducationCourseCategory(payload: EducationCourseCategoryPayload) {
  const response = await apiClient.post<ApiResponse<EducationCourseCategoryItem>>(
    "/api/admin/education/course-categories",
    payload,
  );
  return response.data.data;
}

export async function updateEducationCourseCategory(id: number, payload: EducationCourseCategoryPayload) {
  const response = await apiClient.put<ApiResponse<EducationCourseCategoryItem>>(
    `/api/admin/education/course-categories/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEducationCourseCategory(id: number) {
  const response = await apiClient.delete<ApiResponse<EducationCourseCategoryItem>>(
    `/api/admin/education/course-categories/${id}`,
  );
  return response.data.data;
}
