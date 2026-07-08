import { apiRequest, type ApiEnvelope } from "@/api/client";
import { getStorageText, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY } from "@/utils/platform";

export type StudentCourseLesson = {
  id: number;
  courseId: number;
  chapterId: number;
  lessonTitle: string;
  coverUrl?: string | null;
  content?: string | null;
  durationSeconds: number;
  durationMinutes: number;
  videoUrl?: string | null;
  attachments?: unknown;
  isFree: boolean;
  progressSeconds: number;
  maxProgressSeconds: number;
  studyTimeSeconds: number;
  isCompleteWatch: boolean;
  lastStudiedAt?: string | null;
};

export type StudentCourse = {
  id: number;
  courseName: string;
  categoryName: string;
  courseType: string;
  coverUrl?: string | null;
  teacherName: string;
  lessonCount: number;
  studentCount: number;
  intro?: string | null;
  status: string;
  progress: {
    totalLessons: number;
    studiedLessons: number;
    completeLessons: number;
    studySeconds: number;
    studyHours: number;
    progressPercent: number;
  };
};

export type StudentCourseOverview = {
  student: { id: number; studentName: string; phone: string; studentNo: string };
  displayName: string;
  selectedArchive: { id: number; productName: string; certificateName?: string | null; expireAt?: string | null } | null;
  rights: { hasOnlineCourseSku: boolean; hasBoundCourseResources: boolean; emptyReason?: string | null };
  courses: StudentCourse[];
  currentCourse: StudentCourse | null;
  currentLesson: StudentCourseLesson | null;
  stats: {
    totalCourses: number;
    totalLessons: number;
    studiedLessons: number;
    studyHours: number;
    progressPercent: number;
  };
};

export type StudentCourseDetail = {
  course: StudentCourse;
  chapters: Array<{
    chapterId: number;
    chapterName: string;
    description?: string | null;
    lessons: StudentCourseLesson[];
  }>;
  progress: StudentCourse["progress"];
};

export type StudentLessonProgressPayload = {
  progressSeconds: number;
  maxProgressSeconds: number;
  studyTimeSeconds: number;
  isCompleteWatch: boolean;
};

function selectedOrderQuery() {
  const orderId = getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
  return orderId ? `?orderId=${encodeURIComponent(orderId)}` : "";
}

/** Fetch the current student's authorized course overview. */
export async function fetchStudentCourseOverview() {
  const response = await apiRequest<ApiEnvelope<StudentCourseOverview>>({ url: `/api/student/courses/overview${selectedOrderQuery()}` });
  return response.data;
}

/** Fetch one authorized course detail for the current student. */
export async function fetchStudentCourseDetail(courseId: number) {
  const response = await apiRequest<ApiEnvelope<StudentCourseDetail>>({ url: `/api/student/courses/${courseId}${selectedOrderQuery()}` });
  return response.data;
}

/** Save progress for one authorized lesson. */
export async function saveStudentLessonProgress(lessonId: number, payload: StudentLessonProgressPayload) {
  const response = await apiRequest<ApiEnvelope<StudentCourseLesson>>({
    url: `/api/student/courses/lessons/${lessonId}/progress${selectedOrderQuery()}`,
    method: "POST",
    data: payload,
  });
  return response.data;
}
