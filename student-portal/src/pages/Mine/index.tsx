import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Image, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentIcon, { type StudentIconName } from "@/components/StudentIcon";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchCurrentStudent, logoutStudent } from "@/api/auth";
import { fetchStudentHome, type StudentHomePayload } from "@/api/home";
import { fetchStudentTodoSummary } from "@/api/todo";
import { clearAuthSession, readStudent } from "@/stores/authStore";
import type { StudentLoginArchive } from "@/types/material";
import type { FileAsset } from "@/types/material";
import type { StudentUser } from "@/types/auth";
import { formatDate } from "@/utils/date";
import { resolveFileAssetUrl } from "@/utils/fileAsset";
import { maskPhoneNumber } from "@/utils/phone";
import {
  getStorageText,
  redirectToLogin,
  navigateTo,
  removeStorageItem,
  replaceTo,
  ROUTES,
  setStorageText,
  showToast,
  STUDENT_PORTAL_SELECTED_ARCHIVE_KEY,
  STUDENT_PORTAL_SELECTED_ORDER_ID_KEY,
} from "@/utils/platform";

type MineMenuItem = {
  title: string;
  desc?: string;
  icon: StudentIconName;
  tone: "blue" | "orange" | "green" | "purple" | "cyan" | "pink" | "gold" | "gray" | "teal";
  badge?: string;
  tag?: string;
  disabled?: boolean;
  action: () => void;
};

function normalizeArchive(item: StudentLoginArchive) {
  return {
    ...item,
    displayTitle: item.certificateName || item.productName || "报名服务",
    displayMeta: item.selectionSubtitle || item.expireAt || "有效期待更新",
  };
}

function resolveStage(text?: string | null) {
  if (!text) return "办理中";
  const parts = text.split("·").map((item) => item.trim()).filter(Boolean);
  return parts[1] || parts[0] || "办理中";
}

/** Calculate remaining natural days for a service expiration date. */
function calculateRemainingDays(expireAt?: string | null) {
  if (!expireAt) return null;
  const parsed = new Date(expireAt);
  if (Number.isNaN(parsed.getTime())) return null;
  const today = new Date();
  const startOfToday = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  const expireDate = new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate()).getTime();
  return Math.max(0, Math.ceil((expireDate - startOfToday) / 86400000));
}

/** Render the student mine center with profile, services and account actions. */
function MinePage() {
  const [currentStudent, setCurrentStudent] = useState<StudentUser | null>(() => readStudent());
  const [avatarUrl, setAvatarUrl] = useState("");
  const [toast, setToast] = useState("");
  const [switchVisible, setSwitchVisible] = useState(false);
  const [payload, setPayload] = useState<StudentHomePayload | null>(null);
  const [todoCount, setTodoCount] = useState(0);
  const [payTodoCount, setPayTodoCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState<number>(() => {
    const storageOrderId = Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || "");
    return Number.isFinite(storageOrderId) && storageOrderId > 0 ? storageOrderId : 0;
  });

  const applyHomePayload = useCallback((data: StudentHomePayload) => {
    setPayload(data);
    const archiveId = data.selectedArchive?.id || data.archives[0]?.id || 0;
    setActiveId(archiveId);
    if (data.selectedArchive) {
      setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(data.selectedArchive.id));
      setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(data.selectedArchive));
    } else {
      removeStorageItem(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
      removeStorageItem(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
    }
    setError("");
  }, []);

  const loadHome = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchStudentHome();
      applyHomePayload(data);
    } catch (err) {
      const errorMessage = err instanceof Error ? err.message : "";
      setError(errorMessage || "我的页面数据加载失败");
    } finally {
      setLoading(false);
    }
  }, [applyHomePayload]);

  useEffect(() => {
    let mounted = true;
    loadHome().catch(() => {
      if (mounted) setLoading(false);
    });
    return () => {
      mounted = false;
    };
  }, [loadHome]);

  useEffect(() => {
    let mounted = true;
    fetchCurrentStudent()
      .then((student) => {
        if (mounted) setCurrentStudent(student);
      })
      .catch(() => {
        // The home payload and cached student can still render this page.
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    let mounted = true;
    fetchStudentTodoSummary(10)
      .then((data) => {
        if (!mounted) return;
        const items = data.items || [];
        setTodoCount(data.total || 0);
        setPayTodoCount(items.filter((item) => item.taskType === "PAYMENT_PENDING").length);
      })
      .catch(() => {
        if (!mounted) return;
        setTodoCount(0);
        setPayTodoCount(0);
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

  const activeArchive = useMemo(() => {
    const archives = payload?.archives || [];
    const found = archives.find((item) => item.id === activeId) || payload?.selectedArchive || archives[0];
    return found ? normalizeArchive(found) : null;
  }, [activeId, payload]);

  const displayName = loading ? "-" : payload?.student.studentName || currentStudent?.studentName || payload?.displayName || "-";
  const displayPhone = loading ? "-" : maskPhoneNumber(currentStudent?.phone || payload?.student.phone || "") || "-";
  const studentNo = payload?.student.studentNo || currentStudent?.studentNo || "";
  const serviceTitle = payload?.service?.title || activeArchive?.displayTitle || "暂无服务";
  const serviceMeta = payload?.service?.sub || activeArchive?.displayMeta || "服务信息待更新";
  const serviceExpireText = formatDate(activeArchive?.expireAt);
  const serviceRemainingDays = calculateRemainingDays(activeArchive?.expireAt);
  const materialTodoCount = payload?.todoItems.filter((item) => item.title.includes("资料")).length || 0;
  const activeServiceCount = payload?.archives.length || (payload?.service ? 1 : 0);

  function emitToast(message: string) {
    setToast(message);
    showToast(message);
  }

  async function changeIdentity(identity: StudentLoginArchive) {
    setActiveId(identity.id);
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(identity.id));
    setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(identity));
    setSwitchVisible(false);
    setToast(`已切换身份：${identity.certificateName || identity.productName}`);
    await loadHome();
  }

  async function handleLogout() {
    try {
      await logoutStudent();
    } catch {
      // Local logout should still proceed when the network request fails.
    }
    clearAuthSession();
    removeStorageItem(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
    removeStorageItem(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY);
    redirectToLogin();
  }

  const serviceMenus: MineMenuItem[] = [
    { title: "我的服务", desc: serviceMeta || "按服务查看权益与学习安排", icon: "serviceCenter", tone: "blue", action: () => void replaceTo(ROUTES.studentService) },
    { title: "我的订单", desc: "查看订单与支付进度", icon: "order", tone: "blue", action: () => void navigateTo(ROUTES.myOrder) },
    {
      title: "报名资料",
      desc: materialTodoCount ? `待处理 ${materialTodoCount} 项` : payload?.materialStatus || "资料状态待更新",
      icon: "material",
      tone: "orange",
      badge: materialTodoCount ? String(materialTodoCount) : "",
      action: () => void replaceTo(ROUTES.materialProfile),
    },
    { title: "我的预约", desc: payload?.nextLesson ? "有待上课节" : "暂无待上课节", icon: "booking", tone: "green", action: () => void navigateTo(ROUTES.myBooking) },
    { title: "发票与开票", desc: "查看申请记录与电子发票", icon: "invoice", tone: "cyan", action: () => void navigateTo(ROUTES.myInvoice) },
  ];

  const otherMenus: MineMenuItem[] = [
    { title: "账号与实名信息", desc: "查看绑定手机号和基础资料", icon: "profile", tone: "teal", action: () => void replaceTo(ROUTES.profile) },
    { title: "隐私与授权", desc: "资料仅用于课程与考试服务", icon: "privacy", tone: "gray", action: () => emitToast("隐私与授权说明待接入") },
    { title: "联系教务", desc: "工作日 09:00-18:00", icon: "contact", tone: "blue", action: () => emitToast("教务联系方式待接入") },
  ];

  function renderMenuItem(item: MineMenuItem) {
    return (
      <View key={item.title} className={`mine-menu-item ${item.disabled ? "disabled" : ""}`} onClick={item.action}>
        <View className={`mine-menu-icon ${item.tone}`}>
          <StudentIcon name={item.icon} className="mine-menu-icon-glyph" />
        </View>
        <View className="mine-menu-content">
          <Text className="mine-menu-text">{item.title}</Text>
          {item.desc ? <Text className="mine-menu-desc">{item.desc}</Text> : null}
        </View>
        {item.badge ? <Text className="mine-menu-badge">{item.badge}</Text> : null}
        {item.tag ? <Text className="mine-menu-tag">{item.tag}</Text> : null}
        <Text className="mine-menu-arrow">›</Text>
      </View>
    );
  }

  return (
    <AppPage className="mine-page" showBack={false} title="我的">
      <Toast message={toast} />
      <View className="mine-shell">
        <View className="mine-header">
          <View className="mine-user">
            <View className="mine-avatar" onClick={() => void replaceTo(ROUTES.profile)}>
              {currentStudent?.avatar ? (
                <Image className="mine-avatar-image" src={avatarUrl || currentStudent.avatar} mode="aspectFill" />
              ) : (
                <StudentIcon name="user" className="mine-avatar-icon" />
              )}
            </View>
            <View className="mine-user-info">
              <View className="mine-name-row">
                <Text className="mine-name">{displayName}</Text>
              </View>
              <Text className="mine-phone">
                {displayPhone}
                {` · 学员编号 ${studentNo || "-"}`}
              </Text>
            </View>
            <Text className="mine-vip">已实名</Text>
          </View>

          <View className="mine-stats-row">
            <View className="mine-stat-item clickable" onClick={() => void replaceTo(`${ROUTES.studentService}?filter=ACTIVE`)}>
              <Text className="mine-stat-value">{loading ? "-" : activeServiceCount}</Text>
              <Text className="mine-stat-label">进行中服务</Text>
            </View>
            <View className="mine-stat-item" onClick={() => void navigateTo(ROUTES.todo)}>
              <Text className="mine-stat-value">{loading ? "-" : todoCount}</Text>
              <Text className="mine-stat-label">待处理事项</Text>
            </View>
            <View className="mine-stat-item clickable" onClick={() => void navigateTo(`${ROUTES.myOrder}?tab=unpaid`)}>
              <Text className="mine-stat-value">{loading ? "-" : payTodoCount}</Text>
              <Text className="mine-stat-label">待支付订单</Text>
            </View>
          </View>
        </View>

        <View className="mine-identity-bar">
          {loading ? (
            <>
              <View className="mine-identity-info">
                <View className="mine-identity-skeleton title" />
                <View className="mine-identity-meta-row">
                  <View className="mine-identity-skeleton meta" />
                  <View className="mine-identity-skeleton meta short" />
                </View>
              </View>
              <View className="mine-identity-skeleton action" />
            </>
          ) : (
            <>
              <View className="mine-identity-info">
                <Text className="mine-identity-name">{serviceTitle}</Text>
                {serviceExpireText ? (
                  <View className="mine-identity-meta-row">
                    <Text className="mine-identity-meta">有效至 {serviceExpireText}</Text>
                    {serviceRemainingDays !== null ? <Text className="mine-identity-meta">剩余：{serviceRemainingDays}天</Text> : null}
                  </View>
                ) : (
                  <Text className="mine-identity-meta">{serviceMeta}</Text>
                )}
              </View>
              <Text className="mine-identity-switch" onClick={() => setSwitchVisible(true)}>切换</Text>
            </>
          )}
        </View>

        <View className="mine-menu-section">
          <Text className="mine-menu-title">学习与服务</Text>
          {serviceMenus.map(renderMenuItem)}
        </View>

        <View className="mine-menu-section">
          <Text className="mine-menu-title">其他</Text>
          {otherMenus.map(renderMenuItem)}
        </View>

        <Button className="mine-logout-btn" onClick={() => void handleLogout()}>退出登录</Button>
        <Text className="mine-footer-hint">重庆瀚联教育 · 消防考证服务平台</Text>

        <StudentTabBar active="mine" />

        {switchVisible ? (
          <View className="mine-switch-mask" onClick={() => setSwitchVisible(false)}>
            <View className="mine-switch-sheet" onClick={(event) => event.stopPropagation()}>
              <View className="mine-switch-handle" />
              <Text className="mine-switch-title">切换身份 / 服务</Text>
              <Text className="mine-switch-desc">同一手机号下检测到多个报名档案，请选择要办理的身份</Text>
              <View className="mine-switch-list">
                {(payload?.archives || []).map((identity) => {
                  const normalized = normalizeArchive(identity);
                  const active = identity.id === activeArchive?.id;
                  return (
                    <View key={identity.id} className={`mine-switch-item ${active ? "active" : ""}`} onClick={() => changeIdentity(identity)}>
                      <View className="mine-switch-info">
                        <Text className="mine-switch-name">
                          {displayName} · {normalized.displayTitle}
                        </Text>
                        <Text className="mine-switch-meta">{normalized.displayMeta}</Text>
                        <Text className="mine-switch-stage">{resolveStage(normalized.displayMeta)}</Text>
                      </View>
                      <View className={`mine-switch-check ${active ? "active" : ""}`} />
                    </View>
                  );
                })}
                {!loading && !(payload?.archives || []).length ? <View className="mine-empty">暂无可切换档案</View> : null}
              </View>
              <Button className="mine-switch-cancel" onClick={() => setSwitchVisible(false)}>取消</Button>
            </View>
          </View>
        ) : null}

        {error ? (
          <View className="mine-error">
            <Text>{error}</Text>
          </View>
        ) : null}
      </View>
    </AppPage>
  );
}

export default MinePage;
