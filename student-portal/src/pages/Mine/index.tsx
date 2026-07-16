import { useEffect, useMemo, useState } from "react";
import { Button, Image, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchCurrentStudent, logoutStudent } from "@/api/auth";
import { fetchStudentHome, type StudentHomePayload } from "@/api/home";
import { clearAuthSession, readStudent } from "@/stores/authStore";
import type { StudentLoginArchive } from "@/types/material";
import type { FileAsset } from "@/types/material";
import type { StudentUser } from "@/types/auth";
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
  icon: string;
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

/** Render the student mine center with profile, services and account actions. */
function MinePage() {
  const [currentStudent, setCurrentStudent] = useState<StudentUser | null>(() => readStudent());
  const [avatarUrl, setAvatarUrl] = useState("");
  const [toast, setToast] = useState("");
  const [switchVisible, setSwitchVisible] = useState(false);
  const [payload, setPayload] = useState<StudentHomePayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState<number>(() => {
    const storageOrderId = Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || "");
    return Number.isFinite(storageOrderId) && storageOrderId > 0 ? storageOrderId : 0;
  });

  useEffect(() => {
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
        setError(err.message || "我的页面数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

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

  const displayName = loading ? "-" : payload?.displayName || currentStudent?.studentName || payload?.student.studentName || "-";
  const displayPhone = loading ? "-" : maskPhoneNumber(currentStudent?.phone || payload?.student.phone || "") || "-";
  const serviceTitle = payload?.service?.title || activeArchive?.displayTitle || "暂无服务";
  const serviceMeta = payload?.service?.sub || activeArchive?.displayMeta || "服务信息待更新";
  const stageText = payload?.service?.currentProgress || resolveStage(activeArchive?.displayMeta);
  const noticeCount = payload?.notices.count || payload?.noticeItems.length || 0;
  const materialTodoCount = payload?.todoItems.filter((item) => item.title.includes("资料")).length || 0;

  function emitToast(message: string) {
    setToast(message);
    showToast(message);
  }

  function changeIdentity(identity: StudentLoginArchive) {
    setActiveId(identity.id);
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(identity.id));
    setStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, JSON.stringify(identity));
    setToast(`已切换身份：${identity.certificateName || identity.productName}`);
    setSwitchVisible(false);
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
    { title: "我的服务", desc: serviceMeta, icon: "icon-fuwu", tone: "blue", action: () => void replaceTo(ROUTES.studentService) },
    {
      title: "资料收集",
      desc: materialTodoCount ? `待处理 ${materialTodoCount} 项` : payload?.materialStatus || "资料状态待更新",
      icon: "icon-daiban",
      tone: "orange",
      badge: materialTodoCount ? String(materialTodoCount) : "",
      action: () => void replaceTo(ROUTES.materialProfile),
    },
    { title: "我的约课", desc: payload?.nextLesson ? "有待上课节" : "暂无待上课节", icon: "icon-yueke", tone: "green", action: () => void navigateTo(ROUTES.myBooking) },
    { title: "学习报考进度", desc: stageText, icon: "icon-dangqianzhuangtai", tone: "purple", action: () => emitToast("学习报考进度待接入") },
    { title: "我的发票", desc: "订单与开票记录", icon: "icon-fapiao", tone: "cyan", action: () => void navigateTo(ROUTES.myInvoice) },
    { title: "消息通知", desc: noticeCount ? `${noticeCount} 条未读或待查看` : "暂无新通知", icon: "icon-lingdang", tone: "pink", badge: noticeCount ? String(noticeCount) : "", action: () => emitToast("消息通知页待接入") },
    { title: "推荐有礼", icon: "icon-gengxintixing", tone: "purple", tag: "待商务开放", disabled: true, action: () => emitToast("推荐有礼即将上线") },
    { title: "证书查询", desc: `${payload?.stats.certificateCount || "0"} 本可查`, icon: "icon-shouquan", tone: "gold", action: () => emitToast("证书查询待接入") },
    { title: "在线客服 / AI 助理", desc: "7x24 在线", icon: "icon-gongzhonghao", tone: "blue", action: () => emitToast("在线客服待接入") },
  ];

  const otherMenus: MineMenuItem[] = [
    { title: "设置", icon: "icon-bianji", tone: "gray", action: () => emitToast("设置页待接入") },
    { title: "隐私与授权", icon: "icon-shouquan", tone: "teal", action: () => emitToast("隐私与授权待接入") },
    { title: "关于我们", desc: "v1.0.0", icon: "icon-zhuyi", tone: "gray", action: () => emitToast("关于瀚联教育待接入") },
  ];

  function renderMenuItem(item: MineMenuItem) {
    return (
      <View key={item.title} className={`mine-menu-item ${item.disabled ? "disabled" : ""}`} onClick={item.action}>
        <View className={`mine-menu-icon ${item.tone}`}>
          <Text className={`iconfont ${item.icon} mine-menu-icon-glyph`} />
        </View>
        <Text className="mine-menu-text">{item.title}</Text>
        {item.desc ? <Text className="mine-menu-desc">{item.desc}</Text> : null}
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
          <View className="mine-header-top">
            <Text className="mine-title">我的</Text>
            <View className="mine-header-actions">
              <View className="mine-header-icon" onClick={() => emitToast("消息通知页待接入")}>
                <Text className="iconfont icon-lingdang mine-header-icon-glyph" />
                {noticeCount ? <Text className="mine-header-badge">{noticeCount > 99 ? "99+" : noticeCount}</Text> : null}
              </View>
              <View className="mine-header-icon" onClick={() => emitToast("设置页待接入")}>
                <Text className="iconfont icon-bianji mine-header-icon-glyph" />
              </View>
            </View>
          </View>

          <View className="mine-user">
            <View className="mine-avatar" onClick={() => void replaceTo(ROUTES.profile)}>
              {currentStudent?.avatar ? (
                <Image className="mine-avatar-image" src={avatarUrl || currentStudent.avatar} mode="aspectFill" />
              ) : (
                <Text className="iconfont icon-yonghu mine-avatar-icon" />
              )}
            </View>
            <View className="mine-user-info">
              <View className="mine-name-row">
                <Text className="mine-name">{displayName}</Text>
                <Text className="mine-vip">正式学员</Text>
              </View>
              <Text className="mine-phone">{displayPhone}</Text>
            </View>
          </View>
        </View>

        <View className="mine-identity-bar" onClick={() => setSwitchVisible(true)}>
          <View className="mine-identity-icon">
            <Text className={`iconfont ${serviceTitle.includes("消防") ? "icon-huo" : "icon-fuwu"} mine-identity-icon-glyph`} />
          </View>
          <View className="mine-identity-info">
            <Text className="mine-identity-label">当前身份 · 服务</Text>
            <Text className="mine-identity-name">{serviceTitle}</Text>
            <Text className="mine-identity-meta">{serviceMeta}</Text>
          </View>
          <Text className="mine-identity-switch">切换</Text>
        </View>

        <View className="mine-stats-row">
          <View className="mine-stat-item">
            <Text className="mine-stat-value">{loading ? "-" : payload?.stats.studyCount || "0"}</Text>
            <Text className="mine-stat-label">在学课程</Text>
          </View>
          <View className="mine-stat-item">
            <Text className="mine-stat-value">{loading ? "-" : payload?.stats.studyHours || "0"}</Text>
            <Text className="mine-stat-label">学习时长(h)</Text>
          </View>
          <View className="mine-stat-item">
            <Text className="mine-stat-value">{loading ? "-" : payload?.stats.certificateCount || "0"}</Text>
            <Text className="mine-stat-label">获得证书</Text>
          </View>
        </View>

        <View className="mine-menu-section">
          <Text className="mine-menu-title">我的服务</Text>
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
                {(payload?.archives || []).map((identity, index) => {
                  const normalized = normalizeArchive(identity);
                  const active = identity.id === activeArchive?.id;
                  return (
                    <View key={identity.id} className={`mine-switch-item ${active ? "active" : ""}`} onClick={() => changeIdentity(identity)}>
                      <View className={`mine-switch-icon ${normalized.displayTitle.includes("消防") ? "fire" : "shield"}`}>
                        <Text className={`iconfont ${normalized.displayTitle.includes("消防") ? "icon-huo" : "icon-shouquan"} mine-switch-icon-glyph`} />
                      </View>
                      <View className="mine-switch-info">
                        <Text className="mine-switch-name">
                          {displayName} · {normalized.displayTitle}
                          {index === 0 ? <Text className="mine-switch-default">默认</Text> : null}
                        </Text>
                        <Text className="mine-switch-meta">{normalized.displayMeta}</Text>
                        <Text className="mine-switch-stage">{resolveStage(normalized.displayMeta)}</Text>
                      </View>
                      <View className={`mine-switch-check ${active ? "active" : ""}`}>{active ? "✓" : ""}</View>
                    </View>
                  );
                })}
                {!loading && !(payload?.archives || []).length ? <View className="mine-empty">暂无可切换档案</View> : null}
              </View>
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
