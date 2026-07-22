import { apiClient } from "./client";

type ApiResponse<T> = { data: T };
export type PageResult<T> = { items: T[]; total: number; page: number; pageSize: number };
export type Entity = Record<string, unknown> & { id: number; status?: string; createdAt?: string; updatedAt?: string };

async function unwrap<T>(request: Promise<{ data: ApiResponse<T> }>) {
  return (await request).data.data;
}

export const newQuestionBankApi = {
  list: <T extends Entity>(resource: string, params?: Record<string, unknown>) => unwrap<PageResult<T>>(apiClient.get(`/api/admin/new-question-bank/${resource}`, { params })),
  getBank: (id: number) => unwrap<Entity>(apiClient.get(`/api/admin/new-question-bank/banks/${id}`)),
  listRules: (params?: Record<string, unknown>) => unwrap<PageResult<Entity>>(apiClient.get("/api/admin/new-question-bank/rules", { params })),
  getQuestion: (id: number) => unwrap<Entity>(apiClient.get(`/api/admin/new-question-bank/questions/${id}`)),
  create: <T extends Entity>(resource: string, payload: Record<string, unknown>) => unwrap<T>(apiClient.post(`/api/admin/new-question-bank/${resource}`, payload)),
  update: <T extends Entity>(resource: string, id: number, payload: Record<string, unknown>) => unwrap<T>(apiClient.put(`/api/admin/new-question-bank/${resource}/${id}`, payload)),
  remove: (resource: string, id: number) => unwrap<{ deleted: boolean }>(apiClient.delete(`/api/admin/new-question-bank/${resource}/${id}`)),
};
