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
  categoryId?: number;
  categoryName: string;
  certificateId?: number;
  certificateName?: string;
  courseType: EducationCourseType;
  price?: string;
  courseIntro?: string;
  validityDays?: number;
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

export type EducationCourseChapterItem = {
  id: number;
  courseId?: number;
  chapterName: string;
  sort: number;
  status: string;
  lessonCount?: number;
  durationMinutes?: number;
  lessons?: EducationCourseLessonItem[];
  remark?: string;
};

export type EducationCourseLessonItem = {
  id: number;
  courseId: number;
  chapterId: number;
  lessonTitle: string;
  durationMinutes: number;
  sort: number;
  status: string;
  isFree: boolean;
  videoUrl?: string;
  remark?: string;
};

export type EducationCourseSubjectItem = {
  id: number;
  subjectName: string;
  bankId: number;
  bankName: string;
  certificateId?: number;
  certificateName?: string;
  sort: number;
  chapters: EducationCourseChapterItem[];
};

export type EducationCourseCertificateItem = {
  id: number;
  certificateName: string;
  certificateCode: string;
  certificateShortName?: string;
};

export type EducationCourseDetail = EducationCourseItem & {
  chapters: EducationCourseChapterItem[];
  subjects: EducationCourseSubjectItem[];
  certificates: EducationCourseCertificateItem[];
  stats: {
    studentCount: number;
    lessonCount: number;
    completionRate?: number | null;
    rating?: number | null;
  };
};

export type EducationCourseStats = {
  total: number;
  onShelf: number;
  offShelf: number;
  studentCount: number;
};

export type EducationCourseCategoryOption = {
  id: number;
  categoryName: string;
};

export type EducationCourseQuery = {
  keyword?: string;
  categoryId?: number;
  certificateId?: number;
  courseType?: EducationCourseType;
  status?: EducationCourseStatus;
  page?: number;
  pageSize?: number;
};

export type EducationCoursePayload = {
  courseName: string;
  categoryId: number;
  certificateId: number;
  courseType: EducationCourseType;
  price?: number;
  courseIntro?: string;
  validityDays?: number;
  teacherName?: string;
  status: EducationCourseStatus;
  isTrial: boolean;
  remark?: string;
};

export type EducationCourseChapterPayload = {
  chapterName: string;
  sort: number;
  status: string;
  remark?: string;
};

export type EducationCourseLessonPayload = {
  lessonTitle: string;
  durationMinutes: number;
  sort: number;
  status: string;
  isFree: boolean;
  videoUrl?: string;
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
  const response = await apiClient.get<ApiResponse<EducationCourseCategoryOption[]>>(
    "/api/admin/education/courses/categories",
  );
  return response.data.data;
}

export async function fetchEducationCourseDetail(id: number) {
  const response = await apiClient.get<ApiResponse<EducationCourseDetail>>(
    `/api/admin/education/courses/${id}`,
  );
  return response.data.data;
}

export async function createEducationCourseChapter(courseId: number, payload: EducationCourseChapterPayload) {
  const response = await apiClient.post<ApiResponse<EducationCourseChapterItem>>(
    `/api/admin/education/courses/${courseId}/chapters`,
    payload,
  );
  return response.data.data;
}

export async function updateEducationCourseChapter(courseId: number, chapterId: number, payload: EducationCourseChapterPayload) {
  const response = await apiClient.put<ApiResponse<EducationCourseChapterItem>>(
    `/api/admin/education/courses/${courseId}/chapters/${chapterId}`,
    payload,
  );
  return response.data.data;
}

export async function createEducationCourseLesson(courseId: number, chapterId: number, payload: EducationCourseLessonPayload) {
  const response = await apiClient.post<ApiResponse<EducationCourseLessonItem>>(
    `/api/admin/education/courses/${courseId}/chapters/${chapterId}/lessons`,
    payload,
  );
  return response.data.data;
}

export async function updateEducationCourseLesson(courseId: number, chapterId: number, lessonId: number, payload: EducationCourseLessonPayload) {
  const response = await apiClient.put<ApiResponse<EducationCourseLessonItem>>(
    `/api/admin/education/courses/${courseId}/chapters/${chapterId}/lessons/${lessonId}`,
    payload,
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
