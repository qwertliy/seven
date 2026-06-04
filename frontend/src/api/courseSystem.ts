import { apiClient } from "./client";
import { type EducationCourseItem } from "./educationCourses";
import {
  type QuestionBankChapterPayload,
  type QuestionBankSubjectPayload,
} from "./questionBank";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type CourseSystemChapter = {
  id: number;
  bankId: number;
  subjectId: number;
  chapterName: string;
  sort: number;
  isTry: boolean;
  isSprint: boolean;
  status: "ACTIVE" | "DISABLED";
  courseCount: number;
  remark?: string;
};

export type CourseSystemSubject = {
  id: number;
  bankId: number;
  subjectName: string;
  sort: number;
  status: "ACTIVE" | "DISABLED";
  courseCount: number;
  chapterCount: number;
  remark?: string;
  chapters: CourseSystemChapter[];
};

export type CourseSystemCertificate = {
  id: number;
  certificateName: string;
  certificateShortName?: string;
  certificateCode: string;
  bankId?: number;
  subjectCount: number;
  chapterCount: number;
  courseCount: number;
  subjects: CourseSystemSubject[];
};

export type CourseSystemTree = {
  items: CourseSystemCertificate[];
};

export async function fetchCourseSystemTree() {
  const response = await apiClient.get<ApiResponse<CourseSystemTree>>(
    "/api/admin/education/course-system/tree",
  );
  return response.data.data;
}

export async function ensureCourseSystemBank(certificateId: number) {
  const response = await apiClient.post<ApiResponse<{
    bankId: number;
    bankCode: string;
    bankName: string;
    certificateId: number;
  }>>(`/api/admin/education/course-system/certificates/${certificateId}/ensure-bank`);
  return response.data.data;
}

export async function saveCourseSystemSubject(
  bankId: number,
  payload: QuestionBankSubjectPayload,
  subjectId?: number,
) {
  if (subjectId) {
    const response = await apiClient.put<ApiResponse<CourseSystemSubject>>(
      `/api/admin/education/course-system/subjects/${subjectId}`,
      payload,
    );
    return response.data.data;
  }
  const response = await apiClient.post<ApiResponse<CourseSystemSubject>>(
    `/api/admin/education/course-system/banks/${bankId}/subjects`,
    payload,
  );
  return response.data.data;
}

export async function saveCourseSystemChapter(
  bankId: number,
  payload: QuestionBankChapterPayload,
  chapterId?: number,
) {
  if (chapterId) {
    const response = await apiClient.put<ApiResponse<CourseSystemChapter>>(
      `/api/admin/education/course-system/chapters/${chapterId}`,
      payload,
    );
    return response.data.data;
  }
  const response = await apiClient.post<ApiResponse<CourseSystemChapter>>(
    `/api/admin/education/course-system/banks/${bankId}/chapters`,
    payload,
  );
  return response.data.data;
}

export async function fetchCourseSystemChapterCourses(chapterId: number) {
  const response = await apiClient.get<ApiResponse<{
    chapterId: number;
    courseIds: number[];
    items: EducationCourseItem[];
  }>>(`/api/admin/education/course-system/chapters/${chapterId}/courses`);
  return response.data.data;
}

export async function saveCourseSystemChapterCourses(chapterId: number, courseIds: number[]) {
  const response = await apiClient.put<ApiResponse<{
    chapterId: number;
    courseIds: number[];
    items: EducationCourseItem[];
  }>>(`/api/admin/education/course-system/chapters/${chapterId}/courses`, {
    courseIds,
  });
  return response.data.data;
}
