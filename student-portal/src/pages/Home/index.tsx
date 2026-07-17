import { useEffect, useMemo, useState } from "react";
import { Button, Image, Text, View } from "@tarojs/components";
import { useDidShow } from "@tarojs/taro";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchCurrentStudent } from "@/api/auth";
import { fetchStudentHome, type StudentHomePayload } from "@/api/home";
import { fetchStudentTodoSummary } from "@/api/todo";
import { isLoggedIn, readStudent } from "@/stores/authStore";
import type { StudentUser } from "@/types/auth";
import type { FileAsset, StudentLoginArchive } from "@/types/material";
import { formatDateTime } from "@/utils/date";
import { resolveFileAssetUrl } from "@/utils/fileAsset";
import { maskPhoneNumber } from "@/utils/phone";
import {
  buildUrlWithQuery,
  getStorageText,
  navigateTo,
  redirectToLogin,
  removeStorageItem,
  replaceTo,
  setStorageText,
  STUDENT_PORTAL_SELECTED_ARCHIVE_KEY,
  STUDENT_PORTAL_SELECTED_ORDER_ID_KEY,
  ROUTES,
  showToast,
} from "@/utils/platform";

type HomeArchive = StudentLoginArchive & {
  statusText: string;
};

const progressLabels = ["报名资料", "资料审核", "报名审核", "待安排考试", "准考证", "成绩", "取证"];
const weekLabels = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function normalizeArchive(item: StudentLoginArchive): HomeArchive {
  return {
    ...item,
    statusText: item.certificateName || item.productName,
  };
}

function formatLessonSchedule(startAt?: string | null, endAt?: string | null) {
  if (!startAt) return "时间待更新";
  const startText = formatDateTime(startAt);
  const endText = endAt ? formatDateTime(endAt).slice(11, 16) : "";
  const parsed = new Date(startAt);
  const weekText = Number.isNaN(parsed.getTime()) ? "" : ` ${weekLabels[parsed.getDay()]}`;
  return `${startText.slice(0, 10)}${weekText} ${startText.slice(11, 16)}${endText ? ` - ${endText}` : ""}`;
}

/** Return a localized greeting based on the current local hour. */
function getTimeGreeting() {
  const hour = new Date().getHours();
  if (hour >= 6 && hour < 11) return "上午好，欢迎回来";
  if (hour >= 11 && hour < 13) return "中午好，欢迎回来";
  if (hour >= 13 && hour < 18) return "下午好，欢迎回来";
  return "晚上好，欢迎回来";
}

/** Render an animated loading placeholder for service-like data cards. */
function ServiceCardSkeleton() {
  return (
    <View className="home-service-skeleton">
      <View className="home-skeleton-head">
        <View className="home-skeleton-avatar" />
        <View className="home-skeleton-main">
          <View className="home-skeleton-bar long" />
          <View className="home-skeleton-bar medium" />
        </View>
        <View className="home-skeleton-pill" />
      </View>
      <View className="home-skeleton-bar full" />
      <View className="home-skeleton-steps">
        {progressLabels.map((label) => (
          <View key={label} className="home-skeleton-step">
            <View className="home-skeleton-dot" />
            <View className="home-skeleton-bar tiny" />
          </View>
        ))}
      </View>
    </View>
  );
}

/** Render loading placeholders for the home todo list. */
function TodoListSkeleton() {
  return (
    <View className="home-todo-skeleton">
      {[0, 1, 2].map((item) => (
        <View key={item} className="home-todo-skeleton-item">
          <View className="home-skeleton-avatar todo" />
          <View className="home-skeleton-main">
            <View className="home-skeleton-bar todo-title" />
            <View className="home-skeleton-bar todo-desc" />
          </View>
          <View className="home-skeleton-pill todo" />
        </View>
      ))}
    </View>
  );
}

/** Render loading placeholders for the next lesson card. */
function LessonCardSkeleton() {
  return (
    <View className="home-lesson-skeleton">
      <View className="home-skeleton-pill lesson-tag" />
      <View className="home-skeleton-bar lesson-title" />
      <View className="home-skeleton-bar lesson-meta" />
      <View className="home-skeleton-bar lesson-meta short" />
      <View className="home-skeleton-actions">
        <View className="home-skeleton-action" />
        <View className="home-skeleton-action primary" />
      </View>
    </View>
  );
}

/** Render an empty state when the student has no active service data. */
function EmptyServiceCard() {
  return (
    <View className="home-service-empty">
      <View className="home-service-empty-icon">
        <Text className="iconfont icon-fuwu home-service-empty-glyph" />
      </View>
      <View className="home-service-empty-body">
        <Text className="home-service-empty-title">暂无进行中的服务</Text>
        <Text className="home-service-empty-desc">报名服务生成后会在这里展示办理进度</Text>
      </View>
    </View>
  );
}

/** Render the student home dashboard. */
function HomePage() {
  const [currentStudent, setCurrentStudent] = useState<StudentUser | null>(() => readStudent());
  const [avatarUrl, setAvatarUrl] = useState("");
  const [toast, setToast] = useState("");
  const [switchVisible, setSwitchVisible] = useState(false);
  const [loading, setLoading] = useState(true);
  const [payload, setPayload] = useState<StudentHomePayload | null>(null);
  const [todoLoading, setTodoLoading] = useState(false);
  const [todoSummary, setTodoSummary] = useState<StudentHomePayload["todoItems"]>([]);
  const [todoSummaryTotal, setTodoSummaryTotal] = useState(0);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState<number>(() => {
    const storageOrderId = Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || "");
    return Number.isFinite(storageOrderId) && storageOrderId > 0 ? storageOrderId : 0;
  });

  useEffect(() => {
    if (!isLoggedIn()) {
      redirectToLogin();
      return;
    }
    let mounted = true;
    setLoading(true);
    fetchStudentHome()
      .then((data) => {
        if (!mounted) return;
        setPayload(data);
        const archiveId = data.selectedArchive?.id || data.archives[0]?.id || 0;
        setActiveId((current) => current || archiveId);
        if (data.selectedArchive) {
          setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(data.selectedArchive.id));
          setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(data.selectedArchive));
        } else {
          removeStorageItem(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
          removeStorageItem(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
        }
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "首页数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (!isLoggedIn()) return;
    let mounted = true;
    setTodoLoading(true);
    fetchStudentTodoSummary(3)
      .then((data) => {
        if (!mounted) return;
        setTodoSummary(
          data.items.map((item) => ({
            id: item.id,
            taskType: item.taskType,
            status: item.status,
            actionType: item.actionType,
            actionUrl: item.actionUrl,
            orderId: item.orderId,
            title: item.title,
            desc: item.content,
            tag: item.status === "PENDING" ? "需处理" : item.status === "VIEWED" ? "已查看" : "办理中",
            color: item.taskType === "PAYMENT_PENDING" ? "warn" : item.taskType.includes("MATERIAL") ? "danger" : "info",
            icon: item.taskType === "PAYMENT_PENDING" ? "icon-daiban" : item.taskType.includes("MATERIAL") ? "icon-bianji" : "icon-laba",
          })),
        );
        setTodoSummaryTotal(data.total || 0);
      })
      .catch(() => {
        if (mounted) {
          setTodoSummary([]);
          setTodoSummaryTotal(0);
        }
      })
      .finally(() => {
        if (mounted) setTodoLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    let mounted = true;
    resolveFileAssetUrl(currentStudent?.avatar ? ({ key: currentStudent.avatar, name: currentStudent.studentName, visibility: "PRIVATE" } as FileAsset) : null)
      .then((url) => {
        if (mounted) setAvatarUrl(url);
      })
      .catch(() => {
        if (mounted) setAvatarUrl("");
      });
    return () => {
      mounted = false;
    };
  }, [currentStudent]);

  useDidShow(() => {
    const cachedStudent = readStudent();
    if (cachedStudent) setCurrentStudent(cachedStudent);
    fetchCurrentStudent()
      .then(setCurrentStudent)
      .catch(() => {
        // Keep the existing header data when profile refresh fails.
      });

    const savedArchive = getStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
    if (savedArchive) {
      try {
        const parsed = JSON.parse(savedArchive) as StudentLoginArchive;
        if (parsed?.id) {
          setActiveId(parsed.id);
        }
      } catch {
        // ignore
      }
    }
  });

  const activeArchive = useMemo(() => {
    const archives = payload?.archives || [];
    const found = archives.find((item) => item.id === activeId) || payload?.selectedArchive || archives[0];
    return found ? normalizeArchive(found) : null;
  }, [activeId, payload]);

  const service = payload?.service;
  const todoItems = todoSummary.length ? todoSummary : payload?.todoItems || [];
  const todoCount = todoSummary.length || todoSummaryTotal ? todoSummaryTotal : payload?.todoCount || 0;
  const nextLesson = payload?.nextLesson || null;
  const notices = payload?.notices?.items || payload?.noticeItems || [];
  const hasServiceData = Boolean(service?.title || activeArchive?.productName || activeArchive?.certificateName);
  const displayName = loading ? "-" : payload?.displayName || currentStudent?.studentName || payload?.student.studentName || "-";
  const serviceTitle = service?.title || activeArchive?.productName || activeArchive?.certificateName || "";
  const isFireOperatorService = serviceTitle.includes("消防设施操作员");
  const serviceIconClass = isFireOperatorService ? "icon-huo" : "icon-fuwu";
  const displayPhone = loading ? "-" : maskPhoneNumber(currentStudent?.phone || payload?.student.phone || "") || "-";
  const nextLessonTime = formatLessonSchedule(nextLesson?.startAt, nextLesson?.endAt);
  const hasNextLesson = Boolean(nextLesson);
  const greetingText = getTimeGreeting();

  function openPlaceholder(message: string) {
    setToast(message);
    showToast(message);
  }

  function openTodo(item?: { id?: number }) {
    const url = item?.id ? buildUrlWithQuery(ROUTES.todo, { id: item.id }) : ROUTES.todo;
    void navigateTo(url);
  }

  function changeIdentity(identity: StudentLoginArchive) {
    setActiveId(identity.id);
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(identity.id));
    setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(identity));
    setToast(`已切换身份：${identity.productName}`);
    setSwitchVisible(false);
  }

  return (
    <AppPage className="home-page" showBack={false} title="首页">
      <Toast message={toast} />
      <View className="home-shell">
        <View className="home-header">
          <View className="home-header-top">
            <View className="home-avatar" onClick={() => setSwitchVisible(true)}>
              {currentStudent?.avatar ? (
                <Image className="home-avatar-image" src={avatarUrl || currentStudent.avatar} mode="aspectFill" />
              ) : (
                <Text className="iconfont icon-yonghu home-avatar-icon" />
              )}
            </View>
            <View className="home-greet" onClick={() => setSwitchVisible(true)}>
              <Text className="home-greet-hi">{greetingText}</Text>
              <Text className="home-greet-name">
                <Text className="home-greet-name-text">{displayName}</Text>
                <Text className="iconfont icon-xiangxiaxuanze home-greet-arrow" />
              </Text>
              <Text className="home-greet-phone">{displayPhone}</Text>
            </View>
            <View className="home-bell" onClick={() => openPlaceholder("消息页待接入")}>
              <Text className="iconfont icon-lingdang home-bell-icon" />
              {payload?.notices.count ? <View className="home-bell-dot" /> : null}
            </View>
          </View>

          <View className="home-identity-switch" onClick={() => setSwitchVisible(true)}>
            <Text className="home-identity-tag">当前身份</Text>
            <Text className="home-identity-name">{loading ? "-" : activeArchive?.selectionTitle || activeArchive?.productName || "-"}</Text>
            <Text className="home-identity-more">切换 ›</Text>
          </View>

          <View className="home-stats">
            <View className="home-stat">
              <Text className="home-stat-value">{payload?.stats.studyCount || "0"}</Text>
              <Text className="home-stat-label">在学课程</Text>
            </View>
            <View className="home-stat">
              <Text className="home-stat-value">{payload?.stats.studyHours || "0"}</Text>
              <Text className="home-stat-label">学习时长(h)</Text>
            </View>
            <View className="home-stat">
              <Text className="home-stat-value">{payload?.stats.certificateCount || "0"}</Text>
              <Text className="home-stat-label">获得证书</Text>
            </View>
          </View>
        </View>

        <View className="home-content">
          <View className="home-section-title">
            <Text className="iconfont icon-fuwu home-section-icon" />
            <Text className="home-section-label">进行中的服务</Text>
          </View>
          {loading ? (
            <ServiceCardSkeleton />
          ) : hasServiceData ? (
            <View className="home-service-card" onClick={() => void replaceTo(ROUTES.studentService)}>
              <View className="home-service-head">
                <View className="home-service-cover">
                  <Text className={`iconfont ${serviceIconClass} home-service-cover-icon ${isFireOperatorService ? "fire" : ""}`} />
                </View>
                <View className="home-service-info">
                  <Text className="home-service-title">{serviceTitle}</Text>
                  <Text className="home-service-sub">{service?.sub || activeArchive?.selectionSubtitle || "-"}</Text>
                </View>
                <Text className="home-service-badge">进行中</Text>
              </View>
              <View className="home-service-current">
                <Text className="home-service-current-icon">✓</Text>
                <Text className="home-service-current-text">{service?.currentProgress || payload?.materialStatus || "-"}</Text>
              </View>
              <View className="home-life-steps">
                {progressLabels.map((label, index) => {
                  const step = index + 1;
                  const done = step < (service?.progressStep || 1);
                  const current = step === (service?.progressStep || 1);
                  return (
                    <View key={label} className={`home-life-step ${done ? "done" : ""} ${current ? "current" : ""}`}>
                      <View className={`home-life-dot ${done ? "done" : ""} ${current ? "current" : ""}`}>{done ? "✓" : ""}</View>
                      <Text className={`home-life-label ${done ? "done" : ""} ${current ? "current" : ""}`}>{label}</Text>
                    </View>
                  );
                })}
              </View>
            </View>
          ) : (
            <EmptyServiceCard />
          )}

          <View className="home-section-row">
            <View className="home-section-title inline">
              <Text className="iconfont icon-daiban home-section-icon warn" />
              <Text className="home-section-label">待办事项</Text>
              <Text className="home-section-badge">{todoCount}</Text>
            </View>
            <Text className="home-more" onClick={() => openTodo()}>全部 ›</Text>
          </View>
          <View className="home-todo-card">
            {loading || todoLoading ? <TodoListSkeleton /> : null}
            {!loading && todoItems.length === 0 ? <View className="home-empty">暂无待办事项</View> : null}
            {!loading && !todoLoading && todoItems.map((item) => (
              <View key={`${item.id || item.title}`} className="home-todo-item" onClick={() => openTodo(item)}>
                <View className={`home-todo-icon ${item.color}`}>
                  <Text className={`iconfont ${item.icon} home-todo-icon-glyph`} />
                </View>
                <View className="home-todo-main">
                  <Text className="home-todo-title">{item.title}</Text>
                  <Text className="home-todo-desc">{item.desc}</Text>
                </View>
                <Text className="home-todo-tag">{item.tag}</Text>
              </View>
            ))}
          </View>

          <View className="home-section-title">
            <Text className="iconfont icon-yueke home-section-icon" />
            <Text className="home-section-label">下一节课</Text>
          </View>
          {loading ? (
            <LessonCardSkeleton />
          ) : (
            <View className={`home-lesson-card ${hasNextLesson ? "" : "empty"}`} onClick={() => openPlaceholder("课节详情待接入")}>
              <Text className="home-lesson-tag">{nextLesson?.tag || "暂无课节"}</Text>
              <Text className="home-lesson-name">{nextLesson?.title || "当前没有可展示的课节"}</Text>
              <View className="home-lesson-meta">
                <View className="home-lesson-meta-row">
                  <Text className="iconfont icon-shijian home-lesson-meta-icon" />
                  <Text className="home-lesson-meta-text">{nextLessonTime}</Text>
                </View>
                <View className="home-lesson-meta-row">
                  <Text className="iconfont icon-_didian home-lesson-meta-icon" />
                  <Text className="home-lesson-meta-text">{nextLesson?.address || "地点待更新"}</Text>
                </View>
                <View className="home-lesson-meta-row">
                  <Text className="iconfont icon-shouke home-lesson-meta-icon" />
                  <Text className="home-lesson-meta-text">授课老师：{nextLesson?.teacher || "待更新"}</Text>
                </View>
              </View>
              <View className="home-lesson-actions">
                <Button className="home-lesson-btn ghost" onClick={() => openPlaceholder("课节详情待接入")}>课节详情</Button>
                <Button className="home-lesson-btn primary" onClick={() => openPlaceholder("扫码签到待接入")}>扫码签到</Button>
              </View>
            </View>
          )}

          <View className="home-section-title">
            <Text className="iconfont icon-tiku home-section-icon" />
            <Text className="home-section-label">题库练习</Text>
          </View>
          <View className="home-practice-card" onClick={() => void replaceTo(ROUTES.quizHome)}>
            <View className="home-practice-ic">
              <Text className="iconfont icon-tiku home-practice-ic-icon" />
            </View>
            <View className="home-practice-body">
              <Text className="home-practice-title">{payload?.practice.title || "今日练习建议"}</Text>
              <Text className="home-practice-desc">章节练习 · 专项练习 · 错题本 · 理论模考</Text>
              <Text className="home-practice-num">{payload?.practice.summary || "暂无练习数据"}</Text>
            </View>
            <Text className="home-practice-arrow">›</Text>
          </View>

          <View className="home-section-title">
            <Text className="iconfont icon-laba home-section-icon" />
            <Text className="home-section-label">重要通知</Text>
            <Text className="home-section-badge">{payload?.notices.count || 0}</Text>
          </View>
          <View className="home-notice-card">
            {notices.length === 0 ? <View className="home-empty">暂无通知</View> : null}
            {notices.map((item) => (
              <View key={`${item.title}-${item.time}`} className="home-notice-item" onClick={() => openPlaceholder("通知详情待接入")}>
                <Text className="home-notice-dot">•</Text>
                <View className="home-notice-main">
                  <Text className="home-notice-text">{item.title} <Text className="home-notice-new">NEW</Text></Text>
                  <Text className="home-notice-time">{item.time}</Text>
                </View>
              </View>
            ))}
          </View>

          <View className="home-invite-banner" onClick={() => openPlaceholder("推荐有礼待开放")}>
            <Text className="home-invite-icon">🎁</Text>
            <View className="home-invite-body">
              <Text className="home-invite-title">邀请好友得奖励</Text>
              <Text className="home-invite-desc">每成功邀请 1 位好友报名，可获相应奖励</Text>
            </View>
            <Text className="home-invite-tag">待开放</Text>
          </View>
        </View>

        <StudentTabBar active="home" />

        {switchVisible ? (
          <View className="home-switch-mask" onClick={() => setSwitchVisible(false)}>
            <View className="home-switch-sheet" onClick={(event) => event.stopPropagation()}>
              <Text className="home-switch-title">切换身份</Text>
              <Text className="home-switch-desc">同一手机号下的多个报名档案，切换后仅展示对应身份数据</Text>
              <View className="home-switch-list">
                {(payload?.archives || []).map((identity, index) => {
                  const active = identity.id === activeArchive?.id;
                  return (
                    <View key={identity.id} className={`home-switch-item ${index > 0 ? "spaced" : ""} ${active ? "active" : ""}`} onClick={() => changeIdentity(identity)}>
                      <View className="home-switch-main">
                        <Text className="home-switch-name">{displayName} · {identity.certificateName || identity.productName}</Text>
                        <Text className="home-switch-sub">有效期至 {identity.selectionSubtitle || identity.expireAt || "待更新"}</Text>
                      </View>
                      <View className={`home-switch-check ${active ? "active" : ""}`}>{active ? <Text className="home-switch-check-icon">✓</Text> : null}</View>
                    </View>
                  );
                })}
              </View>
              <View className="home-switch-cancel" onClick={() => setSwitchVisible(false)}>
                取消
              </View>
            </View>
          </View>
        ) : null}

        {error ? (
          <View className="home-error">
            <Text>{error}</Text>
          </View>
        ) : null}
      </View>
    </AppPage>
  );
}

export default HomePage;
