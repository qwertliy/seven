import { apiClient } from "./client";

type ApiResponse<T> = { data: { data: T } };

export type TrueExamTaskStatus = "DRAFT" | "PENDING" | "RUNNING" | "FINISHED";

export type TrueExamTask = {
  id: number;
  taskNo: string;
  taskName: string;
  paperId: number;
  paperName: string;
  paperVersion: string;
  paperCode?: string;
  paperYear?: string | number | null;
  paperBatch?: string | null;
  totalQuestions?: number;
  totalScore?: number;
  passScore?: number;
  examDurationMinutes?: number;
  sourceRegion?: string;
  bankName: string;
  direction?: string;
  scopeName: string;
  startAt?: string;
  endAt?: string;
  assignedCount: number;
  submittedCount: number;
  averageScore?: number;
  passRate?: number;
  status: TrueExamTaskStatus;
  statusText: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type TrueExamTaskPayload = {
  taskName: string;
  paperId: number;
  scopeName: string;
  startAt?: string;
  endAt?: string;
  assignedCount: number;
  submittedCount: number;
  averageScore?: number;
  passRate?: number;
  status: TrueExamTaskStatus;
  remark?: string;
};

export type TrueExamTaskListResponse = {
  items: TrueExamTask[];
  page: number;
  pageSize: number;
  total: number;
};

export type TrueExamStats = {
  taskCount: number;
  runningCount: number;
  submittedCount: number;
  averagePassRate: number;
  assignedCount: number;
};

export type TrueExamSubmission = {
  submissionId: string;
  studentId?: number | null;
  studentName: string;
  studentNo: string;
  phone?: string | null;
  answerStatus: string;
  answerStatusText: string;
  startAt?: string | null;
  submittedAt?: string | null;
  progress: string;
  score?: number | null;
  resultStatus?: string | null;
  resultStatusText?: string | null;
  wrongCount: number;
  correctCount: number;
  durationMinutes?: number | null;
  syncStatus: string;
  syncStatusText: string;
  deviceName?: string | null;
};

export type TrueExamPaperSnapshot = {
  paperName: string;
  paperCode: string;
  paperVersion: string;
  paperYear?: string | number | null;
  paperBatch?: string | null;
  totalQuestions: number;
  totalScore: number;
  passScore: number;
};

export type TrueExamQuestionOption = {
  key: string;
  content: string;
  isCorrect: boolean;
};

export type TrueExamQuestionItem = {
  questionId: number;
  questionNo: number;
  questionCode: string;
  questionType: string;
  title: string;
  correctAnswer: string;
  studentAnswer: string;
  isCorrect: boolean;
  score: number;
  scoreObtained: number;
  judgementText: string;
  options: TrueExamQuestionOption[];
};

export type TrueExamSyncRecord = {
  name: string;
  status: string;
  updatedAt?: string | null;
  source: string;
};

export type TrueExamSubmissionDetail = {
  task: TrueExamTask;
  paper: TrueExamPaperSnapshot;
  submission: TrueExamSubmission;
  questions: TrueExamQuestionItem[];
  syncRecords: TrueExamSyncRecord[];
};

async function unwrap<T>(request: Promise<ApiResponse<T>>) {
  const response = await request;
  return response.data.data;
}

export async function fetchTrueExamStats(params?: {
  keyword?: string;
  paperId?: number;
  status?: TrueExamTaskStatus;
  scopeName?: string;
  direction?: string;
  paperYear?: string;
}) {
  return unwrap<TrueExamStats>(apiClient.get("/api/admin/true-exams/stats", { params }));
}

export async function fetchTrueExamTaskDetail(id: number) {
  return unwrap<TrueExamTask>(apiClient.get(`/api/admin/true-exams/tasks/${id}`));
}

export async function fetchTrueExamSubmissions(
  taskId: number,
  params: {
    keyword?: string;
    answerStatus?: string;
    resultStatus?: string;
    syncStatus?: string;
    page: number;
    pageSize: number;
  },
) {
  return unwrap<{ items: TrueExamSubmission[]; page: number; pageSize: number; total: number }>(
    apiClient.get(`/api/admin/true-exams/tasks/${taskId}/submissions`, { params }),
  );
}

export async function fetchTrueExamSubmissionDetail(taskId: number, submissionId: string) {
  return unwrap<TrueExamSubmissionDetail>(
    apiClient.get(`/api/admin/true-exams/tasks/${taskId}/submissions/${encodeURIComponent(submissionId)}`),
  );
}

export async function exportTrueExamSubmissions(taskId: number, params?: {
  keyword?: string;
  answerStatus?: string;
  resultStatus?: string;
  syncStatus?: string;
}) {
  return unwrap<{ items: TrueExamSubmission[]; total: number }>(
    apiClient.get(`/api/admin/true-exams/tasks/${taskId}/submissions/export`, { params }),
  );
}

export async function fetchTrueExamTasks(params: {
  keyword?: string;
  paperId?: number;
  status?: TrueExamTaskStatus;
  scopeName?: string;
  direction?: string;
  paperYear?: string;
  page: number;
  pageSize: number;
}) {
  return unwrap<TrueExamTaskListResponse>(apiClient.get("/api/admin/true-exams/tasks", { params }));
}

export async function exportTrueExamTasks(params?: {
  keyword?: string;
  paperId?: number;
  status?: TrueExamTaskStatus;
  scopeName?: string;
  paperYear?: string;
  direction?: string;
}) {
  return unwrap<{ items: TrueExamTask[]; total: number }>(
    apiClient.get("/api/admin/true-exams/tasks/export", { params }),
  );
}

export async function createTrueExamTask(payload: TrueExamTaskPayload) {
  return unwrap<TrueExamTask>(apiClient.post("/api/admin/true-exams/tasks", payload));
}

export async function updateTrueExamTask(id: number, payload: TrueExamTaskPayload) {
  return unwrap<TrueExamTask>(apiClient.put(`/api/admin/true-exams/tasks/${id}`, payload));
}

export async function deleteTrueExamTask(id: number) {
  return unwrap<{ deleted: boolean }>(apiClient.delete(`/api/admin/true-exams/tasks/${id}`));
}
