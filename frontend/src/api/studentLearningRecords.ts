import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type StudentLearningStatus = "UNSTARTED" | "STUDYING" | "COMPLETED";
export type StudentLearningCompleteStatus = "COMPLETED" | "UNCOMPLETED";

export type StudentLearningRecordQuery = {
  keyword?: string;
  productId?: number;
  certificateId?: number;
  workTypeId?: number;
  workLevelId?: number;
  workDirectionId?: number;
  learningStatus?: StudentLearningStatus;
  studiedStart?: string;
  studiedEnd?: string;
  page?: number;
  pageSize?: number;
};

export type StudentLearningRecordItem = {
  studentId: number;
  studentNo: string;
  studentName: string;
  phone: string;
  idCardNo: string;
  certificateId: number;
  certificateName: string;
  totalLessonCount: number;
  studiedLessonCount: number;
  studyCount: number;
  studyTimeSeconds: number;
  firstStudiedAt?: string;
  lastStudiedAt?: string;
};

export type StudentLearningRecordListResponse = {
  items: StudentLearningRecordItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type StudentLearningLessonQuery = {
  keyword?: string;
  completeStatus?: StudentLearningCompleteStatus;
  page?: number;
  pageSize?: number;
};

export type StudentLearningLessonItem = {
  lessonId: number;
  lessonTitle: string;
  courseId: number;
  courseName: string;
  chapterId: number;
  chapterName: string;
  studyCount: number;
  isCompleteWatch: boolean;
  studyTimeSeconds: number;
  firstStudiedAt?: string;
  lastStudiedAt?: string;
};

export type StudentLearningLessonListResponse = {
  items: StudentLearningLessonItem[];
  page: number;
  pageSize: number;
  total: number;
};

export type StudentLearningImportPreviewItem = {
  rowNo: number;
  name: string;
  phone: string;
  idCardNo: string;
  status: "MATCHED" | "NOT_MATCHED" | "DUPLICATED" | "INVALID";
  reason?: string;
  studentId?: number;
  studentNo?: string;
  studentName?: string;
  matchedPhone?: string;
  matchedIdCardNo?: string;
};

export type StudentLearningImportRowPayload = {
  rowNo: number;
  name?: string;
  phone?: string;
  idCardNo?: string;
};

export type StudentLearningImportPreviewResponse = {
  items: StudentLearningImportPreviewItem[];
  stats: {
    total: number;
    matchedCount: number;
    notMatchedCount: number;
    duplicatedCount: number;
    invalidCount: number;
  };
};

export async function fetchStudentLearningRecords(params: StudentLearningRecordQuery) {
  const response = await apiClient.get<ApiResponse<StudentLearningRecordListResponse>>(
    "/api/admin/student-learning-records",
    { params },
  );
  return response.data.data;
}

export async function fetchStudentLearningLessons(
  studentId: number,
  certificateId: number,
  params: StudentLearningLessonQuery,
) {
  const response = await apiClient.get<ApiResponse<StudentLearningLessonListResponse>>(
    `/api/admin/student-learning-records/${studentId}/certificates/${certificateId}/lessons`,
    { params },
  );
  return response.data.data;
}

export async function downloadStudentLearningImportTemplate() {
  const response = await apiClient.get<Blob>(
    "/api/admin/student-learning-records/import-template",
    { responseType: "blob" },
  );
  return response.data;
}

export async function previewStudentLearningImport(rows: StudentLearningImportRowPayload[]) {
  const response = await apiClient.post<ApiResponse<StudentLearningImportPreviewResponse>>(
    "/api/admin/student-learning-records/import-preview",
    { rows },
  );
  return response.data.data;
}

export async function exportStudentLearningImport(rows: StudentLearningImportRowPayload[], certificateId?: number) {
  const response = await apiClient.post<Blob>(
    "/api/admin/student-learning-records/import-export",
    { rows, certificateId },
    { responseType: "blob" },
  );
  return response.data;
}

export async function exportStudentLearningRecords(params: StudentLearningRecordQuery) {
  const response = await apiClient.get<Blob>(
    "/api/admin/student-learning-records/export",
    {
      params,
      responseType: "blob",
    },
  );
  return response.data;
}
