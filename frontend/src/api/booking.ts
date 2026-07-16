import { apiClient } from "./client";
import type { OperationLogListResponse } from "./operationLogs";
import { sanitizeFileAssetsForSubmit, type FileAsset } from "./storage";
import type { StudentListItem, StudentStatus } from "./students";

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
  companyId?: number;
  companyName?: string;
  siteCode: string;
  siteName: string;
  siteType?: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: CommonStatus;
  isDefault?: boolean;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationSitePayload = {
  companyId?: number;
  siteCode?: string;
  siteName: string;
  siteType?: string;
  contactPerson?: string;
  contactPhone?: string;
  address?: string;
  capacity?: number;
  sort: number;
  status: CommonStatus;
  isDefault?: boolean;
  remark?: string;
};

export type EducationSiteOption = {
  id: number;
  companyId?: number;
  companyName?: string;
  siteCode: string;
  siteName: string;
  isDefault?: boolean;
};

export type EducationScheduleItem = {
  id: number;
  courseName: string;
  certificateShortName?: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  teacherIds?: number[];
  teacherNames?: string[];
  siteId?: number;
  siteName?: string;
  startTime: string;
  endTime: string;
  morningSignStartTime: string;
  morningSignEndTime: string;
  afternoonSignStartTime: string;
  afternoonSignEndTime: string;
  capacity?: number;
  bookedCount: number;
  status: ScheduleStatus;
  paperSignSheetFiles?: FileAsset[];
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type TeachingPlanStudentAttendanceStatus = "PENDING" | "ATTENDED" | "ABSENT" | "LEAVE";

export type TeachingPlanStudent = {
  id: number;
  scheduleId: number;
  studentId: number;
  studentName: string;
  phone?: string;
  idCardNo?: string;
  studentNo?: string;
  productName?: string;
  classId?: number;
  className?: string;
  academicTeacherId?: number;
  academicTeacherName?: string;
  attendanceStatus: TeachingPlanStudentAttendanceStatus;
  morningSignTime?: string;
  afternoonSignTime?: string;
  signSource?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type TeachingPlanPrintStudent = TeachingPlanStudent & {
  professionalType?: string;
  academicTeacherName?: string;
  latestPracticeExam?: string;
  lessonCount?: number;
};

export type TeachingPlanItem = EducationScheduleItem & {
  pulledCount: number;
  attendedCount: number;
  attendanceRate: number;
  signQRCodeUrl?: string;
  signUrl?: string;
};

export type TeachingPlanCategory = "UPCOMING" | "ARCHIVED";

export type TeachingPlanDetail = TeachingPlanItem & {
  students: TeachingPlanStudent[];
  printStudents?: TeachingPlanPrintStudent[];
};

export type TeachingPlanStudentImportRowPayload = {
  rowNo: number;
  studentName?: string;
  idCardNo?: string;
  studentNo?: string;
  certificateInfo?: string;
};

export type TeachingPlanStudentImportResultRow = TeachingPlanStudentImportRowPayload & {
  status: "SUCCESS" | "SKIPPED" | "FAILED";
  message: string;
  studentId?: number;
  scheduleStudentId?: number;
};

export type TeachingPlanStudentImportResult = {
  total: number;
  successCount: number;
  skippedCount: number;
  failedCount: number;
  items: TeachingPlanStudentImportResultRow[];
  detail: TeachingPlanDetail;
};

export type EducationCheckinRecord = TeachingPlanStudent & {
  recordNo: string;
  courseName: string;
  certificateShortName?: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  teacherIds?: number[];
  teacherNames?: string[];
  siteId?: number;
  siteName?: string;
  startTime: string;
  endTime: string;
  scheduleStatus: ScheduleStatus;
};

export type EducationCheckinStats = {
  recordCount: number;
  attendedCount: number;
  qrcodeCount: number;
  manualCount: number;
};

export type BookingRecordStatus = "PENDING" | "CONFIRMED" | "COMPLETED" | "CANCELLED";

export type EducationBookingRescheduleSnapshot = {
  before?: {
    scheduleId?: number;
    courseName?: string;
    certificateShortName?: string;
    courseType?: ScheduleCourseType;
    teacherId?: number;
    teacherName?: string;
    teacherIds?: number[];
    teacherNames?: string[];
    siteId?: number;
    siteName?: string;
    startTime?: string;
    endTime?: string;
    capacityStatus?: string;
    siteStatus?: string;
  };
  targetScheduleId?: number;
  rescheduledAt?: string;
  handleRemark?: string;
};

export type EducationBookingRecord = {
  id: number;
  scheduleId: number;
  studentId?: number;
  studentName: string;
  phone?: string;
  studentNo?: string;
  courseName: string;
  certificateShortName?: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  teacherIds?: number[];
  teacherNames?: string[];
  siteId?: number;
  siteName?: string;
  startTime: string;
  endTime: string;
  status: BookingRecordStatus;
  entitlementStatus?: string;
  capacityStatus?: string;
  siteStatus?: string;
  submittedAt: string;
  confirmedAt?: string;
  canceledAt?: string;
  handledBy?: number;
  handledAt?: string;
  rescheduleNoticeSentAt?: string;
  rescheduleSnapshot?: EducationBookingRescheduleSnapshot;
  handleRemark?: string;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type EducationBookingStats = {
  todayCount: number;
  pendingCount: number;
  confirmedCount: number;
  completedCount: number;
  cancelledCount: number;
};

export type EducationBookingListResponse = ListResponse<EducationBookingRecord> & {
  stats: EducationBookingStats;
};

export type EducationBookingStudentOption = {
  id: number;
  studentNo: string;
  studentName: string;
  phone?: string;
};

export type EducationCheckinListResponse = ListResponse<EducationCheckinRecord> & {
  stats: EducationCheckinStats;
};

export type PublicScheduleSigning = {
  id: number;
  courseName: string;
  certificateShortName?: string;
  courseType: ScheduleCourseType;
  teacherName?: string;
  teacherNames?: string[];
  siteName?: string;
  startTime: string;
  endTime: string;
  morningSignStartTime: string;
  morningSignEndTime: string;
  afternoonSignStartTime: string;
  afternoonSignEndTime: string;
  status: ScheduleStatus;
};

export type PublicScheduleSignResult = {
  success: boolean;
  message: string;
  studentIndex?: number;
  studentName?: string;
  professionalType?: string;
  signedAt?: string;
  schedule: PublicScheduleSigning;
};

export type TeachingPlanAttendancePayload = {
  attendanceStatus: TeachingPlanStudentAttendanceStatus;
  morningSignTime?: string | null;
  afternoonSignTime?: string | null;
  remark?: string;
};

export type EducationSchedulePayload = {
  courseName: string;
  certificateShortName: string;
  courseType: ScheduleCourseType;
  teacherId?: number;
  teacherName?: string;
  teacherIds?: number[];
  teacherNames?: string[];
  siteId: number;
  startTime: string;
  endTime: string;
  morningSignStartTime: string;
  morningSignEndTime: string;
  afternoonSignStartTime: string;
  afternoonSignEndTime: string;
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

export type EducationScheduleConfirmResult = {
  confirmedCount: number;
  scheduleIds: number[];
};

export type EducationScheduleResetPendingResult = {
  resetCount: number;
  scheduleIds: number[];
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

export type AutoScheduleTimeSlot = {
  startTime: string;
  endTime: string;
};

export type AutoScheduleExcludeDate = {
  date: string;
  reason?: string;
};

export type AutoScheduleRuleSite = {
  siteId: number;
  siteName: string;
};

export type AutoScheduleRuleTeacher = {
  teacherId: number;
  teacherName: string;
  userId?: number;
};

export type AutoScheduleRuleItem = {
  id: number;
  ruleCode: string;
  ruleName: string;
  courseName: string;
  certificateShortName?: string;
  courseType: ScheduleCourseType;
  sites: AutoScheduleRuleSite[];
  siteIds: number[];
  teachers: AutoScheduleRuleTeacher[];
  teacherIds: number[];
  scheduleTimeSlots: AutoScheduleTimeSlot[];
  includeWeekends: boolean;
  includeHolidays: boolean;
  holidayDates: string[];
  excludeDates: AutoScheduleExcludeDate[];
  capacity?: number;
  status: CommonStatus;
  remark?: string;
  createdAt?: string;
  updatedAt?: string;
};

export type AutoScheduleRulePayload = {
  ruleCode: string;
  ruleName: string;
  courseName: string;
  certificateShortName: string;
  courseType: ScheduleCourseType;
  siteIds: number[];
  teacherIds: number[];
  scheduleTimeSlots: AutoScheduleTimeSlot[];
  includeWeekends: boolean;
  includeHolidays: boolean;
  holidayDates: string[];
  excludeDates: AutoScheduleExcludeDate[];
  capacity?: number;
  status: CommonStatus;
  remark?: string;
};

export type AutoScheduleGeneratePayload = {
  ruleId: number;
  siteIds?: number[];
  dateRange: string[];
  includeWeekends?: boolean;
  includeHolidays?: boolean;
  excludeDates?: string[];
  overwriteExisting?: boolean;
};

export type AutoScheduleGenerateResult = {
  createdCount: number;
  skippedCount: number;
  createdScheduleIds: number[];
  skipped: Array<{ date: string; siteId?: number; reason: string }>;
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
  planCategory?: TeachingPlanCategory;
  page?: number;
  pageSize?: number;
};

export type CheckinRecordQuery = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  signSource?: string;
  startDate?: string;
  endDate?: string;
  page?: number;
  pageSize?: number;
};

export type BookingRecordQuery = {
  keyword?: string;
  courseType?: ScheduleCourseType;
  teacherName?: string;
  siteId?: number;
  status?: BookingRecordStatus;
  startDate?: string;
  endDate?: string;
  submittedStartDate?: string;
  submittedEndDate?: string;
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

export type TeachingPlanEligibleStudentQuery = {
  keyword?: string;
  studentStatus?: StudentStatus;
  page?: number;
  pageSize?: number;
};

export type AutoScheduleRuleQuery = {
  keyword?: string;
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

export async function fetchTeachingPlans(params: ScheduleQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<TeachingPlanItem>>>(
    "/api/admin/education/teaching-plans",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationCheckins(params: CheckinRecordQuery) {
  const response = await apiClient.get<ApiResponse<EducationCheckinListResponse>>(
    "/api/admin/education/checkins",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationBookings(params: BookingRecordQuery) {
  const response = await apiClient.get<ApiResponse<EducationBookingListResponse>>(
    "/api/admin/education/bookings",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationBookingStats() {
  const response = await apiClient.get<ApiResponse<EducationBookingStats>>(
    "/api/admin/education/bookings/stats",
  );
  return response.data.data;
}

export async function fetchEducationBookingStudentOptions(params?: { keyword?: string; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<EducationBookingStudentOption[]>>(
    "/api/admin/education/bookings/student-options",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationBookingScheduleOptions(params?: {
  keyword?: string;
  courseName?: string;
  courseType?: ScheduleCourseType;
  siteId?: number;
  pageSize?: number;
}) {
  const response = await apiClient.get<ApiResponse<EducationScheduleItem[]>>(
    "/api/admin/education/bookings/schedule-options",
    { params },
  );
  return response.data.data;
}

export async function fetchEducationBookingDetail(id: number) {
  const response = await apiClient.get<ApiResponse<EducationBookingRecord>>(
    `/api/admin/education/bookings/${id}`,
  );
  return response.data.data;
}

export async function createEducationBooking(payload: { studentId: number; scheduleId: number; remark?: string }) {
  const response = await apiClient.post<ApiResponse<EducationBookingRecord>>(
    "/api/admin/education/bookings",
    payload,
  );
  return response.data.data;
}

export async function confirmEducationBooking(id: number, handleRemark?: string) {
  const response = await apiClient.post<ApiResponse<EducationBookingRecord>>(
    `/api/admin/education/bookings/${id}/confirm`,
    { handleRemark },
  );
  return response.data.data;
}

export async function cancelEducationBooking(id: number, handleRemark?: string) {
  const response = await apiClient.post<ApiResponse<EducationBookingRecord>>(
    `/api/admin/education/bookings/${id}/cancel`,
    { handleRemark },
  );
  return response.data.data;
}

export async function batchConfirmEducationBookings(bookingIds: number[], handleRemark?: string) {
  const response = await apiClient.post<ApiResponse<{ confirmedCount: number; bookingIds: number[] }>>(
    "/api/admin/education/bookings/batch-confirm",
    { bookingIds, handleRemark },
  );
  return response.data.data;
}

export async function sendEducationBookingRescheduleNotice(id: number, handleRemark?: string, targetScheduleId?: number) {
  const response = await apiClient.post<ApiResponse<EducationBookingRecord>>(
    `/api/admin/education/bookings/${id}/reschedule-notice`,
    { handleRemark, targetScheduleId },
  );
  return response.data.data;
}

export async function fetchTeachingPlanDetail(id: number) {
  const response = await apiClient.get<ApiResponse<TeachingPlanDetail>>(
    `/api/admin/education/teaching-plans/${id}`,
  );
  return response.data.data;
}

export async function fetchTeachingPlanPrintPreview(id: number) {
  const response = await apiClient.get<ApiResponse<TeachingPlanDetail>>(
    `/api/admin/education/teaching-plans/${id}/print-preview`,
  );
  return response.data.data;
}

export async function fetchTeachingPlanOperationLogs(id: number, params?: { page?: number; pageSize?: number }) {
  const response = await apiClient.get<ApiResponse<OperationLogListResponse>>(
    `/api/admin/education/teaching-plans/${id}/operation-logs`,
    { params },
  );
  return response.data.data;
}

export async function fetchTeachingPlanEligibleStudents(id: number, params: TeachingPlanEligibleStudentQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<StudentListItem>>>(
    `/api/admin/education/teaching-plans/${id}/eligible-students`,
    { params },
  );
  return response.data.data;
}

export async function pullTeachingPlanStudents(id: number, studentIds: number[]) {
  const response = await apiClient.post<ApiResponse<TeachingPlanDetail>>(
    `/api/admin/education/teaching-plans/${id}/students`,
    { studentIds },
  );
  return response.data.data;
}

export async function importTeachingPlanStudents(id: number, rows: TeachingPlanStudentImportRowPayload[]) {
  const response = await apiClient.post<ApiResponse<TeachingPlanStudentImportResult>>(
    `/api/admin/education/teaching-plans/${id}/students/import`,
    { rows },
  );
  return response.data.data;
}

export async function removeTeachingPlanStudent(id: number, scheduleStudentId: number) {
  const response = await apiClient.delete<ApiResponse<TeachingPlanDetail>>(
    `/api/admin/education/teaching-plans/${id}/students/${scheduleStudentId}`,
  );
  return response.data.data;
}

export async function updateTeachingPlanStudentAttendance(
  id: number,
  scheduleStudentId: number,
  payload: TeachingPlanAttendancePayload,
) {
  const response = await apiClient.put<ApiResponse<TeachingPlanStudent>>(
    `/api/admin/education/teaching-plans/${id}/students/${scheduleStudentId}/attendance`,
    payload,
  );
  return response.data.data;
}

export async function saveTeachingPlanPaperSheet(id: number, paperSignSheetFiles: FileAsset[]) {
  const response = await apiClient.put<ApiResponse<EducationScheduleItem>>(
    `/api/admin/education/teaching-plans/${id}/paper-sign-sheet`,
    { paperSignSheetFiles: sanitizeFileAssetsForSubmit(paperSignSheetFiles) },
  );
  return response.data.data;
}

export async function fetchPublicScheduleSigning(id: number) {
  const response = await apiClient.get<ApiResponse<PublicScheduleSigning>>(
    `/api/public/education/schedules/${id}/signing`,
  );
  return response.data.data;
}

export async function submitPublicScheduleSigning(id: number, phone: string) {
  const response = await apiClient.post<ApiResponse<PublicScheduleSignResult>>(
    `/api/public/education/schedules/${id}/signing/submit`,
    { phone },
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

export async function confirmEducationSchedules(payload: { scheduleIds: number[] }) {
  const response = await apiClient.post<ApiResponse<EducationScheduleConfirmResult>>(
    "/api/admin/education/schedules/confirm",
    payload,
  );
  return response.data.data;
}

export async function resetAutoGeneratedPendingSchedules(payload: { scheduleIds: number[] }) {
  const response = await apiClient.post<ApiResponse<EducationScheduleResetPendingResult>>(
    "/api/admin/education/schedules/reset-auto-pending",
    payload,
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

export async function fetchAutoScheduleRules(params: AutoScheduleRuleQuery) {
  const response = await apiClient.get<ApiResponse<ListResponse<AutoScheduleRuleItem>>>(
    "/api/admin/education/auto-schedule-rules",
    { params },
  );
  return response.data.data;
}

export async function fetchAutoScheduleRule(id: number) {
  const response = await apiClient.get<ApiResponse<AutoScheduleRuleItem>>(
    `/api/admin/education/auto-schedule-rules/${id}`,
  );
  return response.data.data;
}

export async function createAutoScheduleRule(payload: AutoScheduleRulePayload) {
  const response = await apiClient.post<ApiResponse<AutoScheduleRuleItem>>(
    "/api/admin/education/auto-schedule-rules",
    payload,
  );
  return response.data.data;
}

export async function updateAutoScheduleRule(id: number, payload: AutoScheduleRulePayload) {
  const response = await apiClient.put<ApiResponse<AutoScheduleRuleItem>>(
    `/api/admin/education/auto-schedule-rules/${id}`,
    payload,
  );
  return response.data.data;
}

export async function deleteAutoScheduleRule(id: number) {
  const response = await apiClient.delete<ApiResponse<{ deleted: boolean }>>(
    `/api/admin/education/auto-schedule-rules/${id}`,
  );
  return response.data.data;
}

export async function generateAutoSchedulePlan(payload: AutoScheduleGeneratePayload) {
  const response = await apiClient.post<ApiResponse<AutoScheduleGenerateResult>>(
    "/api/admin/education/auto-schedule-rules/generate",
    payload,
  );
  return response.data.data;
}
