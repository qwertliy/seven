import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type StatusValue = "ACTIVE" | "DISABLED";

export type QuestionType = "SINGLE" | "MULTIPLE" | "JUDGE" | "ANSWER";

export type QuestionBankItem = {
  id: number;
  bankCode: string;
  bankName: string;
  bankType: string;
  certificateIds?: number[];
  certificateNames?: string[];
  status: StatusValue;
  subjectCount: number;
  chapterCount: number;
  questionCount: number;
  sprintQuestionCount: number;
  examEnabledQuestionCount: number;
  legacyWordClassId?: number;
  legacyCardLevelClassId?: number;
  legacyWordDirectionClassId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type QuestionBankSubjectItem = {
  id: number;
  bankId: number;
  subjectName: string;
  sort: number;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type QuestionBankChapterItem = {
  id: number;
  bankId: number;
  subjectId: number;
  chapterName: string;
  sort: number;
  isTry: boolean;
  isSprint: boolean;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type QuestionOptionItem = {
  id: number;
  questionId: number;
  optionKey?: string;
  optionContent: string;
  coverUrl?: string;
  sort: number;
  isCorrect: boolean;
  legacyId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type QuestionItem = {
  id: number;
  bankId: number;
  subjectId: number;
  chapterId: number;
  questionType: QuestionType;
  title: string;
  coverUrl?: string;
  score?: number;
  correctAnswer?: string;
  analysis?: string;
  difficulty?: number;
  isSprint: boolean;
  isExamEnabled: boolean;
  practiceCount?: number;
  correctRate?: number;
  status: StatusValue;
  legacyId?: number;
  legacyPayload?: Record<string, unknown>;
  remark?: string;
  options: QuestionOptionItem[];
  createdAt?: string;
  updatedAt?: string;
};

export type ExamPaperRuleItem = {
  id: number;
  ruleName: string;
  bankId: number;
  bankName?: string;
  certificateId?: number;
  certificateName?: string;
  judgeNum: number;
  judgeScore: number;
  singleNum: number;
  singleScore: number;
  multipleNum: number;
  multipleScore: number;
  answerNum: number;
  answerScore: number;
  passScore: number;
  totalScore: number;
  examDurationSeconds: number;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ExamPaperQuestionItem = {
  id: number;
  paperId: number;
  questionId: number;
  questionType: QuestionType;
  score: number;
  sort: number;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type ExamPaperItem = {
  id: number;
  paperName: string;
  paperType: "FIXED" | "RANDOM_SNAPSHOT";
  ruleId?: number;
  bankId: number;
  bankName?: string;
  paperYear?: number;
  paperBatch?: string;
  sourceFile?: string;
  sourcePages?: number;
  paperVersion?: string;
  validationStatus?: "PASSED" | "WARNING" | "PENDING";
  validationSummary?: string;
  originalOrderLocked?: boolean;
  totalScore: number;
  passScore: number;
  examDurationSeconds: number;
  status: "DRAFT" | "ACTIVE" | "DISABLED";
  legacyId?: number;
  legacyPayload?: Record<string, unknown>;
  remark?: string;
  questions: ExamPaperQuestionItem[];
  createdAt?: string;
  updatedAt?: string;
};

export type QuestionBankTreeItem = QuestionBankItem & {
  subjects: Array<QuestionBankSubjectItem & { chapters: QuestionBankChapterItem[] }>;
};

export type PagedResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

export type QuestionBankQuery = {
  keyword?: string;
  bankType?: string;
  status?: StatusValue;
  certificateId?: number;
  updatedAfter?: string;
  updatedBefore?: string;
  page?: number;
  pageSize?: number;
};

export type QuestionQuery = {
  keyword?: string;
  bankId?: number;
  subjectId?: number;
  chapterId?: number;
  questionType?: QuestionType;
  status?: StatusValue;
  isSprint?: boolean;
  isExamEnabled?: boolean;
  page?: number;
  pageSize?: number;
};

export type QuestionBankPayload = {
  bankCode: string;
  bankName: string;
  bankType: string;
  certificateIds?: number[];
  status: StatusValue;
  legacyWordClassId?: number;
  legacyCardLevelClassId?: number;
  legacyWordDirectionClassId?: number;
  legacyPayload?: Record<string, unknown>;
  remark?: string;
};

export async function updateQuestionBankStatus(id: number, status: StatusValue) {
  return unwrap<QuestionBankItem>(
    apiClient.put(`/api/admin/question-banks/${id}/status`, { status }),
  );
}

export type QuestionBankSubjectPayload = {
  subjectName: string;
  sort?: number;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
};

export type QuestionBankChapterPayload = {
  subjectId: number;
  chapterName: string;
  sort?: number;
  isTry?: boolean;
  isSprint?: boolean;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
};

export type QuestionOptionPayload = {
  optionKey?: string;
  optionContent: string;
  coverUrl?: string;
  sort?: number;
  isCorrect?: boolean;
  legacyId?: number;
  remark?: string;
};

export type QuestionPayload = {
  bankId: number;
  subjectId: number;
  chapterId: number;
  questionType: QuestionType;
  title: string;
  coverUrl?: string;
  score?: number;
  correctAnswer?: string;
  analysis?: string;
  difficulty?: number;
  isSprint?: boolean;
  isExamEnabled?: boolean;
  status: StatusValue;
  legacyId?: number;
  legacyPayload?: Record<string, unknown>;
  remark?: string;
  options?: QuestionOptionPayload[];
};

export type ExamPaperRulePayload = {
  ruleName: string;
  bankId: number;
  certificateId?: number;
  judgeNum?: number;
  judgeScore?: number;
  singleNum?: number;
  singleScore?: number;
  multipleNum?: number;
  multipleScore?: number;
  answerNum?: number;
  answerScore?: number;
  passScore?: number;
  totalScore?: number;
  examDurationSeconds?: number;
  status: StatusValue;
  legacyId?: number;
  remark?: string;
};

export type ExamPaperQuestionPayload = {
  questionId: number;
  questionType: QuestionType;
  score?: number;
  sort?: number;
  remark?: string;
};

export type ExamPaperPayload = {
  paperName: string;
  paperType: "FIXED";
  ruleId?: number;
  bankId: number;
  totalScore?: number;
  passScore?: number;
  examDurationSeconds?: number;
  status: "DRAFT" | "ACTIVE" | "DISABLED";
  legacyId?: number;
  legacyPayload?: Record<string, unknown>;
  remark?: string;
  questions?: ExamPaperQuestionPayload[];
};

async function unwrap<T>(promise: Promise<{ data: ApiResponse<T> }>) {
  const response = await promise;
  return response.data.data;
}

export async function fetchQuestionBanks(params?: QuestionBankQuery) {
  return unwrap<PagedResponse<QuestionBankItem>>(
    apiClient.get("/api/admin/question-banks", { params }),
  );
}

export async function fetchQuestionBankDetail(id: number) {
  return unwrap<QuestionBankItem & { subjects?: unknown[] }>(
    apiClient.get(`/api/admin/question-banks/${id}`),
  );
}

export async function fetchQuestionBankTree() {
  return unwrap<QuestionBankTreeItem[]>(
    apiClient.get("/api/admin/question-banks/tree"),
  );
}

export async function createQuestionBank(payload: QuestionBankPayload) {
  return unwrap<QuestionBankItem>(
    apiClient.post("/api/admin/question-banks", payload),
  );
}

export async function updateQuestionBank(id: number, payload: QuestionBankPayload) {
  return unwrap<QuestionBankItem>(
    apiClient.put(`/api/admin/question-banks/${id}`, payload),
  );
}

export async function deleteQuestionBank(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/question-banks/${id}`),
  );
}

export async function fetchQuestionBankSubjects(bankId: number) {
  return unwrap<QuestionBankSubjectItem[]>(
    apiClient.get(`/api/admin/question-banks/${bankId}/subjects`),
  );
}

export async function createQuestionBankSubject(bankId: number, payload: QuestionBankSubjectPayload) {
  return unwrap<QuestionBankSubjectItem>(
    apiClient.post(`/api/admin/question-banks/${bankId}/subjects`, payload),
  );
}

export async function updateQuestionBankSubject(id: number, payload: QuestionBankSubjectPayload) {
  return unwrap<QuestionBankSubjectItem>(
    apiClient.put(`/api/admin/question-bank-subjects/${id}`, payload),
  );
}

export async function deleteQuestionBankSubject(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/question-bank-subjects/${id}`),
  );
}

export async function fetchQuestionBankChapters(subjectId: number) {
  return unwrap<QuestionBankChapterItem[]>(
    apiClient.get(`/api/admin/question-bank-subjects/${subjectId}/chapters`),
  );
}

export async function createQuestionBankChapter(bankId: number, payload: QuestionBankChapterPayload) {
  return unwrap<QuestionBankChapterItem>(
    apiClient.post(`/api/admin/question-banks/${bankId}/chapters`, payload),
  );
}

export async function updateQuestionBankChapter(id: number, payload: QuestionBankChapterPayload) {
  return unwrap<QuestionBankChapterItem>(
    apiClient.put(`/api/admin/question-bank-chapters/${id}`, payload),
  );
}

export async function deleteQuestionBankChapter(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/question-bank-chapters/${id}`),
  );
}

export async function fetchQuestions(params?: QuestionQuery) {
  return unwrap<PagedResponse<QuestionItem>>(
    apiClient.get("/api/admin/questions", { params }),
  );
}

export async function fetchQuestionDetail(id: number) {
  return unwrap<QuestionItem>(
    apiClient.get(`/api/admin/questions/${id}`),
  );
}

export async function createQuestion(payload: QuestionPayload) {
  return unwrap<QuestionItem>(apiClient.post("/api/admin/questions", payload));
}

export async function updateQuestion(id: number, payload: QuestionPayload) {
  return unwrap<QuestionItem>(apiClient.put(`/api/admin/questions/${id}`, payload));
}

export async function deleteQuestion(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/questions/${id}`),
  );
}

export async function fetchExamPaperRules(params?: {
  keyword?: string;
  status?: StatusValue;
  certificateId?: number;
  page?: number;
  pageSize?: number;
}) {
  return unwrap<PagedResponse<ExamPaperRuleItem>>(
    apiClient.get("/api/admin/exam-paper-rules", { params }),
  );
}

export async function createExamPaperRule(payload: ExamPaperRulePayload) {
  return unwrap<ExamPaperRuleItem>(
    apiClient.post("/api/admin/exam-paper-rules", payload),
  );
}

export async function updateExamPaperRule(id: number, payload: ExamPaperRulePayload) {
  return unwrap<ExamPaperRuleItem>(
    apiClient.put(`/api/admin/exam-paper-rules/${id}`, payload),
  );
}

export async function deleteExamPaperRule(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/exam-paper-rules/${id}`),
  );
}

export async function fetchExamPapers(params?: {
  keyword?: string;
  bankId?: number;
  status?: "DRAFT" | "ACTIVE" | "DISABLED";
  paperType?: "FIXED";
  paperYear?: string;
  direction?: string;
  validationStatus?: "PASSED" | "WARNING" | "PENDING";
  page?: number;
  pageSize?: number;
}) {
  return unwrap<PagedResponse<ExamPaperItem>>(
    apiClient.get("/api/admin/exam-papers", { params }),
  );
}

export type ExamPaperStats = {
  total: number;
  active: number;
  pending: number;
  linked: number;
};

export async function fetchExamPaperStats(params?: {
  keyword?: string;
  bankId?: number;
  status?: "DRAFT" | "ACTIVE" | "DISABLED";
  paperType?: "FIXED";
  paperYear?: string;
  direction?: string;
  validationStatus?: "PASSED" | "WARNING" | "PENDING";
}) {
  return unwrap<ExamPaperStats>(
    apiClient.get("/api/admin/exam-papers/stats", { params }),
  );
}

export async function exportExamPapers(params?: {
  keyword?: string;
  status?: "DRAFT" | "ACTIVE" | "DISABLED";
  paperYear?: string;
  direction?: string;
  validationStatus?: "PASSED" | "WARNING" | "PENDING";
}) {
  return unwrap<{ items: ExamPaperItem[]; total: number }>(
    apiClient.get("/api/admin/exam-papers/export", { params }),
  );
}

export async function fetchExamPaperDetail(id: number) {
  return unwrap<ExamPaperItem>(
    apiClient.get(`/api/admin/exam-papers/${id}`),
  );
}

export async function createExamPaper(payload: ExamPaperPayload) {
  return unwrap<ExamPaperItem>(apiClient.post("/api/admin/exam-papers", payload));
}

export async function updateExamPaper(id: number, payload: ExamPaperPayload) {
  return unwrap<ExamPaperItem>(apiClient.put(`/api/admin/exam-papers/${id}`, payload));
}

export async function validateExamPaper(id: number) {
  return unwrap<ExamPaperItem>(apiClient.post(`/api/admin/exam-papers/${id}/validate`));
}

export async function deleteExamPaper(id: number) {
  return unwrap<{ deleted: boolean }>(
    apiClient.delete(`/api/admin/exam-papers/${id}`),
  );
}
