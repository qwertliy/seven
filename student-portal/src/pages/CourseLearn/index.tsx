import { useEffect, useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import {
  fetchStudentCourseDetail,
  fetchStudentCourseOverview,
  saveStudentLessonProgress,
  type StudentCourse,
  type StudentCourseDetail,
  type StudentCourseLesson,
  type StudentCourseOverview,
} from "@/api/course";
import { formatDate } from "@/utils/date";
import { showToast } from "@/utils/platform";

function formatDuration(seconds?: number | null) {
  const value = Number(seconds || 0);
  if (value <= 0) return "时长待更新";
  const minutes = Math.max(1, Math.round(value / 60));
  return `${minutes} 分钟`;
}

/** Render the first-stage student course learning page. */
function CourseLearnPage() {
  const [overview, setOverview] = useState<StudentCourseOverview | null>(null);
  const [detail, setDetail] = useState<StudentCourseDetail | null>(null);
  const [activeCourseId, setActiveCourseId] = useState<number>(0);
  const [activeLessonId, setActiveLessonId] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentCourseOverview()
      .then((data) => {
        if (!mounted) return;
        setOverview(data);
        const courseId = data.currentCourse?.id || data.courses[0]?.id || 0;
        setActiveCourseId(courseId);
        setActiveLessonId(data.currentLesson?.id || 0);
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "课程数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!activeCourseId) {
      setDetail(null);
      return;
    }
    let mounted = true;
    setDetailLoading(true);
    fetchStudentCourseDetail(activeCourseId)
      .then((data) => {
        if (!mounted) return;
        setDetail(data);
        const firstLesson = data.chapters.flatMap((chapter) => chapter.lessons)[0];
        setActiveLessonId((current) => current || firstLesson?.id || 0);
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setToast(err.message || "课程详情加载失败");
        showToast(err.message || "课程详情加载失败");
      })
      .finally(() => {
        if (mounted) setDetailLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [activeCourseId]);

  const lessons = useMemo(() => detail?.chapters.flatMap((chapter) => chapter.lessons) || [], [detail]);
  const activeLesson = lessons.find((item) => item.id === activeLessonId) || lessons[0] || overview?.currentLesson || null;
  const activeCourse = detail?.course || overview?.courses.find((item) => item.id === activeCourseId) || overview?.currentCourse || null;
  const activeLessonIndex = activeLesson ? lessons.findIndex((item) => item.id === activeLesson.id) : -1;

  function selectCourse(course: StudentCourse) {
    setActiveCourseId(course.id);
    setActiveLessonId(0);
  }

  function selectLesson(lesson: StudentCourseLesson) {
    setActiveLessonId(lesson.id);
  }

  async function saveProgress() {
    if (!activeLesson) return;
    try {
      const nextProgress = Math.max(activeLesson.progressSeconds || 0, Math.min(activeLesson.durationSeconds || 60, (activeLesson.progressSeconds || 0) + 60));
      await saveStudentLessonProgress(activeLesson.id, {
        progressSeconds: nextProgress,
        maxProgressSeconds: nextProgress,
        studyTimeSeconds: 60,
        isCompleteWatch: Boolean(activeLesson.durationSeconds && nextProgress >= activeLesson.durationSeconds),
      });
      setToast("学习进度已保存");
      showToast("学习进度已保存");
      const data = await fetchStudentCourseDetail(activeCourseId);
      setDetail(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : "保存学习进度失败";
      setToast(message);
      showToast(message);
    }
  }

  function moveLesson(offset: number) {
    if (activeLessonIndex < 0) return;
    const next = lessons[activeLessonIndex + offset];
    if (next) setActiveLessonId(next.id);
  }

  return (
    <AppPage className="learn-page" showBack={false} title="课程">
      <Toast message={toast} />
      <View className="learn-shell">
        <View className="learn-hero">
          <Text className="learn-eyebrow">我的课程</Text>
          <Text className="learn-title">{activeCourse?.courseName || "课程学习"}</Text>
          <Text className="learn-desc">
            {overview?.selectedArchive?.certificateName || overview?.selectedArchive?.productName || "当前服务"} · {overview ? `${overview.stats.studiedLessons}/${overview.stats.totalLessons} 课时` : "加载中"}
          </Text>
          <View className="learn-stat-row">
            <View className="learn-stat">
              <Text className="learn-stat-value">{overview?.stats.totalCourses || 0}</Text>
              <Text className="learn-stat-label">课程</Text>
            </View>
            <View className="learn-stat">
              <Text className="learn-stat-value">{overview?.stats.studyHours || 0}</Text>
              <Text className="learn-stat-label">小时</Text>
            </View>
            <View className="learn-stat">
              <Text className="learn-stat-value">{overview?.stats.progressPercent || 0}%</Text>
              <Text className="learn-stat-label">进度</Text>
            </View>
          </View>
        </View>

        <View className="learn-content">
          {loading ? <View className="student-empty">课程加载中...</View> : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}
          {!loading && !error && !overview?.courses.length ? (
            <View className="student-empty">
              <Text className="student-empty-title">暂无线上课程</Text>
              <Text className="student-empty-desc">{overview?.rights.emptyReason || "当前服务暂未配置线上课程资源，请联系教务"}</Text>
            </View>
          ) : null}

          {overview?.courses.length ? (
            <View className="learn-course-strip">
              {overview.courses.map((course) => (
                <View key={course.id} className={`learn-course-chip ${course.id === activeCourseId ? "active" : ""}`} onClick={() => selectCourse(course)}>
                  <Text className="learn-course-chip-title">{course.courseName}</Text>
                  <Text className="learn-course-chip-sub">{course.progress.progressPercent}%</Text>
                </View>
              ))}
            </View>
          ) : null}

          {activeCourse ? (
            <View className="learn-card">
              <View className="learn-card-head">
                <View className="learn-course-icon">
                  <Text className="iconfont icon-kecheng-" />
                </View>
                <View className="learn-card-main">
                  <Text className="learn-card-title">{activeCourse.courseName}</Text>
                  <Text className="learn-card-meta">讲师：{activeCourse.teacherName} · {activeCourse.lessonCount} 课时</Text>
                </View>
                <Text className="learn-progress-pill">{activeCourse.progress.progressPercent}%</Text>
              </View>
              <View className="learn-progress-track">
                <View className="learn-progress-fill" style={{ width: `${Math.min(100, activeCourse.progress.progressPercent)}%` }} />
              </View>
            </View>
          ) : null}

          {activeLesson ? (
            <View className="learn-player-card">
              <View className="learn-player-cover">
                <Text className="iconfont icon-bofang learn-player-icon" />
                <Text className="learn-player-text">{activeLesson.videoUrl ? "视频课时" : "课时资料"}</Text>
              </View>
              <Text className="learn-lesson-title">{activeLesson.lessonTitle}</Text>
              <Text className="learn-lesson-meta">{formatDuration(activeLesson.durationSeconds)} · 最近学习 {formatDate(activeLesson.lastStudiedAt) || "暂无"}</Text>
              <Text className="learn-lesson-content">{activeLesson.content || "当前课时正文暂未配置，后续由课程资源维护后展示。"}</Text>
              <View className="learn-actions">
                <Button className="secondary-button" disabled={activeLessonIndex <= 0} onClick={() => moveLesson(-1)}>上一节</Button>
                <Button className="primary-button" onClick={() => void saveProgress()}>保存进度</Button>
                <Button className="secondary-button" disabled={activeLessonIndex < 0 || activeLessonIndex >= lessons.length - 1} onClick={() => moveLesson(1)}>下一节</Button>
              </View>
            </View>
          ) : detailLoading ? (
            <View className="student-empty">课时加载中...</View>
          ) : null}

          {detail?.chapters.map((chapter) => (
            <View key={chapter.chapterId} className="learn-card">
              <Text className="learn-section-title">{chapter.chapterName}</Text>
              {chapter.lessons.length ? null : <Text className="learn-muted">本章节暂无课时</Text>}
              {chapter.lessons.map((lesson) => (
                <View key={lesson.id} className={`learn-lesson-row ${lesson.id === activeLesson?.id ? "active" : ""}`} onClick={() => selectLesson(lesson)}>
                  <View className={`learn-lesson-dot ${lesson.isCompleteWatch ? "done" : ""}`} />
                  <View className="learn-lesson-row-main">
                    <Text className="learn-lesson-row-title">{lesson.lessonTitle}</Text>
                    <Text className="learn-lesson-row-meta">{formatDuration(lesson.durationSeconds)} · {lesson.isCompleteWatch ? "已完成" : "学习中"}</Text>
                  </View>
                  <Text className="learn-lesson-row-arrow">›</Text>
                </View>
              ))}
            </View>
          ))}
        </View>
      </View>
      <StudentTabBar active="course" />
    </AppPage>
  );
}

export default CourseLearnPage;
