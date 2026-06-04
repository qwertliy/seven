import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type EducationCourseStatus = "DRAFT" | "ON_SHELF" | "OFF_SHELF";
export type EducationCourseType = "RECORDED" | "LIVE" | "OFFLINE";

export type EducationCourseItem = {
  id: number;
  courseCode: string;
  courseName: string;
  categoryName: string;
  courseType: EducationCourseType;
  price?: string;
  lessonCount: number;
  studentCount: number;
  teacherId?: number;
  teacherName?: string;
  status: EducationCourseStatus;
  isTrial: boolean;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationCourseStats = {
  total: number;
  onShelf: number;
  offShelf: number;
  studentCount: number;
};

export type EducationCourseQuery = {
  keyword?: string;
  categoryName?: string;
  courseType?: EducationCourseType;
  status?: EducationCourseStatus;
  page?: number;
  pageSize?: number;
};

export type EducationCoursePayload = {
  courseName: string;
  categoryName: string;
  courseType: EducationCourseType;
  price?: number;
  lessonCount: number;
  studentCount: number;
  teacherName?: string;
  status: EducationCourseStatus;
  isTrial: boolean;
  remark?: string;
};

export async function fetchEducationCourses(params: EducationCourseQuery) {
  const response = await apiClient.get<ApiResponse<{
    items: EducationCourseItem[];
    page: number;
    pageSize: number;
    total: number;
  }>>("/api/admin/education/courses", { params });
  return response.data.data;
}

export async function fetchEducationCourseStats() {
  const response = await apiClient.get<ApiResponse<EducationCourseStats>>(
    "/api/admin/education/courses/stats",
  );
  return response.data.data;
}

export async function fetchEducationCourseCategories() {
  const response = await apiClient.get<ApiResponse<string[]>>(
    "/api/admin/education/courses/categories",
  );
  return response.data.data;
}

export async function createEducationCourse(payload: EducationCoursePayload) {
  const response = await apiClient.post<ApiResponse<EducationCourseItem>>(
    "/api/admin/education/courses",
    payload,
  );
  return response.data.data;
}

export async function updateEducationCourse(id: number, payload: EducationCoursePayload) {
  const response = await apiClient.put<ApiResponse<EducationCourseItem>>(
    `/api/admin/education/courses/${id}`,
    payload,
  );
  return response.data.data;
}

export async function onShelfEducationCourse(id: number) {
  const response = await apiClient.put<ApiResponse<EducationCourseItem>>(
    `/api/admin/education/courses/${id}/on-shelf`,
  );
  return response.data.data;
}

export async function offShelfEducationCourse(id: number) {
  const response = await apiClient.put<ApiResponse<EducationCourseItem>>(
    `/api/admin/education/courses/${id}/off-shelf`,
  );
  return response.data.data;
}

export async function exportEducationCourses(params: EducationCourseQuery) {
  const response = await apiClient.get<Blob>("/api/admin/education/courses/export", {
    params,
    responseType: "blob",
  });
  return response.data;
}
