import { apiClient } from "./client";

type ApiResponse<T> = {
  code: string;
  message: string;
  data: T;
  requestId: string;
  timestamp: string;
};

export type CommonStatus = "ACTIVE" | "DISABLED";
export type ScheduleStatus = "PENDING" | "CONFIRMED" | "COMPLETED" | "CANCELLED";
export type ScheduleCourseType = "OFFLINE" | "LIVE" | "ONE_TO_ONE";

export type EducationSiteItem = {
  id: number;
  siteCode: string;
  siteName: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: CommonStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationSitePayload = {
  siteCode: string;
  siteName: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: CommonStatus;
  remark?: string;
};

export type EducationSiteOption = {
  id: number;
  siteCode: string;
  siteName: string;
};

export type EducationScheduleItem = {
  id: number;
  courseName: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  siteId?: number;
  siteName?: string;
  startTime: string;
  endTime: string;
  capacity?: number;
  bookedCount: number;
  status: ScheduleStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationSchedulePayload = {
  courseName: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  siteId?: number;
  startTime: string;
  endTime: string;
  capacity?: number;
  bookedCount: number;
  status: ScheduleStatus;
  remark?: string;
};

export type TeacherType = "FULL_TIME" | "PART_TIME";

export type EducationTeacherSite = {
  siteId: number;
  siteName: string;
};

export type EducationTeacherItem = {
  id: number;
  teacherName: string;
  teacherType: TeacherType;
  userId?: number;
  phone?: string;
  avatarUrl?: string;
  subjects: string[];
  sites: EducationTeacherSite[];
  siteIds: number[];
  courseCount: number;
  studentCount: number;
  rating?: number;
  status: CommonStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationTeacherPayload = {
  teacherName: string;
  teacherType: TeacherType;
  userId?: number;
  phone?: string;
  avatarUrl?: string;
  subjects: string[];
  siteIds: number[];
  studentCount: number;
  rating?: number;
  status: CommonStatus;
  remark?: string;
};

export type ListResponse<T> = {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
};

export type ScheduleStats = {
  todayCount: number;
  totalCount: number;
  pendingCount: number;
  activeSiteCount: number;
};

export type TeacherStats = {
  totalCount: number;
  fullTimeCount: number;
  partTimeCount: number;
  averageRating: number;
};

export type TeacherSystemUserOption = {
  id: number;
  realName: string;
  username: string;
  avatar?: string;
  phone?: string;
  email?: string;
  departmentId?: number;
  departmentName?: string;
  postId?: number;
  postName?: string;
  status: string;
};

export type SiteQuery = {
  keyword?: string;
  status?: CommonStatus;
  page?: number;
  pageSize?: number;
};

export type ScheduleQuery = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  status?: ScheduleStatus;
  startDate?: string;
  endDate?: string;
  page?: number;
  pageSize?: number;
};

export type TeacherQuery = {
  keyword?: string;
  teacherType?: TeacherType;
  subject?: string;
  siteId?: number;
  status?: CommonStatus;
  page?: number;
  pageSize?: number;
};

export async function fetchEducationSites(params: SiteQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationSiteItem>>>(
    "/api/admin/education/sites",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationSiteOptions(params?: { keyword?: string }) {
  const response = await apiClient.get<ApiResponse<EducationSiteOption[]>>(
    "/api/admin/education/sites/options",
    { params },
  );
  return response.data.data;
}

export async function createEducationSite(payload: EducationSitePayload) {
  const response = await apiClient.post<ApiResponse<EducationSiteItem>>(
    "/api/admin/education/sites",
    payload,
  );
  return response.data.data;
}

export async function updateEducationSite(id: number, payload: EducationSitePayload) {
  const response = await apiClient.put<ApiResponse<EducationSiteItem>>(
    `/api/admin/education/sites/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEducationSite(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/education/sites/${id}`,
  );
  return response.data.data;
}

export async function fetchEducationSchedules(params: ScheduleQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationScheduleItem>>>(
    "/api/admin/education/schedules",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationScheduleStats() {
  const response = await apiClient.get<ApiResponse<ScheduleStats>>(
    "/api/admin/education/schedules/stats",
  );
  return response.data.data;
}

export async function createEducationSchedule(payload: EducationSchedulePayload) {
  const response = await apiClient.post<ApiResponse<EducationScheduleItem>>(
    "/api/admin/education/schedules",
    payload,
  );
  return response.data.data;
}

export async function updateEducationSchedule(id: number, payload: EducationSchedulePayload) {
  const response = await apiClient.put<ApiResponse<EducationScheduleItem>>(
    `/api/admin/education/schedules/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEducationSchedule(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/education/schedules/${id}`,
  );
  return response.data.data;
}

export async function fetchEducationTeachers(params: TeacherQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<EducationTeacherItem>>>(
    "/api/admin/education/teachers",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationTeacherStats() {
  const response = await apiClient.get<ApiResponse<TeacherStats>>(
    "/api/admin/education/teachers/stats",
  );
  return response.data.data;
}

export async function fetchEducationTeacherSystemUsers(params: { keyword?: string; page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<ListResponse<TeacherSystemUserOption>>>(
    "/api/admin/education/teachers/system-users",
    { params },
  );
  return response.data.data;
}

export async function createEducationTeacher(payload: EducationTeacherPayload) {
  const response = await apiClient.post<ApiResponse<EducationTeacherItem>>(
    "/api/admin/education/teachers",
    payload,
  );
  return response.data.data;
}

export async function updateEducationTeacher(id: number, payload: EducationTeacherPayload) {
  const response = await apiClient.put<ApiResponse<EducationTeacherItem>>(
    `/api/admin/education/teachers/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteEducationTeacher(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/education/teachers/${id}`,
  );
  return response.data.data;
}
