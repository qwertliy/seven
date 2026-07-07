import { useMemo, useState } from "react";
import { useDidShow, useRouter } from "@tarojs/taro";
import { Button, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import Toast from "@/components/Toast";
import { readStudent } from "@/stores/authStore";
import type { StudentLoginArchive } from "@/types/material";
import { getStorageText, setStorageText, STUDENT_PORTAL_SELECTED_ARCHIVE_KEY, STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, showToast } from "@/utils/platform";

type HomeStats = {
  studyCount: string;
  studyHours: string;
  certificateCount: string;
};

type HomeIdentity = StudentLoginArchive & {
  avatarIcon: string;
  stats: HomeStats;
  currentProgress: string;
  progressStep: number;
  serviceTitle: string;
  serviceSub: string;
  nextLessonTag: string;
  nextLessonTitle: string;
  nextLessonStartAt: string;
  nextLessonEndAt: string;
  nextLessonAddress: string;
  nextLessonTeacher: string;
  todoCount: number;
  noticesCount: number;
  practiceSummary: string;
};

const HOME_IDENTITIES: HomeIdentity[] = [
  {
    id: 1,
    orderNo: "QDPEL000297",
    productId: 101,
    productName: "消防设施操作员（中级·监控）",
    certificateName: "冲刺班",
    status: "ACTIVE",
    isCurrent: true,
    avatarIcon: "fire",
    selectionTitle: "消防设施操作员（中级·监控）· 冲刺班",
    selectionSubtitle: "冲刺班 · 有效期至 2026-12-31",
    stats: { studyCount: "2", studyHours: "156", certificateCount: "1" },
    currentProgress: "待安排考试 · 鉴定站已排期，请在 07-08 前确认考试时间",
    progressStep: 4,
    serviceTitle: "消防设施操作员（中级·监控）",
    serviceSub: "冲刺班 · 有效期至 2026-12-31",
    nextLessonTag: "明天 · 实操集训",
    nextLessonTitle: "消防控制室监控设施操作实训",
    nextLessonStartAt: "2026-07-03T09:00:00",
    nextLessonEndAt: "2026-07-03T11:30:00",
    nextLessonAddress: "渝北校区 · 实训楼 3 楼 302 实操室",
    nextLessonTeacher: "王教练",
    todoCount: 5,
    noticesCount: 3,
    practiceSummary: "已连续练习 6 天 · 昨日正确率 82%",
  },
  {
    id: 2,
    orderNo: "QDPEL000298",
    productId: 102,
    productName: "消防设施操作员（中级·维保）",
    certificateName: "基础班",
    status: "ACTIVE",
    isCurrent: false,
    avatarIcon: "fire",
    selectionTitle: "消防设施操作员（中级·维保）· 基础班",
    selectionSubtitle: "基础班 · 有效期至 2027-06-30",
    stats: { studyCount: "1", studyHours: "42", certificateCount: "1" },
    currentProgress: "资料审核 · 已提交鉴定站，等待审核结果",
    progressStep: 2,
    serviceTitle: "消防设施操作员（中级·维保）",
    serviceSub: "基础班 · 有效期至 2027-06-30",
    nextLessonTag: "后天 · 理论课",
    nextLessonTitle: "设备维护基础与报修规范",
    nextLessonStartAt: "2026-07-05T19:00:00",
    nextLessonEndAt: "2026-07-05T20:30:00",
    nextLessonAddress: "线上直播",
    nextLessonTeacher: "李老师",
    todoCount: 3,
    noticesCount: 2,
    practiceSummary: "已连续练习 3 天 · 昨日正确率 76%",
  },
  {
    id: 3,
    orderNo: "QDPEL000299",
    productId: 103,
    productName: "注册安全工程师",
    certificateName: "强化班",
    status: "ACTIVE",
    isCurrent: false,
    avatarIcon: "shield-check",
    selectionTitle: "注册安全工程师 · 强化班",
    selectionSubtitle: "强化班 · 有效期至 2026-09-30",
    stats: { studyCount: "1", studyHours: "88", certificateCount: "1" },
    currentProgress: "取证 · 证书已制发，请留意领取通知",
    progressStep: 7,
    serviceTitle: "注册安全工程师",
    serviceSub: "强化班 · 有效期至 2026-09-30",
    nextLessonTag: "本周 · 冲刺课",
    nextLessonTitle: "法规重点与案例题专项",
    nextLessonStartAt: "2026-07-04T20:00:00",
    nextLessonEndAt: "2026-07-04T21:30:00",
    nextLessonAddress: "线上直播",
    nextLessonTeacher: "周老师",
    todoCount: 2,
    noticesCount: 1,
    practiceSummary: "已连续练习 8 天 · 昨日正确率 91%",
  },
];

const progressLabels = ["报名资料", "资料审核", "报名审核", "待安排考试", "准考证", "成绩", "取证"];

/** Render the student home dashboard. */
function HomePage() {
  const router = useRouter();
  const currentStudent = readStudent();
  const [toast, setToast] = useState("");
  const [switchVisible, setSwitchVisible] = useState(false);
  const [activeId, setActiveId] = useState<number>(() => {
    const queryOrderId = router.params.orderId ? Number(router.params.orderId) : NaN;
    const storageOrderId = Number(getStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY) || "");
    const defaultId = Number.isFinite(queryOrderId) && queryOrderId > 0 ? queryOrderId : Number.isFinite(storageOrderId) && storageOrderId > 0 ? storageOrderId : HOME_IDENTITIES[0].id;
    return defaultId;
  });

  useDidShow(() => {
    const savedArchive = getStorageText(STUDENT_PORTAL_SELECTED_ARCHIVE_KEY);
    if (savedArchive) {
      try {
        const parsed = JSON.parse(savedArchive) as StudentLoginArchive;
        if (parsed?.id && parsed.id !== activeId) {
          setActiveId(parsed.id);
        }
      } catch {
        // Ignore malformed cache values and fall back to the current active archive.
      }
    }
  });

  const activeIdentity = useMemo(() => HOME_IDENTITIES.find((item) => item.id === activeId) || HOME_IDENTITIES[0], [activeId]);

  function openPlaceholder(message: string) {
    setToast(message);
    showToast(message);
  }

  function changeIdentity(identity: HomeIdentity) {
    setActiveId(identity.id);
    setStorageText(STUDENT_PORTAL_SELECTED_ORDER_ID_KEY, String(identity.id));
    setStorageText(
      STUDENT_PORTAL_SELECTED_ARCHIVE_KEY,
      JSON.stringify({
        id: identity.id,
        orderNo: identity.orderNo,
        productName: identity.productName,
        certificateName: identity.certificateName,
        selectionTitle: identity.selectionTitle,
        selectionSubtitle: identity.selectionSubtitle,
        isCurrent: true,
      })
    );
    setToast(`已切换身份：${identity.productName}`);
    setSwitchVisible(false);
  }

  return (
    <AppPage className="home-page" showBack={false} title="首页">
      <Toast message={toast} />
      <View className="home-shell">
        <View className="home-header">
          <View className="home-header-top">
            <View className="home-avatar" onClick={() => openPlaceholder("切换身份")}>
              <Text className="iconfont icon-yonghu home-avatar-icon" />
            </View>
            <View className="home-greet" onClick={() => openPlaceholder("切换身份")}>
              <Text className="home-greet-hi">下午好，欢迎回来</Text>
              <Text className="home-greet-name">
                <Text className="home-greet-name-text">{currentStudent?.studentName || "张三"}</Text>
                <Text className="iconfont icon-xiangxiaxuanze home-greet-arrow" />
              </Text>
              <Text className="home-greet-phone">{currentStudent?.phone || "138****5678"}</Text>
            </View>
            <View className="home-bell" onClick={() => openPlaceholder("消息页待接入")}>
              <Text className="iconfont icon-lingdang home-bell-icon" />
              <View className="home-bell-dot" />
            </View>
          </View>

          <View className="home-identity-switch" onClick={() => setSwitchVisible(true)}>
            <Text className="home-identity-tag">当前身份</Text>
            <Text className="home-identity-name">{activeIdentity.selectionTitle || activeIdentity.productName}</Text>
            <Text className="home-identity-more">切换 ›</Text>
          </View>

          <View className="home-stats">
            <View className="home-stat">
              <Text className="home-stat-value">{activeIdentity.stats.studyCount}</Text>
              <Text className="home-stat-label">在学课程</Text>
            </View>
            <View className="home-stat">
              <Text className="home-stat-value">{activeIdentity.stats.studyHours}</Text>
              <Text className="home-stat-label">学习时长(h)</Text>
            </View>
            <View className="home-stat">
              <Text className="home-stat-value">{activeIdentity.stats.certificateCount}</Text>
              <Text className="home-stat-label">获得证书</Text>
            </View>
          </View>
        </View>

        <View className="home-content">
          <View className="home-section-title">
            <Text className="iconfont icon-fuwu home-section-icon" />
            <Text>进行中的服务</Text>
          </View>
          <View className="home-service-card">
            <View className="home-service-head">
              <View className="home-service-cover">
                <Text className="iconfont icon-fuwu home-service-cover-icon" />
              </View>
              <View className="home-service-info">
                <Text className="home-service-title">{activeIdentity.serviceTitle}</Text>
                <Text className="home-service-sub">{activeIdentity.serviceSub}</Text>
              </View>
              <Text className="home-service-badge">进行中</Text>
            </View>
            <View className="home-service-current">
              <Text className="home-service-current-label">当前进度：</Text>
              <Text className="home-service-current-text">{activeIdentity.currentProgress}</Text>
            </View>
            <View className="home-life-steps">
              {progressLabels.map((label, index) => {
                const step = index + 1;
                const done = step < activeIdentity.progressStep;
                const current = step === activeIdentity.progressStep;
                return (
                  <View key={label} className={`home-life-step ${done ? "done" : ""} ${current ? "current" : ""}`}>
                    <View className="home-life-dot">{done ? "✓" : ""}</View>
                    <Text className="home-life-label">{label}</Text>
                  </View>
                );
              })}
            </View>
          </View>

          <View className="home-section-row">
            <View className="home-section-title inline">
              <Text className="iconfont icon-daiban home-section-icon warn" />
              <Text>待办事项</Text>
              <Text className="home-count">{activeIdentity.todoCount}</Text>
            </View>
            <Text className="home-more">全部 ›</Text>
          </View>
          <View className="home-todo-card">
            {[
              { title: "待确认考试时间", desc: "鉴定站已排期，请在 07-08 前确认", tag: "需处理", color: "danger", icon: "icon-shijian" },
              { title: "资料需更新 2 项", desc: "工作证明照片模糊已驳回 · 白底证件照已过期", tag: "2 项", color: "warn", icon: "icon-bianji" },
              { title: "待约课", desc: "实操集训约课权益剩 4/10 次", tag: "剩 4/10 次", color: "info", icon: "icon-yueke" },
              { title: "待完成练习", desc: "今日错题重练 12 题未完成", tag: "12题", color: "success", icon: "icon-tiku" },
              { title: "发票待处理", desc: "剩余可开票额度 ¥2,700，可申请开票", tag: "可开票", color: "purple", icon: "icon-fapiao" },
            ].map((item) => (
              <View key={item.title} className="home-todo-item" onClick={() => openPlaceholder(item.title)}>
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
            <Text>下一节课</Text>
          </View>
          <View className="home-lesson-card" onClick={() => openPlaceholder("课节详情待接入")}>
            <Text className="home-lesson-tag">{activeIdentity.nextLessonTag}</Text>
            <Text className="home-lesson-name">{activeIdentity.nextLessonTitle}</Text>
            <View className="home-lesson-meta">
              <Text>⏰ {activeIdentity.nextLessonStartAt.slice(0, 10)} {activeIdentity.nextLessonStartAt.slice(11, 16)} - {activeIdentity.nextLessonEndAt.slice(11, 16)}</Text>
              <Text>📍 {activeIdentity.nextLessonAddress}</Text>
              <Text>👨‍🏫 授课老师：{activeIdentity.nextLessonTeacher}</Text>
            </View>
            <View className="home-lesson-actions">
              <Button className="home-lesson-btn ghost" onClick={() => openPlaceholder("课节详情待接入")}>课节详情</Button>
              <Button className="home-lesson-btn primary" onClick={() => openPlaceholder("扫码签到待接入")}>扫码签到</Button>
            </View>
          </View>

          <View className="home-section-title">
            <Text className="iconfont icon-tiku home-section-icon" />
            <Text>题库练习</Text>
          </View>
          <View className="home-practice-card" onClick={() => openPlaceholder("题库首页待接入")}>
            <View className="home-practice-ic">
              <Text className="iconfont icon-tiku home-practice-ic-icon" />
            </View>
            <View className="home-practice-body">
              <Text className="home-practice-title">{activeIdentity.productName} · 今日练习建议</Text>
              <Text className="home-practice-desc">章节练习 · 专项练习 · 错题本 · 理论模考</Text>
              <Text className="home-practice-num">{activeIdentity.practiceSummary}</Text>
            </View>
            <Text className="home-practice-arrow">›</Text>
          </View>

          <View className="home-section-title">
            <Text className="iconfont icon-laba home-section-icon" />
            <Text>重要通知</Text>
            <Text className="home-count">{activeIdentity.noticesCount}</Text>
          </View>
          <View className="home-notice-card">
            {[
              { title: "报名审核（鉴定站）已通过，请及时确认考试时间", time: "今天 10:24" },
              { title: "7 月批次考试时间已排定，请于 07-08 前确认", time: "今天 09:10" },
              { title: "工作证明照片模糊已被驳回，请重新上传清晰照片", time: "昨天 16:42" },
            ].map((item) => (
              <View key={item.title} className="home-notice-item" onClick={() => openPlaceholder("通知详情待接入")}>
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

          <View className="home-section-title">
            <Text className="iconfont icon-shoujihao home-section-icon" />
            <Text>报名资料</Text>
          </View>
          <View className="home-apply-card" onClick={() => openPlaceholder("报名资料目前暂不跳转")}>
            <Text className="home-apply-title">报名资料暂不跳转</Text>
            <Text className="home-apply-desc">当前仅展示首页信息，报名资料入口后续再接入跳转。</Text>
          </View>
        </View>

        <View className="home-tab-bar">
          <View className="home-tab active">
            <Text className="iconfont icon-home home-tab-icon" />
            <Text className="home-tab-label">首页</Text>
          </View>
          <View className="home-tab" onClick={() => openPlaceholder("课程页待接入")}>
            <Text className="iconfont icon-kecheng- home-tab-icon" />
            <Text className="home-tab-label">课程</Text>
          </View>
          <View className="home-tab" onClick={() => openPlaceholder("题库页待接入")}>
            <Text className="iconfont icon-tiku home-tab-icon" />
            <Text className="home-tab-label">题库</Text>
          </View>
          <View className="home-tab" onClick={() => openPlaceholder("服务页待接入")}>
            <Text className="iconfont icon-daiban home-tab-icon" />
            <Text className="home-tab-label">服务</Text>
          </View>
          <View className="home-tab" onClick={() => openPlaceholder("报名资料暂不跳转")}>
            <Text className="iconfont icon-yonghu home-tab-icon" />
            <Text className="home-tab-label">我的</Text>
          </View>
        </View>

        {switchVisible ? (
          <View className="home-switch-mask" onClick={() => setSwitchVisible(false)}>
            <View className="home-switch-sheet" onClick={(event) => event.stopPropagation()}>
              <Text className="home-switch-title">切换身份</Text>
              <Text className="home-switch-desc">同一手机号下的多个报名档案，切换后仅展示对应身份数据</Text>
              <View className="home-switch-list">
                {HOME_IDENTITIES.map((identity) => {
                  const active = identity.id === activeIdentity.id;
                  return (
                    <View key={identity.id} className={`home-switch-item ${active ? "active" : ""}`} onClick={() => changeIdentity(identity)}>
                      <View className={`home-switch-icon ${identity.avatarIcon === "shield-check" ? "shield" : ""}`}>
                        <Text className={`iconfont ${identity.avatarIcon === "shield-check" ? "icon-shouquan" : "icon-huo"} home-switch-icon-glyph`} />
                      </View>
                      <View className="home-switch-main">
                        <Text className="home-switch-name">{identity.selectionTitle || identity.productName}</Text>
                        <Text className="home-switch-sub">{identity.selectionSubtitle || identity.certificateName || identity.orderNo}</Text>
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
      </View>
    </AppPage>
  );
}

export default HomePage;
