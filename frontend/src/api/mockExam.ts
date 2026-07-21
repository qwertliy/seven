import { apiClient } from "./client";

type ApiResponse<T> = {
  data: T;
};

export type MockExamStudent = {
  id: number;
  name: string;
  studentNo: string;
  seat: string;
  status: "SCORING" | "LOW_CONFIDENCE" | "FORBIDDEN_HIT" | "COMPLETED" | "WAITING";
  summary: string;
};

export type MockExamQuestion = {
  title: string;
  shortTitle: string;
  sceneTitle: string;
  description: string;
};

export type MockExamChecklistItem = {
  id: string;
  title: string;
  score: number;
  tags: string[];
  hint: string;
  evidence: string;
};

export type MockExamRiskItem = {
  id: string;
  title: string;
  level: string;
  effect: string;
  judgement: string;
};

export type MockExamPadWorkbench = {
  task: {
    taskName: string;
    className: string;
    questionCode: string;
    teacherName: string;
    remainingSeconds: number;
    syncedAt: string;
  };
  students: MockExamStudent[];
  questions: MockExamQuestion[];
  requirement: string;
  checklist: MockExamChecklistItem[];
  risks: MockExamRiskItem[];
  transcript: string;
  aiReview: string;
  defaultTeacherComment: string;
};

export type MockExamPadScorePayload = {
  studentId: number;
  questionIndex: number;
  teacherScore: number;
  teacherComment: string;
  checklistResults: Record<string, "HIT" | "MISS" | "ERROR">;
  riskResults: Record<string, "SAFE" | "ERROR">;
};

function unwrap<T>(request: Promise<{ data: ApiResponse<T> }>) {
  return request.then((response) => response.data.data);
}

/** Load the teacher PAD mock-exam workbench. */
export function fetchMockExamPadWorkbench() {
  return unwrap<MockExamPadWorkbench>(apiClient.get("/api/admin/mock-exams/teacher-pad/workbench"));
}

/** Load the student PAD exam workspace for the current mock-exam task. */
export function fetchMockExamStudentPadWorkbench() {
  return unwrap<MockExamPadWorkbench>(apiClient.get("/api/admin/mock-exams/student-pad/workbench"));
}

/** Save a teacher-confirmed score for one mock-exam question. */
export function saveMockExamPadScore(payload: MockExamPadScorePayload) {
  return unwrap<{ saved: boolean }>(apiClient.post("/api/admin/mock-exams/teacher-pad/scores", payload));
}

